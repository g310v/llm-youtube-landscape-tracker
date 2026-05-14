import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DATABASE_PATH = os.getenv("DATABASE_PATH", "llm_youtube_tracker.sqlite3")
SCHEMA_PATH = Path("db/schema.sql")


def initialize_database() -> None:
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")

    conn = sqlite3.connect(DATABASE_PATH)

    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        schema_sql = file.read()

    conn.executescript(schema_sql)
    conn.commit()
    conn.close()

    print(f"Database initialized at: {DATABASE_PATH}")


def main() -> None:
    initialize_database()
    print("Pipeline placeholder completed successfully.")


if __name__ == "__main__":
    main()
