import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe

from backend.database import connect_database, initialize_database
from backend.passwords import hash_password


BUILDING_CODE = "B1"
EXAMPLE_ROOMS = (101, 102, 103)
DEMO_ROOMS = (201, 202, 203)
ROOMMATE_NAMES = (
    ("Yutong Lin", "Haoran Chen", "Zihan Liu"),
    ("Jiahe Zhang", "Mingyuan Li", "Xinyue Wang"),
    ("Wenhao Zhou", "Jingyi Xu", "Zeyu Huang", "Shuhan Luo"),
)
STUDENT_USERNAME = "zhen001"
DEMO_STUDENT_PASSWORD = "Zhen12345"
BILLING_PERIOD = "2026-10"


# Create an account and return its ID for related seed records.
def add_account(
    connection: sqlite3.Connection,
    username: str,
    password: str,
    full_name: str,
    role: str,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO accounts (username, password_hash, full_name, role)
        VALUES (?, ?, ?, ?)
        """,
        (username, hash_password(password), full_name, role),
    )
    return cursor.lastrowid


# Add the dormitory rooms and their background residents to a new database.
def seed_rooms(connection: sqlite3.Connection, rooms: tuple[int, ...]) -> None:
    building_id = connection.execute(
        "INSERT INTO buildings (code) VALUES (?)", (BUILDING_CODE,)
    ).lastrowid
    for room, residents in zip(rooms, ROOMMATE_NAMES, strict=True):
        connection.execute(
            "INSERT INTO rooms (id, building_id, number, capacity) VALUES (?, ?, ?, 4)",
            (room, building_id, str(room)),
        )
        for position, name in enumerate(residents, start=1):
            student_id = add_account(
                connection,
                f"resident_{room}_{position}",
                token_urlsafe(),
                name,
                "student",
            )
            connection.execute(
                "INSERT INTO current_assignments (student_id, room_id) VALUES (?, ?)",
                (student_id, room),
            )


# Create and populate a fresh database for the demo or Example Set.
def seed_new_database(path: Path, dataset: str) -> None:
    path.touch(exist_ok=False)
    try:
        initialize_database(path)
        with closing(connect_database(path)) as connection, connection:
            add_account(connection, "jia001", "Jia12345", "Laoshi Jia", "administrator")
            rooms = DEMO_ROOMS if dataset == "demo" else EXAMPLE_ROOMS
            seed_rooms(connection, rooms)
            if dataset == "demo":
                student_id = add_account(
                    connection, STUDENT_USERNAME, DEMO_STUDENT_PASSWORD, "Xuesheng Zhen", "student"
                )
                connection.execute(
                    "INSERT INTO current_assignments (student_id, room_id) VALUES (?, ?)",
                    (student_id, DEMO_ROOMS[0]),
                )
                connection.execute(
                    """
                    INSERT INTO maintenance_requests (id, student_id, room_id, issue)
                    VALUES (501, ?, ?, 'Ceiling light does not work')
                    """,
                    (student_id, DEMO_ROOMS[0]),
                )
    except BaseException:
        path.unlink(missing_ok=True)
        raise


# Add the Example Set assignment and bill after the student completes registration.
def seed_example_after_registration(path: Path) -> bool:
    if not path.is_file():
        raise ValueError("Create an Example Set database with the example command first.")

    with closing(connect_database(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        room = connection.execute(
            """
            SELECT rooms.id
            FROM rooms JOIN buildings ON buildings.id = rooms.building_id
            WHERE buildings.code = ? AND rooms.number = ?
            """,
            (BUILDING_CODE, str(EXAMPLE_ROOMS[0])),
        ).fetchone()
        if room is None:
            raise ValueError("Room 101 is missing. Use the database created by the example command.")

        student = connection.execute(
            "SELECT id FROM accounts WHERE username = ? AND role = 'student'",
            (STUDENT_USERNAME,),
        ).fetchone()
        if student is None:
            raise ValueError("Complete D01 by registering zhen001 as a student first.")

        student_id, room_id = student["id"], room["id"]
        bill = connection.execute(
            "SELECT id FROM bills WHERE student_id = ? AND room_id = ? AND billing_period = ?",
            (student_id, room_id, BILLING_PERIOD),
        ).fetchone()
        if bill is not None:
            return False

        assignment = connection.execute(
            "SELECT room_id FROM current_assignments WHERE student_id = ?", (student_id,)
        ).fetchone()
        if assignment is None:
            connection.execute(
                "INSERT INTO current_assignments (student_id, room_id) VALUES (?, ?)",
                (student_id, room_id),
            )
        elif assignment["room_id"] != room_id:
            raise ValueError("The student already has an assignment outside Room 101.")

        connection.execute(
            """
            INSERT INTO bills
                (student_id, room_id, billing_period, water_fee_cents, electricity_fee_cents)
            VALUES (?, ?, ?, 2000, 4000)
            """,
            (student_id, room_id, BILLING_PERIOD),
        )
        return True


# Parse the seed command and report whether data was created.
def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the dormitory course datasets.")
    parser.add_argument(
        "dataset",
        choices=("demo", "example", "example-after-registration"),
        help="Create a demo or example database, or add the Example Set records after D01.",
    )
    parser.add_argument("database", type=Path, help="Path to the SQLite database file.")
    args = parser.parse_args()

    try:
        if args.dataset == "example-after-registration":
            created = seed_example_after_registration(args.database)
            message = "Added the Room 101 assignment and B01." if created else "B01 already exists."
        else:
            seed_new_database(args.database, args.dataset)
            message = f"Created {args.dataset} database at {args.database}."
    except FileExistsError:
        parser.exit(1, f"Database already exists at {args.database}. Choose a new file path.\n")
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Could not seed database: {error}\n")

    print(message)


if __name__ == "__main__":
    main()
