import argparse
import json
import re
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs

from . import dormitory
from .database import connect_database
from .dormitory import RequestError


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
WEB_ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
COOKIE_NAME = "dormitory_session"
SESSION_HEADER = "X-Dormitory-Session"
SESSION_SECONDS = 8 * 60 * 60
MAX_JSON_BYTES = 16 * 1024
MAX_SQLITE_ID = 2**63 - 1


@dataclass(frozen=True)
class Session:
    account: dict
    session_id: str
    expires_at: float


class DormitoryServer(ThreadingHTTPServer):
    # Store the database path and session state for HTTP request handlers.
    def __init__(self, port: int, database: Path) -> None:
        self.database = database
        self.sessions: dict[str, Session] = {}
        self.session_lock = Lock()
        super().__init__(("127.0.0.1", port), DormitoryHandler)

    # Replace the previous session and return its cookie token and public session ID.
    def start_session(self, previous_token: str, account: dict) -> tuple[str, str]:
        now = monotonic()
        token = secrets.token_urlsafe(32)
        session = Session(account, secrets.token_urlsafe(16), now + SESSION_SECONDS)
        with self.session_lock:
            self.sessions = {
                key: active for key, active in self.sessions.items() if active.expires_at > now
            }
            self.sessions.pop(previous_token, None)
            self.sessions[token] = session
        return token, session.session_id

    # Look up the cookie session and check which session the page expects.
    def get_session(self, token: str, expected_id: str | None) -> Session:
        with self.session_lock:
            session = self.sessions.get(token)
            if session is None or session.expires_at <= monotonic():
                self.sessions.pop(token, None)
                raise RequestError(401, "Sign in to continue.")
        if expected_id is not None and expected_id != session.session_id:
            raise RequestError(
                409, "Your session changed in another tab. Refresh to continue.", "SESSION_CHANGED"
            )
        return session

    # Revoke a session so its token can no longer authenticate requests.
    def end_session(self, token: str) -> None:
        with self.session_lock:
            self.sessions.pop(token, None)


class DormitoryHandler(BaseHTTPRequestHandler):
    server: DormitoryServer

    # Serve a known frontend asset or route a GET request to the API.
    def do_GET(self) -> None:
        asset = WEB_ASSETS.get(self.path.partition("?")[0])
        if asset is None:
            self.handle_api()
        else:
            self.send_asset(*asset)

    # Serve only the frontend files listed in the asset map.
    def send_asset(self, filename: str, content_type: str) -> None:
        try:
            payload = (FRONTEND_DIR / filename).read_bytes()
        except OSError:
            self.send_error(404, "Frontend file not found.")
            return
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(payload)

    # Handle a POST request with a JSON body.
    def do_POST(self) -> None:
        self.handle_api()

    # Route a request and return a consistent response for expected failures.
    def handle_api(self) -> None:
        try:
            data = self.read_json() if self.command == "POST" else {}
            with closing(connect_database(self.server.database)) as db:
                status, result, cookie = self.dispatch(db, data)
        except RequestError as error:
            status, result, cookie = error.status, {"error": str(error)}, None
            if error.code is not None:
                result["code"] = error.code
        except UnicodeError:
            status, result, cookie = 400, {"error": "Unsupported text encoding."}, None
        except sqlite3.Error as error:
            self.log_error("SQLite request failed: %s", error)
            status, result, cookie = 503, {"error": "The database operation failed."}, None
        self.send_json(status, result, cookie)

    # Read one size-limited JSON object from the request.
    def read_json(self) -> dict:
        if self.headers.get_content_type() != "application/json":
            raise RequestError(415, "Send an application/json request.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise RequestError(400, "Invalid request length.") from error
        if length > MAX_JSON_BYTES:
            raise RequestError(413, "The request is too large.")
        if length <= 0:
            raise RequestError(400, "A JSON request body is required.")
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise RequestError(400, "Invalid JSON body.") from error
        if not isinstance(data, dict):
            raise RequestError(400, "Send a JSON object.")
        return data

    # Extract the session token from the request cookie.
    def session_token(self) -> str:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ""

    # Route supported API operations and enforce authentication and role checks.
    def dispatch(self, db: sqlite3.Connection, data: dict) -> tuple[int, dict, str | None]:
        path, _, query = self.path.partition("?")
        route = (self.command, path)
        token = self.session_token()
        expected_id = self.headers.get(SESSION_HEADER)
        if route == ("POST", "/api/register"):
            return 201, {"account": dormitory.register_student(db, data)}, None
        if route == ("POST", "/api/login"):
            account = dormitory.authenticate(db, data)
            token, session_id = self.server.start_session(token, account)
            return 200, {"account": account, "session_id": session_id}, session_cookie(token, SESSION_SECONDS)
        if route == ("POST", "/api/logout"):
            if expected_id is not None:
                self.server.get_session(token, expected_id)
            self.server.end_session(token)
            return 200, {"signed_out": True}, session_cookie("", 0)

        session = self.server.get_session(token, expected_id)
        account = session.account
        if route == ("GET", "/api/session"):
            return 200, {"account": account, "session_id": session.session_id}, None
        if route == ("GET", "/api/profile"):
            return 200, {"profile": dormitory.get_profile(db, account["id"])}, None
        if route == ("POST", "/api/profile"):
            return 200, {"profile": dormitory.update_phone(db, account["id"], data.get("phone"))}, None
        if route == ("GET", "/api/bills"):
            require_role(account, "student")
            period, bill_id = bill_filters(query_filters(query))
            return 200, {"bills": dormitory.list_bills(db, account["id"], period, bill_id)}, None
        if route == ("GET", "/api/students"):
            require_role(account, "administrator")
            search = text_filter(query_filters(query), "search")
            return 200, {"students": dormitory.list_students(db, search)}, None
        if route == ("GET", "/api/payment-status"):
            require_role(account, "administrator")
            filters = query_filters(query)
            period, bill_id = bill_filters(filters)
            bills = dormitory.list_payment_status(
                db, text_filter(filters, "full_name"), text_filter(filters, "username"), period, bill_id
            )
            return 200, {"bills": bills}, None
        student_route = re.fullmatch(r"/api/students/([A-Za-z0-9_]{1,40})/(profile|bills)", path)
        if student_route is not None:
            username, resource = student_route.groups()
            require_role(account, "administrator")
            student_id = dormitory.get_student_id(db, username)
            if self.command == "GET" and resource == "profile":
                return 200, {"profile": dormitory.get_profile(db, student_id)}, None
            if self.command == "POST" and resource == "profile":
                return 200, {"profile": dormitory.update_phone(db, student_id, data.get("phone"))}, None
            if self.command == "GET" and resource == "bills":
                period, bill_id = bill_filters(query_filters(query))
                return 200, {"bills": dormitory.list_bills(db, student_id, period, bill_id)}, None
        if route == ("GET", "/api/rooms"):
            return 200, {"rooms": dormitory.list_rooms(db)}, None
        if route == ("GET", "/api/assignment"):
            require_role(account, "student")
            return 200, dormitory.get_assignment(db, account["id"]), None
        if route == ("GET", "/api/room-changes"):
            include_history = query == "status=all"
            return 200, {"requests": dormitory.list_room_changes(db, account, include_history)}, None
        if route == ("POST", "/api/room-changes"):
            require_role(account, "student")
            room_id = data.get("target_room_id")
            if type(room_id) is not int or not 1 <= room_id <= MAX_SQLITE_ID:
                raise RequestError(400, "Enter a valid target room ID.")
            request = dormitory.submit_room_change(db, account["id"], room_id)
            return 201, {"request": request}, None
        decision_route = re.fullmatch(r"/api/room-changes/([1-9][0-9]{0,18})/decision", path)
        if self.command == "POST" and decision_route:
            require_role(account, "administrator")
            request_id = int(decision_route[1])
            if request_id > MAX_SQLITE_ID:
                raise RequestError(400, "Enter a valid request ID.")
            decision = data.get("decision")
            if decision not in ("approve", "reject"):
                raise RequestError(400, "Choose approve or reject.")
            return 200, dormitory.decide_room_change(db, request_id, account["id"], decision), None
        if path == "/api/maintenance-requests" or path.startswith("/api/maintenance-requests/"):
            status, result = self.dispatch_maintenance(db, path, account, data)
            return status, result, None
        raise RequestError(404, "This API route does not exist.")

    # Route maintenance requests and restrict each action to its permitted role.
    def dispatch_maintenance(
        self, db: sqlite3.Connection, path: str, account: dict, data: dict
    ) -> tuple[int, dict]:
        student_id = account["id"] if account["role"] == "student" else None
        if path == "/api/maintenance-requests":
            if self.command == "GET":
                return 200, {"requests": dormitory.list_maintenance_requests(db, student_id)}

            require_role(account, "student")
            room_id = data.get("room_id")
            if type(room_id) is not int or not 1 <= room_id <= MAX_SQLITE_ID:
                raise RequestError(400, "Enter a valid room ID.")
            result = dormitory.submit_maintenance_request(db, account["id"], room_id, data.get("issue"))
            return (200 if result["duplicate"] else 201), result

        match = re.fullmatch(r"/api/maintenance-requests/([1-9][0-9]{0,18})(?:/(issue|status))?", path)
        if match is not None:
            request_id = int(match[1])
            if request_id > MAX_SQLITE_ID:
                raise RequestError(400, "Enter a valid request ID.")
            action = match[2]
            if self.command == "GET" and action is None:
                return 200, {"request": dormitory.get_maintenance_request(db, request_id, student_id)}
            if self.command == "POST" and action == "issue":
                require_role(account, "student")
                request = dormitory.edit_maintenance_request(db, account["id"], request_id, data.get("issue"))
                return 200, {"request": request}
            if self.command == "POST" and action == "status":
                require_role(account, "administrator")
                request = dormitory.update_maintenance_status(db, request_id, data.get("status"))
                return 200, {"request": request}
        raise RequestError(404, "This API route does not exist.")

    # Send a JSON response and set or clear the session cookie when needed.
    def send_json(self, status: int, data: dict, cookie: str | None = None) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)


# Reject operations that are reserved for a different role.
def require_role(account: dict, role: str) -> None:
    if account["role"] != role:
        raise RequestError(403, "Your account cannot perform this operation.")


# Parse URL query parameters and limit the number of fields.
def query_filters(query: str) -> dict[str, list[str]]:
    try:
        return parse_qs(query, keep_blank_values=True, max_num_fields=16)
    except ValueError as error:
        raise RequestError(400, "Too many query filters.") from error


# Read an optional text filter and reject repeated values.
def text_filter(filters: dict[str, list[str]], field: str) -> str:
    values = filters.get(field, [""])
    if len(values) != 1:
        raise RequestError(400, f"Enter only one value for {field}.")
    return values[0].strip()


# Validate and normalize optional month and bill ID filters.
def bill_filters(filters: dict[str, list[str]]) -> tuple[str | None, int | None]:
    periods = filters.get("period")
    bill_ids = filters.get("bill_id")
    period = None
    bill_id = None
    if periods is not None:
        if len(periods) != 1 or re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", periods[0]) is None:
            raise RequestError(400, "Enter one billing period in YYYY-MM format.")
        period = periods[0]
    if bill_ids is not None:
        if len(bill_ids) != 1 or re.fullmatch(r"[1-9][0-9]{0,18}", bill_ids[0]) is None:
            raise RequestError(400, "Enter one valid bill ID.")
        bill_id = int(bill_ids[0])
        if bill_id > MAX_SQLITE_ID:
            raise RequestError(400, "Enter one valid bill ID.")
    return period, bill_id


# Build a cookie limited to the application and protected from script access.
def session_cookie(token: str, max_age: int) -> str:
    return f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"


# Validate the database and run the local HTTP server.
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the dormitory HTTP API.")
    parser.add_argument("database", type=Path, help="Path to an initialized SQLite database.")
    parser.add_argument("--port", type=int, default=8000, help="Local HTTP port (default: 8000).")
    args = parser.parse_args(argv)
    if not args.database.is_file():
        parser.error("Initialize the database before starting the server.")
    if not 1 <= args.port <= 65535:
        parser.error("The port must be between 1 and 65535.")
    try:
        with closing(connect_database(args.database)) as db:
            db.execute("SELECT id FROM accounts LIMIT 0")
        with DormitoryServer(args.port, args.database) as server:
            print(f"Serving the dormitory portal on http://127.0.0.1:{args.port}", flush=True)
            server.serve_forever()
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Could not start the server: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
