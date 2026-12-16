"""Database connection string for the db/ scripts. The value comes from assets/pg.py, which reads .env."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
from pg import pg_url  # noqa: E402

TARGET = pg_url()
