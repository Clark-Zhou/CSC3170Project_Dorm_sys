import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.database import connect_database, initialize_database
from backend.dormitory import PENDING_ROOM_CHANGES_SQL


ROOM_COUNT = 256
STUDENT_COUNT = 512
HISTORY_PER_STUDENT = 16
PENDING_EVERY = 16
QUEUE_INDEX_SQL = """
    CREATE INDEX pending_room_changes_by_id
    ON room_change_requests (id)
    WHERE status = 'pending'
"""


# Populate the temporary database with a fixed distribution of room changes.
def seed_analysis_data(db: sqlite3.Connection) -> None:
    with db:
        db.execute("INSERT INTO buildings (id, code) VALUES (1, 'P1')")
        db.executemany(
            "INSERT INTO rooms (id, building_id, number, capacity) VALUES (?, 1, ?, 4)",
            [(room, f"P{room:03d}") for room in range(1, ROOM_COUNT + 1)],
        )
        db.execute(
            """
            INSERT INTO accounts (id, username, password_hash, full_name, role)
            VALUES (1, 'analysis_admin', 'analysis-only', 'Analysis Admin', 'administrator')
            """
        )
        db.executemany(
            """
            INSERT INTO accounts (id, username, password_hash, full_name, role)
            VALUES (?, ?, 'analysis-only', ?, 'student')
            """,
            [
                (student + 1, f"student_{student:04d}", f"Analysis Student {student:04d}")
                for student in range(1, STUDENT_COUNT + 1)
            ],
        )

        assignments = []
        requests = []
        for student in range(1, STUDENT_COUNT + 1):
            student_id = student + 1
            source = (student - 1) % ROOM_COUNT + 1
            target = source % ROOM_COUNT + 1
            for sequence in range(HISTORY_PER_STUDENT):
                day = f"2026-10-{sequence + 1:02d}"
                approved = sequence % 4 < 2
                status = "approved" if approved else "rejected"
                requests.append(
                    (student_id, source, target, status, f"{day} 08:00:00", 1, f"{day} 10:00:00")
                )
                if approved:
                    source, target = target, source
            assignments.append((student_id, source))
            if student % PENDING_EVERY == 0:
                requests.append(
                    (student_id, source, target, "pending", "2026-11-01 08:00:00", None, None)
                )
        db.executemany(
            "INSERT INTO current_assignments (student_id, room_id) VALUES (?, ?)", assignments
        )
        db.executemany(
            """
            INSERT INTO room_change_requests
                (student_id, source_room_id, target_room_id, status, created_at, decided_by, decided_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            requests,
        )


# Print SQLite's query plan using the actual administrator queue SQL.
def print_plan(db: sqlite3.Connection, label: str) -> None:
    print(f"\n{label}")
    for row in db.execute("EXPLAIN QUERY PLAN " + PENDING_ROOM_CHANGES_SQL):
        print(f"  {row['detail']}")


# Compare both plans and verify that adding the index preserves the full result.
def main() -> None:
    with TemporaryDirectory(prefix="housing-query-") as directory:
        path = Path(directory) / "analysis.sqlite3"
        initialize_database(path)
        with closing(connect_database(path)) as db:
            seed_analysis_data(db)
            db.execute("ANALYZE")
            total = db.execute("SELECT count(*) FROM room_change_requests").fetchone()[0]
            before = db.execute(PENDING_ROOM_CHANGES_SQL).fetchall()
            print(f"SQLite {sqlite3.sqlite_version} | {total:,} requests | {len(before):,} pending")
            print_plan(db, "Before adding the queue index")

            db.execute(QUEUE_INDEX_SQL)
            db.execute("ANALYZE")
            print_plan(db, "After adding the queue index")
            after = db.execute(PENDING_ROOM_CHANGES_SQL).fetchall()

            if len(before) != STUDENT_COUNT // PENDING_EVERY or before != after:
                raise RuntimeError("The query returned unexpected rows after the index comparison.")
            print(f"\nVerified {len(after)} identical rows in the same order.")


if __name__ == "__main__":
    main()
