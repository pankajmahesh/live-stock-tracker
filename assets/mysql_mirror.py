"""Best-effort MySQL mirror for the live PostgreSQL agents.

PostgreSQL remains the application system of record while the shared-host
MySQL database is introduced.  The live Sheet and Gemini agents call this
module after a successful PostgreSQL commit so their current results are also
available in MySQL.  A MySQL outage must never stop price collection.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import mysql.connector

from pg import connect as pg_connect


logger = logging.getLogger(__name__)

# Tables that grow constantly are mirrored from a short recent window.  Their
# primary keys make the operation idempotent and updates are applied via UPSERT.
RECENT_WINDOWS = {
    # The Sheet job runs every five minutes; a ten-minute window covers a
    # delayed run without continuously re-sending a large 30-minute history.
    "price_quotes": ("quoted_at", "10 minutes"),
    "data_quality_checks": ("checked_at", "2 hours"),
    "ingest_runs": ("started_at", "2 hours"),
}


def _quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def _normalise(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=str, separators=(",", ":"))
    if isinstance(value, datetime) and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _mysql_connection():
    required = ("MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    if not all(os.environ.get(key) for key in required):
        return None
    return mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
        connection_timeout=15,
    )


def mirror_tables(tables: list[str]) -> dict[str, int]:
    """Mirror selected existing PostgreSQL tables to MySQL.

    This is intentionally best-effort: the caller has already committed the
    source transaction, and a future run will retry any unavailable MySQL work.
    """
    try:
        mysql = _mysql_connection()
        if mysql is None:
            return {"skipped": 1}
        counts: dict[str, int] = {}
        with pg_connect() as pg, mysql:
            for table in tables:
                with pg.cursor() as source:
                    source.execute(
                        """SELECT column_name FROM information_schema.columns
                           WHERE table_schema = 'public' AND table_name = %s
                           ORDER BY ordinal_position""",
                        (table,),
                    )
                    names = [row[0] for row in source.fetchall()]
                    if not names:
                        raise ValueError(f"Unknown PostgreSQL table: {table}")
                    if table in RECENT_WINDOWS:
                        column, window = RECENT_WINDOWS[table]
                        source.execute(
                            f"SELECT * FROM {table} WHERE {column} >= now() - %s::interval",
                            (window,),
                        )
                    else:
                        source.execute(f"SELECT * FROM {table}")
                    rows = source.fetchall()

                if not rows:
                    counts[table] = 0
                    continue
                fields = ", ".join(_quote(name) for name in names)
                placeholders = ", ".join(["%s"] * len(names))
                updates = ", ".join(f"{_quote(name)} = VALUES({_quote(name)})" for name in names)
                statement = (
                    f"INSERT INTO {_quote(table)} ({fields}) VALUES ({placeholders}) "
                    f"ON DUPLICATE KEY UPDATE {updates}"
                )
                with mysql.cursor() as target:
                    target.executemany(statement, [tuple(_normalise(value) for value in row) for row in rows])
                mysql.commit()
                counts[table] = len(rows)
        return counts
    except Exception as exc:  # MySQL must not break the live agent.
        logger.warning("MySQL mirror skipped: %s", exc)
        return {"error": 1}
