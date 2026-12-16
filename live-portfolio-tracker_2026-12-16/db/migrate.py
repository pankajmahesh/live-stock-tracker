"""Apply versioned SQL migrations in db/migrations/ to PostgreSQL.

Usage:
    DATABASE_URL=postgresql://user:pass@host:5432/dbname python db/migrate.py

Each migration file runs once, in its own transaction, and is recorded in
schema_migrations. A failed migration rolls back and stops the run.
"""
import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
from dbconfig import TARGET as DEFAULT_URL

BOOTSTRAP = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def pending(conn):
    done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    return [f for f in files if f.stem not in done]


def main() -> int:
    url = os.environ.get("DATABASE_URL", DEFAULT_URL)
    with psycopg.connect(url, autocommit=False) as conn:
        conn.execute(BOOTSTRAP)
        conn.commit()

        todo = pending(conn)
        if not todo:
            print("schema up to date")
            return 0

        for path in todo:
            sql = path.read_text(encoding="utf-8")
            try:
                with conn.transaction():
                    conn.execute(sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,)
                    )
                print(f"applied {path.name}")
            except Exception as e:
                print(f"FAILED {path.name}: {e}", file=sys.stderr)
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
