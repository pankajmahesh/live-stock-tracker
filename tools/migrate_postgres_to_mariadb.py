#!/usr/bin/env python3
"""Replace the tracker tables in MariaDB with a PostgreSQL database snapshot.

The command is intentionally explicit: --replace drops and recreates only the
tracker's public tables plus the two AI memory tables. It is safe to retry from
the beginning after an interruption.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import mysql.connector
import psycopg
from psycopg import sql


def q(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def target_name(schema: str, table: str) -> str:
    return f"ai_{table}" if schema == "ai" else table


def mysql_type(col: dict[str, Any], indexed: bool) -> str:
    kind = col["data_type"]
    if kind == "bigint": return "BIGINT"
    if kind in {"integer", "smallint"}: return "INT"
    if kind in {"double precision", "real"}: return "DOUBLE"
    if kind == "boolean": return "TINYINT(1)"
    if kind == "date": return "DATE"
    if "timestamp" in kind: return "DATETIME(6)"
    if kind == "numeric":
        p, s = col["numeric_precision"], col["numeric_scale"]
        return f"DECIMAL({p},{s or 0})" if p else "DECIMAL(38,12)"
    if kind in {"json", "jsonb", "ARRAY"}: return "JSON"
    if kind == "bytea": return "LONGBLOB"
    if kind in {"character varying", "character"}:
        size = col["character_maximum_length"]
        return f"VARCHAR({size})" if size and size <= 16383 else ("VARCHAR(255)" if indexed else "TEXT")
    return "VARCHAR(255)" if indexed else "TEXT"


def normalise(value: Any) -> Any:
    if isinstance(value, bool): return int(value)
    if isinstance(value, (dict, list)): return json.dumps(value, default=str, separators=(",", ":"))
    if isinstance(value, datetime) and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(value, Decimal): return value
    return value


def tables(pg: psycopg.Connection) -> list[tuple[str, str]]:
    with pg.cursor() as cur:
        cur.execute("""SELECT n.nspname, c.relname
                       FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                      WHERE n.nspname IN ('public','ai') AND c.relkind='r'
                      ORDER BY n.nspname, c.relname""")
        return list(cur.fetchall())


def columns(pg: psycopg.Connection, schema: str, table: str) -> list[dict[str, Any]]:
    with pg.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("""SELECT column_name, data_type, is_nullable, numeric_precision,
                              numeric_scale, character_maximum_length
                       FROM information_schema.columns
                      WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position""", (schema, table))
        return list(cur.fetchall())


def primary_key(pg: psycopg.Connection, schema: str, table: str) -> list[str]:
    with pg.cursor() as cur:
        cur.execute("""SELECT a.attname
                       FROM pg_constraint con
                       JOIN pg_class rel ON rel.oid=con.conrelid
                       JOIN pg_namespace ns ON ns.oid=rel.relnamespace
                       JOIN unnest(con.conkey) WITH ORDINALITY k(attnum, ord) ON true
                       JOIN pg_attribute a ON a.attrelid=rel.oid AND a.attnum=k.attnum
                      WHERE con.contype='p' AND ns.nspname=%s AND rel.relname=%s
                      ORDER BY k.ord""", (schema, table))
        return [r[0] for r in cur.fetchall()]


def recreate(my, pg, schema: str, table: str) -> list[str]:
    name, cols, pk = target_name(schema, table), columns(pg, schema, table), primary_key(pg, schema, table)
    definitions = [f"{q(c['column_name'])} {mysql_type(c, c['column_name'] in pk)} "
                   f"{'NOT NULL' if c['is_nullable'] == 'NO' else 'NULL'}" for c in cols]
    if pk: definitions.append("PRIMARY KEY (" + ", ".join(q(c) for c in pk) + ")")
    with my.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {q(name)}")
        cur.execute(f"CREATE TABLE {q(name)} (" + ", ".join(definitions) + ") ENGINE=InnoDB")
    my.commit()
    return [c["column_name"] for c in cols]


def copy_table(my, pg, schema: str, table: str, batch_size: int, reconnect_every: int) -> int:
    name, names = target_name(schema, table), recreate(my, pg, schema, table)
    select = sql.SQL("SELECT {} FROM {}.{}").format(sql.SQL(", ").join(map(sql.Identifier, names)), sql.Identifier(schema), sql.Identifier(table))
    insert = f"INSERT INTO {q(name)} (" + ", ".join(q(c) for c in names) + ") VALUES (" + ", ".join(["%s"] * len(names)) + ")"
    copied = 0
    with pg.cursor(name=f"copy_{schema}_{table}") as source, my.cursor() as target:
        source.execute(select)
        batches = 0
        while rows := source.fetchmany(batch_size):
            values = [tuple(normalise(v) for v in row) for row in rows]
            try:
                target.executemany(insert, values)
                my.commit()
            except mysql.connector.Error as exc:
                # Shared-host MariaDB can close a long-running client socket.
                # Reconnect and replay the uncommitted batch only.
                print(f"{schema}.{table}: reconnecting after {exc}", flush=True)
                try:
                    target.close()
                except Exception:
                    pass
                my.reconnect(attempts=5, delay=3)
                target = my.cursor()
                target.executemany(insert, values)
                my.commit()
            copied += len(rows)
            batches += 1
            if batches % reconnect_every == 0:
                target.close()
                my.reconnect(attempts=5, delay=3)
                target = my.cursor()
            print(f"{schema}.{table}: {copied:,} rows", flush=True)
    return copied


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true", required=True)
    parser.add_argument("--source", required=True, help="PostgreSQL connection URL")
    parser.add_argument("--batch-size", type=int, default=250)
    parser.add_argument("--reconnect-every", type=int, default=100,
                        help="refresh the shared-host MariaDB connection every N batches")
    parser.add_argument("--tables", help="comma-separated source tables to replace; use ai.table for AI tables")
    args = parser.parse_args()
    required = ("MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    missing = [k for k in required if not os.getenv(k)]
    if missing: raise SystemExit("Missing: " + ", ".join(missing))
    my = mysql.connector.connect(host=os.environ["MYSQL_HOST"], port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"], database=os.environ["MYSQL_DATABASE"],
        connection_timeout=60, read_timeout=600, write_timeout=600)
    with psycopg.connect(args.source) as pg:
        with my.cursor() as cur: cur.execute("SET FOREIGN_KEY_CHECKS=0")
        selected = tables(pg)
        if args.tables:
            wanted = {item.strip() for item in args.tables.split(",") if item.strip()}
            selected = [(schema, table) for schema, table in selected
                        if table in wanted or f"{schema}.{table}" in wanted]
            missing = wanted - {table for _, table in selected} - {f"{schema}.{table}" for schema, table in selected}
            if missing:
                raise SystemExit("Unknown tables: " + ", ".join(sorted(missing)))
        for schema, table in selected:
            copy_table(my, pg, schema, table, args.batch_size, args.reconnect_every)
        with my.cursor() as cur: cur.execute("SET FOREIGN_KEY_CHECKS=1")
        my.commit()
    my.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
