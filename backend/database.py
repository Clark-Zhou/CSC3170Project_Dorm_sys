import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


# Open a database connection with foreign keys enabled and named result columns.
def connect_database(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    return connection


# Create the tables and constraints without resetting existing records.
def initialize_database(path: str | Path) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with closing(connect_database(path)) as connection:
        connection.executescript(schema)


# Run schema initialization for the database file supplied on the command line.
def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize the dormitory database.")
    parser.add_argument("database", type=Path, help="Path to the SQLite database file.")
    args = parser.parse_args()
    initialize_database(args.database)
    print(f"Database initialized: {args.database}")


if __name__ == "__main__":
    main()
