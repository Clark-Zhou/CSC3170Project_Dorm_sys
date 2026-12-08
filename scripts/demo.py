import argparse
import json
import sqlite3
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener

from backend.server import main as start_server
from scripts.seed import DEMO_ROOMS, DEMO_STUDENT_PASSWORD, STUDENT_USERNAME, seed_new_database


DEFAULT_DATABASE = Path("demo-data/demo.sqlite3")


# Verify the running portal, student login, and initial demo assignment over HTTP.
def check_demo(port: int) -> None:
    base_url = f"http://127.0.0.1:{port}"
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    with client.open(f"{base_url}/", timeout=5) as response:
        if response.status != 200 or b"Campus Housing" not in response.read():
            raise ValueError("The Campus Housing homepage was not returned.")

    credentials = {"username": STUDENT_USERNAME, "password": DEMO_STUDENT_PASSWORD}
    login = Request(
        f"{base_url}/api/login",
        data=json.dumps(credentials).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with client.open(login, timeout=5) as response:
        if response.status != 200:
            raise ValueError("The demo student could not log in.")

    with client.open(f"{base_url}/api/assignment", timeout=5) as response:
        result = json.load(response)
    room = result.get("assignment") if isinstance(result, dict) else None
    expected_room = str(DEMO_ROOMS[0])
    if not isinstance(room, dict) or room.get("number") != expected_room or room.get("occupancy") != 4:
        raise ValueError(f"Expected room {expected_room} with 4 occupants. Use a fresh demo database.")
    print("PASS: homepage, student login, and initial assignment")


# Start an existing demo or create its database before starting the server.
def main() -> None:
    parser = argparse.ArgumentParser(description="Start or check the local Test Set demo.")
    parser.add_argument("--database", type=Path, help=f"Database path (default: {DEFAULT_DATABASE}).")
    parser.add_argument("--port", type=int, default=8000, help="Local HTTP port (default: 8000).")
    parser.add_argument("--check", action="store_true", help="Check an already running demo.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("The port must be between 1 and 65535.")
    if args.check and args.database is not None:
        parser.error("--check uses the database of the running server. Specify only its port.")

    try:
        if args.check:
            check_demo(args.port)
            return

        database = args.database if args.database is not None else DEFAULT_DATABASE
        if database.exists():
            print(f"Using existing database at {database}.", flush=True)
        else:
            database.parent.mkdir(parents=True, exist_ok=True)
            seed_new_database(database, "demo")
            print(f"Created demo database at {database}.", flush=True)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Demo command failed: {error}\n")

    start_server([str(database), "--port", str(args.port)])


if __name__ == "__main__":
    main()
