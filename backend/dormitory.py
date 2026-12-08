import re
import sqlite3

from .passwords import hash_password, verify_password


class RequestError(Exception):
    # Store the HTTP status and optional code associated with a request error.
    def __init__(self, status: int, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


ROOMS_SQL = """
    SELECT r.id, b.code AS building, r.number, r.capacity,
           count(a.student_id) AS occupancy,
           r.capacity - count(a.student_id) AS vacancies
    FROM rooms AS r
    JOIN buildings AS b ON b.id = r.building_id
    LEFT JOIN current_assignments AS a ON a.room_id = r.id
"""

ROOM_CHANGES_SQL = """
    SELECT c.id, c.student_id, student.full_name AS student_name,
           c.source_room_id, origin.number AS source_room,
           origin_building.code AS source_building,
           c.target_room_id, target.number AS target_room,
           target_building.code AS target_building,
           target.capacity - (
               SELECT count(*) FROM current_assignments WHERE room_id = target.id
           ) AS target_vacancies,
           c.status, c.created_at, c.decided_by, c.decided_at
    FROM room_change_requests AS c
    JOIN accounts AS student ON student.id = c.student_id
    JOIN rooms AS origin ON origin.id = c.source_room_id
    JOIN buildings AS origin_building ON origin_building.id = origin.building_id
    JOIN rooms AS target ON target.id = c.target_room_id
    JOIN buildings AS target_building ON target_building.id = target.building_id
"""
PENDING_ROOM_CHANGES_SQL = ROOM_CHANGES_SQL + " WHERE c.status = 'pending' ORDER BY c.id"

MAINTENANCE_SQL = """
    SELECT m.id, m.student_id, student.full_name AS student_name,
           m.room_id, r.number AS room, b.code AS building,
           m.issue, m.status, m.created_at
    FROM maintenance_requests AS m
    JOIN accounts AS student ON student.id = m.student_id
    JOIN rooms AS r ON r.id = m.room_id
    JOIN buildings AS b ON b.id = r.building_id
"""

BILLS_SQL = """
    SELECT bill.id, bill.student_id, bill.room_id, r.number AS room,
           b.code AS building, bill.billing_period,
           bill.water_fee_cents, bill.electricity_fee_cents,
           bill.water_fee_cents + bill.electricity_fee_cents AS total_fee_cents,
           bill.status
    FROM bills AS bill
    JOIN rooms AS r ON r.id = bill.room_id
    JOIN buildings AS b ON b.id = r.building_id
"""


# Create a student account after checking the registration fields.
def register_student(db: sqlite3.Connection, data: dict) -> dict:
    username = data.get("username")
    full_name = data.get("full_name")
    password = data.get("password")
    if not isinstance(username, str) or re.fullmatch(r"[A-Za-z0-9_]{1,40}", username) is None:
        raise RequestError(400, "Use 1 to 40 letters, digits, or underscores for the username.")
    if not isinstance(full_name, str) or not 1 <= len(full_name.strip()) <= 100:
        raise RequestError(400, "Enter a name between 1 and 100 characters.")
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise RequestError(400, "Use a password between 8 and 128 characters.")
    try:
        with db:
            cursor = db.execute(
                """
                INSERT INTO accounts (username, password_hash, full_name, role)
                VALUES (?, ?, ?, 'student')
                """,
                (username, hash_password(password), full_name.strip()),
            )
    except sqlite3.IntegrityError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise RequestError(409, "That username is already in use.") from error
    return {"id": cursor.lastrowid, "username": username, "full_name": full_name.strip(), "role": "student"}


# Check credentials and return the account fields safe to send to the client.
def authenticate(db: sqlite3.Connection, data: dict) -> dict:
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        raise RequestError(400, "Enter a username and password.")
    account = db.execute(
        "SELECT id, username, full_name, role, password_hash FROM accounts WHERE username = ?",
        (username,),
    ).fetchone()
    if account is None or not verify_password(password, account["password_hash"]):
        raise RequestError(401, "The username or password is incorrect.")
    return {field: account[field] for field in ("id", "username", "full_name", "role")}


# Fetch an account's current profile without exposing its password hash.
def get_profile(db: sqlite3.Connection, account_id: int) -> dict:
    row = db.execute(
        "SELECT id, username, full_name, phone, role FROM accounts WHERE id = ?",
        (account_id,),
    ).fetchone()
    if row is None:
        raise RequestError(404, "The account was not found.")
    return dict(row)


# Resolve a username to a student account for administrator operations.
def get_student_id(db: sqlite3.Connection, username: str) -> int:
    row = db.execute(
        "SELECT id FROM accounts WHERE username = ? AND role = 'student'", (username,)
    ).fetchone()
    if row is None:
        raise RequestError(404, "The student account was not found.")
    return row["id"]


# Find student profiles by name, exact username, or normalized phone number.
def list_students(db: sqlite3.Connection, search: str) -> list[dict]:
    sql = "SELECT id, username, full_name, phone FROM accounts WHERE role = 'student'"
    parameters = ()
    if search:
        phone = re.sub(r"[ ()-]", "", search)
        sql += """
            AND (instr(lower(full_name), lower(?)) > 0 OR username = ?
                 OR replace(replace(replace(replace(phone, ' ', ''), '(', ''), ')', ''), '-', '') = ?)
        """
        parameters = (search, search, phone)
    return [dict(row) for row in db.execute(sql + " ORDER BY full_name COLLATE NOCASE, username", parameters)]


# Update only the phone number and return the saved profile.
def update_phone(db: sqlite3.Connection, account_id: int, phone: object) -> dict:
    if not isinstance(phone, str):
        raise RequestError(400, "Enter a valid phone number.")
    normalized = phone.strip()
    if re.fullmatch(r"\+?[0-9() -]{1,31}", normalized) is None or not re.search(r"[0-9]", normalized):
        raise RequestError(400, "Enter a valid phone number.")
    with db:
        db.execute("UPDATE accounts SET phone = ? WHERE id = ?", (normalized, account_id))
        return get_profile(db, account_id)


# List a student's bills using the original billed room and optional filters.
def list_bills(
    db: sqlite3.Connection, student_id: int, period: str | None, bill_id: int | None
) -> list[dict]:
    return select_bill_rows(db, BILLS_SQL + " WHERE bill.student_id = ?", [student_id], period, bill_id)


# Look up administrator-visible bills with optional owner and billing filters.
def list_payment_status(
    db: sqlite3.Connection,
    full_name: str,
    username: str,
    period: str | None,
    bill_id: int | None,
) -> list[dict]:
    sql = f"""
        SELECT bill.*, student.full_name AS student_name, student.username AS student_username
        FROM ({BILLS_SQL}) AS bill
        JOIN accounts AS student ON student.id = bill.student_id
        WHERE student.role = 'student'
    """
    parameters: list[str | int] = []
    if full_name:
        sql += " AND instr(lower(student.full_name), lower(?)) > 0"
        parameters.append(full_name)
    if username:
        sql += " AND student.username = ?"
        parameters.append(username)
    return select_bill_rows(db, sql, parameters, period, bill_id)


# Apply the shared month, bill ID, and display ordering to a scoped bill query.
def select_bill_rows(
    db: sqlite3.Connection,
    sql: str,
    parameters: list[str | int],
    period: str | None,
    bill_id: int | None,
) -> list[dict]:
    if period is not None:
        sql += " AND bill.billing_period = ?"
        parameters.append(period)
    if bill_id is not None:
        sql += " AND bill.id = ?"
        parameters.append(bill_id)
    sql += " ORDER BY bill.billing_period DESC, bill.id DESC"
    return [dict(row) for row in db.execute(sql, parameters)]


# Return a student's room, current occupancy, and roommate names.
def get_assignment(db: sqlite3.Connection, student_id: int) -> dict:
    with db:
        db.execute("BEGIN")
        room = db.execute(
            ROOMS_SQL
            + """
            WHERE r.id = (SELECT room_id FROM current_assignments WHERE student_id = ?)
            GROUP BY r.id
            """,
            (student_id,),
        ).fetchone()
        if room is None:
            return {"assignment": None}

        roommates = db.execute(
            """
            SELECT accounts.full_name
            FROM current_assignments JOIN accounts ON accounts.id = current_assignments.student_id
            WHERE room_id = ? AND student_id <> ?
            ORDER BY accounts.full_name, accounts.id
            """,
            (room["id"], student_id),
        )
        return {"assignment": dict(room), "roommates": [row["full_name"] for row in roommates]}


# List every room with its occupancy and number of free beds.
def list_rooms(db: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in db.execute(ROOMS_SQL + " GROUP BY r.id ORDER BY b.code, r.number")]


# Check room occupancy and reject a request for a missing or full room.
def require_available_room(db: sqlite3.Connection, room_id: int) -> None:
    room = db.execute(ROOMS_SQL + " WHERE r.id = ? GROUP BY r.id", (room_id,)).fetchone()
    if room is None:
        raise RequestError(404, "The target room does not exist.")
    if room["vacancies"] == 0:
        raise RequestError(409, "The target room is full.")


# List a student's requests or the administrator's queue and optional history.
def list_room_changes(
    db: sqlite3.Connection, account: dict, include_history: bool = False
) -> list[dict]:
    if account["role"] == "student":
        rows = db.execute(
            ROOM_CHANGES_SQL + " WHERE c.student_id = ? ORDER BY c.id DESC", (account["id"],)
        )
    elif include_history:
        rows = db.execute(ROOM_CHANGES_SQL + " ORDER BY c.id DESC")
    else:
        rows = db.execute(PENDING_ROOM_CHANGES_SQL)
    return [dict(row) for row in rows]


# Record a pending room-change request while leaving the assignment unchanged.
def submit_room_change(db: sqlite3.Connection, student_id: int, target_room_id: int) -> dict:
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute(
            "SELECT room_id FROM current_assignments WHERE student_id = ?", (student_id,)
        ).fetchone()
        if current is None:
            raise RequestError(409, "A current room assignment is required.")
        source_room_id = current["room_id"]
        if source_room_id == target_room_id:
            raise RequestError(409, "You already occupy that room.")
        require_available_room(db, target_room_id)
        pending = db.execute(
            "SELECT id FROM room_change_requests WHERE student_id = ? AND status = 'pending'",
            (student_id,),
        ).fetchone()
        if pending is not None:
            raise RequestError(409, "You already have a pending room-change request.")
        cursor = db.execute(
            """
            INSERT INTO room_change_requests (student_id, source_room_id, target_room_id)
            VALUES (?, ?, ?)
            """,
            (student_id, source_room_id, target_room_id),
        )
        request = db.execute(ROOM_CHANGES_SQL + " WHERE c.id = ?", (cursor.lastrowid,)).fetchone()
        return dict(request)


# Apply an administrator's decision and update the assignment atomically on approval.
def decide_room_change(
    db: sqlite3.Connection, request_id: int, administrator_id: int, decision: str
) -> dict:
    status = "approved" if decision == "approve" else "rejected"
    with db:
        db.execute("BEGIN IMMEDIATE")
        request = db.execute(
            ROOM_CHANGES_SQL + " WHERE c.id = ?", (request_id,)
        ).fetchone()
        if request is None:
            raise RequestError(404, "The room-change request does not exist.")
        if request["status"] == status:
            return {"request": dict(request), "already_processed": True}
        if request["status"] != "pending":
            raise RequestError(409, "This room-change request has already been decided.")
        if status == "approved":
            assignment = db.execute(
                "SELECT room_id FROM current_assignments WHERE student_id = ?",
                (request["student_id"],),
            ).fetchone()
            if assignment is None or assignment["room_id"] != request["source_room_id"]:
                raise RequestError(409, "The student's current room has changed since submission.")
            require_available_room(db, request["target_room_id"])
            db.execute(
                "UPDATE current_assignments SET room_id = ? WHERE student_id = ?",
                (request["target_room_id"], request["student_id"]),
            )
        db.execute(
            """
            UPDATE room_change_requests
            SET status = ?, decided_by = ?, decided_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, administrator_id, request_id),
        )
        result = db.execute(ROOM_CHANGES_SQL + " WHERE c.id = ?", (request_id,)).fetchone()
        return {"request": dict(result), "already_processed": False}


# List maintenance records visible to the student or administrator.
def list_maintenance_requests(db: sqlite3.Connection, student_id: int | None) -> list[dict]:
    if student_id is None:
        rows = db.execute(MAINTENANCE_SQL + " ORDER BY m.id DESC")
    else:
        rows = db.execute(
            MAINTENANCE_SQL + " WHERE m.student_id = ? ORDER BY m.id DESC", (student_id,)
        )
    return [dict(row) for row in rows]


# Fetch a maintenance request, limiting student access to their own records.
def get_maintenance_request(
    db: sqlite3.Connection, request_id: int, student_id: int | None
) -> dict:
    sql = MAINTENANCE_SQL + " WHERE m.id = ?"
    parameters = (request_id,)
    if student_id is not None:
        sql += " AND m.student_id = ?"
        parameters = (request_id, student_id)
    row = db.execute(sql, parameters).fetchone()
    if row is None:
        raise RequestError(404, "The maintenance request was not found.")
    return dict(row)


# Normalize and validate a maintenance issue before storing it.
def validate_maintenance_issue(issue: object) -> str:
    if not isinstance(issue, str) or not 1 <= len(issue.strip()) <= 1000:
        raise RequestError(400, "Enter an issue between 1 and 1000 characters.")
    return issue.strip()


# Find an open request for the same student, room, and description.
def find_open_maintenance_request(
    db: sqlite3.Connection, student_id: int, room_id: int, issue: str
) -> int | None:
    row = db.execute(
        """
        SELECT id
        FROM maintenance_requests
        WHERE student_id = ? AND room_id = ? AND issue = ?
            AND status IN ('pending', 'in_progress')
        """,
        (student_id, room_id, issue),
    ).fetchone()
    return row["id"] if row is not None else None


# Submit a report for the student's current room or return the existing open report.
def submit_maintenance_request(
    db: sqlite3.Connection, student_id: int, room_id: int, issue: object
) -> dict:
    description = validate_maintenance_issue(issue)
    with db:
        db.execute("BEGIN IMMEDIATE")
        assignment = db.execute(
            "SELECT room_id FROM current_assignments WHERE student_id = ?", (student_id,)
        ).fetchone()
        if assignment is None or assignment["room_id"] != room_id:
            raise RequestError(409, "New reports must be for your current room.")
        existing = find_open_maintenance_request(db, student_id, room_id, description)
        if existing is not None:
            return {"request": get_maintenance_request(db, existing, student_id), "duplicate": True}
        cursor = db.execute(
            "INSERT INTO maintenance_requests (student_id, room_id, issue) VALUES (?, ?, ?)",
            (student_id, room_id, description),
        )
        return {
            "request": get_maintenance_request(db, cursor.lastrowid, student_id),
            "duplicate": False,
        }


# Change the description of a student's pending report while keeping its room and ID.
def edit_maintenance_request(
    db: sqlite3.Connection, student_id: int, request_id: int, issue: object
) -> dict:
    description = validate_maintenance_issue(issue)
    with db:
        db.execute("BEGIN IMMEDIATE")
        request = get_maintenance_request(db, request_id, student_id)
        if request["status"] != "pending":
            raise RequestError(409, "Only pending maintenance requests can be edited.")
        existing = find_open_maintenance_request(db, student_id, request["room_id"], description)
        if existing is not None and existing != request_id:
            raise RequestError(409, "Another open request already reports this issue.")
        db.execute("UPDATE maintenance_requests SET issue = ? WHERE id = ?", (description, request_id))
        return get_maintenance_request(db, request_id, student_id)


# Advance a maintenance request by one step or return its current state on a retry.
def update_maintenance_status(
    db: sqlite3.Connection, request_id: int, status: object
) -> dict:
    if status not in ("in_progress", "completed"):
        raise RequestError(400, "Choose in_progress or completed.")
    previous = "pending" if status == "in_progress" else "in_progress"
    with db:
        db.execute("BEGIN IMMEDIATE")
        request = get_maintenance_request(db, request_id, None)
        if request["status"] == status:
            return request
        if request["status"] != previous:
            raise RequestError(409, "This maintenance status change is out of order.")
        db.execute("UPDATE maintenance_requests SET status = ? WHERE id = ?", (status, request_id))
        return get_maintenance_request(db, request_id, None)
