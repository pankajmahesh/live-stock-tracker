"""PostgreSQL connection for the assets/ and db/ modules.

The connection string comes from DATABASE_URL, or from PG_* settings. Both can be set in the project's .env file,
which is git-ignored. There is no built-in password.
"""
import os
from pathlib import Path
from urllib.parse import quote

import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)


def pg_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    password = os.environ.get("PG_PASSWORD")
    if not password:
        raise RuntimeError("Set DATABASE_URL or PG_PASSWORD in .env (see .env)")
    return "postgresql://{u}:{p}@{h}:{port}/{d}".format(
        u=os.environ.get("PG_USER", "portfolio"),
        p=quote(password, safe=""),
        h=os.environ.get("PG_HOST", "localhost"),
        port=os.environ.get("PG_PORT", "5433"),
        d=os.environ.get("PG_DATABASE", "portfolio_tracker"))


def connect():
    return psycopg.connect(pg_url())
