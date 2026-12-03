"""Refresh stock market fields from the NSE Google Sheet export.

Writes only the fields the sheet actually provides. Fields the sheet does not
carry (day change, trend, insight, conviction) are left as they are.
A missing or "#N/A" cell keeps the stored value. It never writes 0.

Sheet columns used (matched case-insensitively):
    Symbol, Price, Volume, marketcap (INR), high52, low52, pe, eps
"""
import csv
import datetime
import io
import logging
import re
import os

import requests

from excluded_symbols import EXCLUDED_SYMBOLS

SHEET_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1dG8k__Px2cLokiJ3wDH2WzGHQuH2bmqDbsWI49TN228/export?format=csv&gid=854190322"
)



logger = logging.getLogger(__name__)


def _parse(raw):
    """'6,973' -> 6973.0, '(14)' -> -14.0, '#N/A' or '' -> None."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.upper() in ("#N/A", "N/A", "-", "#VALUE!", "#REF!"):
        return None
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "")
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


def _positive(raw):
    value = _parse(raw)
    return value if value is not None and value > 0 else None


def _column(row, *names):
    """Look up a column by any of several names, ignoring case and spaces."""
    lookup = {re.sub(r"\s+", "", k).lower(): v for k, v in row.items() if k}
    for name in names:
        value = lookup.get(re.sub(r"\s+", "", name).lower())
        if value is not None:
            return value
    return None


def fetch_live_sheet():
    """Live export only. A stale cache must not be written as if it were current."""
    response = requests.get(SHEET_CSV_URL, timeout=60, allow_redirects=True)
    if response.status_code != 200 or not response.text.strip():
        raise RuntimeError(f"sheet fetch failed: HTTP {response.status_code}")
    return response.text
