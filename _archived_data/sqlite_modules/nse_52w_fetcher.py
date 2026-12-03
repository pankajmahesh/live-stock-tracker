"""52-week range loader: Google Sheet -> nse_52w_analysis (SQLite).

Source: the NSE Google Sheet export (live). If the live fetch fails, falls back
to the last cached export in data/google_sheets_cache/nse_data.csv.
"""
import asyncio
import csv
import io
import logging
import os
import sqlite3
import datetime

import requests

logger = logging.getLogger(__name__)

SHEET_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1dG8k__Px2cLokiJ3wDH2WzGHQuH2bmqDbsWI49TN228/export?format=csv&gid=854190322"
)
CACHE_CSV = os.path.join(
    os.path.dirname(__file__), "..", "data", "google_sheets_cache", "nse_data.csv"
)
DB_FILE = os.path.join(os.path.dirname(__file__), "portfolio.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nse_52w_analysis (
    id INTEGER PRIMARY KEY,
    symbol TEXT UNIQUE NOT NULL,
    name TEXT,
    current_price REAL,
    high_52w REAL,
    low_52w REAL,
    pct_below_52w REAL,
    pct_from_low REAL,
    pe REAL,
    market_cap REAL,
    loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_nse_52w_pct ON nse_52w_analysis(pct_below_52w DESC);
"""


def _num(raw):
    """Parse sheet numbers like '6,973', '(14)', '#N/A'. Returns None if not a positive number."""
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "")
    if not s or s.upper() in ("#N/A", "N/A", "-"):
        return None
    try:
        value = float(s)
    except ValueError:
        return None
    return value if value > 0 else None


def _pe(raw):
    """P/E can legitimately be missing; keep any parseable number, drop '#N/A'."""
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _fetch_csv_text():
    """Return (text, source). Live sheet first, cached export as fallback."""
    try:
        response = requests.get(SHEET_CSV_URL, timeout=60, allow_redirects=True)
        if response.status_code == 200 and response.text.strip():
            return response.text, "google_sheet_live"
        logger.warning(f"52w sheet fetch returned HTTP {response.status_code}, using cache")
    except requests.RequestException as e:
        logger.warning(f"52w sheet fetch failed ({e}), using cache")

    with open(CACHE_CSV, encoding="utf-8") as f:
        return f.read(), "google_sheet_cache"


def _build_rows(csv_text):
    """Turn sheet CSV text into table rows with computed 52-week percentages."""
    rows = []
    for raw in csv.DictReader(io.StringIO(csv_text)):
        symbol = (raw.get("Symbol") or "").strip().upper()
        price = _num(raw.get("Price") or raw.get("CMP"))
        high = _num(raw.get("high52") or raw.get("52 Week High"))
        low = _num(raw.get("low52") or raw.get("52 Week Low"))
        if not symbol or price is None or high is None:
            continue

        pct_below = (high - price) / high * 100
        pct_from_low = (price - low) / low * 100 if low else None
        rows.append((
            symbol,
            (raw.get("Name") or symbol).strip(),
            price,
            high,
            low,
            round(pct_below, 2),
            round(pct_from_low, 2) if pct_from_low is not None else None,
            _pe(raw.get("pe")),
            _num(raw.get("marketcap")),
        ))
    return rows


def _load_sync(csv_text=None):
    if csv_text is None:
        csv_text, source = _fetch_csv_text()
    else:
        source = "google_sheet_live"
    rows = _build_rows(csv_text)
    if not rows:
        return {"ok": False, "error": "No valid rows in 52w source", "source": source}

    conn = sqlite3.connect(DB_FILE, timeout=10)
    try:
        conn.executescript(SCHEMA)
        # Replace the whole table in one transaction so readers never see a half-load.
        with conn:
            conn.execute("DELETE FROM nse_52w_analysis")
            conn.executemany(
                """
                INSERT INTO nse_52w_analysis
                    (symbol, name, current_price, high_52w, low_52w,
                     pct_below_52w, pct_from_low, pe, market_cap)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
    finally:
        conn.close()

    return {
        "ok": True,
        "source": source,
        "loaded": len(rows),
        "timestamp": datetime.datetime.now().isoformat(),
    }


async def run_52w_analysis_job():
    """Load 52-week data from the Google Sheet. Runs the blocking I/O off the event loop."""
    return await asyncio.to_thread(_load_sync)
