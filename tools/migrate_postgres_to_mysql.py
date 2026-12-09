#!/usr/bin/env python3
"""Copy the active PostgreSQL database into the configured MySQL database.

The importer intentionally excludes raw_payloads by default. That table holds
source archives (not operational dashboard data) and is retained in the
PostgreSQL dump instead of being copied to shared-host MySQL.

Run on EC2 after MYSQL_* values have been set in .env:
    .venv/bin/python tools/migrate_postgres_to_mysql.py --all
    .venv/bin/python tools/migrate_postgres_to_mysql.py --tables securities,price_quotes

It is safe to resume: rows already present by primary/unique key are ignored.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import mysql.connector
import psycopg
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_BY_DEFAULT = {"raw_payloads"}


def quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def mysql_type(column: dict[str, Any], indexed: bool = False) -> str:
    data_type = column["data_type"]
    if data_type == "bigint":
        return "BIGINT"
    if data_type == "integer":
        return "INT"
    if data_type == "boolean":
        return "TINYINT(1)"
    if data_type == "date":
        return "DATE"
    if data_type == "timestamp with time zone" or data_type == "timestamp without time zone":
        return "DATETIME(6)"
    if data_type == "numeric":
        precision, scale = column["numeric_precision"], column["numeric_scale"]
        return f"DECIMAL({precision},{scale or 0})" if precision else "DECIMAL(38,12)"
    if data_type in {"json", "jsonb", "ARRAY"}:
        return "JSON"
    if data_type == "character":
        return f"CHAR({column['character_maximum_length'] or 1})"
    if data_type in {"character varying", "varchar"}:
        length = column["character_maximum_length"]
        return f"VARCHAR({length})" if length and length <= 16383 else ("VARCHAR(255)" if indexed else "TEXT")
    # MySQL cannot use an unbounded TEXT column in a primary key. PostgreSQL
    # permits it, so preserve the key semantics with a practical identifier
    # length for indexed text while keeping non-key text unbounded.
    return "VARCHAR(255)" if indexed else "TEXT"


def normalise(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=str, separators=(",", ":"))
    if isinstance(value, datetime) and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(value, Decimal):
        return value
    return value


def pg_tables(pg: psycopg.Connection, requested: list[str] | None, include_raw: bool) -> list[str]:
    with pg.cursor() as cur:
        cur.execute(
            """SELECT c.relname
                 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE n.nspname = 'public' AND c.relkind = 'r'
                 ORDER BY CASE WHEN c.relname = 'securities' THEN 0 ELSE 1 END, c.relname"""
        )
        names = [row[0] for row in cur.fetchall()]
    if requested:
        unknown = set(requested) - set(names)
        if unknown:
            raise SystemExit(f"Unknown PostgreSQL tables: {', '.join(sorted(unknown))}")
        return requested
    return [name for name in names if include_raw or name not in EXCLUDED_BY_DEFAULT]


def columns(pg: psycopg.Connection, table: str) -> list[dict[str, Any]]:
    with pg.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(
            """SELECT column_name, data_type, is_nullable, numeric_precision, numeric_scale,
                      character_maximum_length, ordinal_position
                 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = %s
                 ORDER BY ordinal_position""",
            (table,),
        )
        return list(cur.fetchall())


def primary_key(pg: psycopg.Connection, table: str) -> list[str]:
    with pg.cursor() as cur:
        cur.execute(
            """SELECT a.attname
                 FROM pg_constraint con
                 JOIN pg_class rel ON rel.oid = con.conrelid
                 JOIN pg_namespace ns ON ns.oid = rel.relnamespace
                 JOIN unnest(con.conkey) WITH ORDINALITY AS key(attnum, ord) ON true
                 JOIN pg_attribute a ON a.attrelid = rel.oid AND a.attnum = key.attnum
                 WHERE con.contype = 'p' AND ns.nspname = 'public' AND rel.relname = %s
                 ORDER BY key.ord""",
            (table,),
        )
        return [row[0] for row in cur.fetchall()]


def create_table(pg: psycopg.Connection, my: mysql.connector.MySQLConnection, table: str) -> list[str]:
    cols = columns(pg, table)
    pk = primary_key(pg, table)
    definitions = [
        f"{quote(c['column_name'])} {mysql_type(c, c['column_name'] in pk)} {'NOT NULL' if c['is_nullable'] == 'NO' else 'NULL'}"
        for c in cols
    ]
    if pk:
        definitions.append("PRIMARY KEY (" + ", ".join(quote(name) for name in pk) + ")")
    statement = f"CREATE TABLE IF NOT EXISTS {quote(table)} (" + ", ".join(definitions) + ") ENGINE=InnoDB"
    with my.cursor() as cur:
        cur.execute(statement)
    my.commit()
    return [c["column_name"] for c in cols]


def copy_table(pg: psycopg.Connection, my: mysql.connector.MySQLConnection, table: str, batch_size: int) -> int:
    names = create_table(pg, my, table)
    fields = ", ".join(quote(name) for name in names)
    placeholders = ", ".join(["%s"] * len(names))
    insert = f"INSERT IGNORE INTO {quote(table)} ({fields}) VALUES ({placeholders})"
    copied = 0
    with pg.cursor(name=f"mysql_copy_{table}") as source, my.cursor() as target:
        source.execute(f"SELECT {', '.join(psycopg.sql.Identifier(name).as_string(pg) for name in names)} FROM {psycopg.sql.Identifier(table).as_string(pg)}")
        while rows := source.fetchmany(batch_size):
            target.executemany(insert, [tuple(normalise(value) for value in row) for row in rows])
            my.commit()
            copied += len(rows)
            print(f"{table}: {copied:,} rows copied", flush=True)
    return copied


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="copy every PostgreSQL base table except raw_payloads")
    parser.add_argument("--include-raw-payloads", action="store_true")
    parser.add_argument("--tables", help="comma-separated table list")
    parser.add_argument("--batch-size", type=int, default=2_000)
    args = parser.parse_args()
    if not args.all and not args.tables:
        parser.error("choose --all or --tables")

    env = dotenv_values(ROOT / ".env")
    required = ["MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD"]
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise SystemExit("Missing .env values: " + ", ".join(missing))
    requested = [part.strip() for part in args.tables.split(",") if part.strip()] if args.tables else None
    pg_url = env.get("DATABASE_URL", "postgresql:///portfolio_tracker")
    my = mysql.connector.connect(
        host=env["MYSQL_HOST"], port=int(env.get("MYSQL_PORT") or 3306),
        user=env["MYSQL_USER"], password=env["MYSQL_PASSWORD"], database=env["MYSQL_DATABASE"],
        connection_timeout=30,
    )
    with psycopg.connect(pg_url) as pg:
        tables = pg_tables(pg, requested, args.include_raw_payloads)
        for table in tables:
            print(f"Migrating {table}…", flush=True)
            copy_table(pg, my, table, args.batch_size)
    my.close()
    print("Migration complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
