"""Small PostgreSQL adapter for the active FastAPI backend."""
import os
from urllib.parse import urlparse

import psycopg2
from psycopg2.extras import RealDictCursor


def get_pg_connection():
    from pg import pg_url
    return psycopg2.connect(pg_url())


def get_postgres_client():
    """Return a live PostgreSQL connection for backend startup checks."""
    return get_pg_connection()


def query_conviction_history(symbol=None, limit=100):
    """Return completed conviction runs, newest first."""
    """Return PostgreSQL conviction history using the active schema."""
    sql = """
        SELECT s.symbol, cr.final_conviction AS conviction_score,
               cr.verdict, cr.trend, cr.reasoning,
               cr.model, cr.run_at AS timestamp
        FROM conviction_runs cr
        JOIN securities s ON s.id = cr.security_id
        WHERE cr.status = 'success'
    """
    params = []
    if symbol:
        sql += " AND s.symbol = %s"
        params.append(symbol)
    sql += " ORDER BY cr.run_at DESC LIMIT %s"
    params.append(limit or 100)
    with get_pg_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def execute_query(sql, params=(), fetch_one=False):
    with get_pg_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            if fetch_one:
                return cur.fetchone()
            return cur.fetchall()
