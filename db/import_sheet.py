"""Import the NSE Google Sheet (live export) into the PostgreSQL schema.

Usage:
    python db/import_sheet.py [--target <DATABASE_URL from .env>]

What is written, per sheet row with a valid price:
    securities            symbol (upserted; segment and sector are left for the fundamentals import)
    raw_payloads          the raw sheet row as JSON, with its SHA-256
    price_quotes          price, volume, source google_sheet, quoted_at = this run's time
    price_ranges_52w      high52 / low52, as_of = today (upserted)
    fundamental_source_snapshots market cap (crore), P/E, EPS for today (one row per stock per day)

Rules (same as the SQLite importer)
    * "#N/A", blanks and zeros are not written. They are recorded as unknown, not as 0.
    * A row that fails a schema constraint is skipped and recorded in data_quality_checks.
    * Re-running on the same day adds quotes, and does not duplicate daily snapshots.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys

import psycopg
from psycopg.types.json import Jsonb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "assets"))

from excluded_symbols import EXCLUDED_SYMBOLS  # noqa: E402
from sheet_refresh import fetch_live_sheet, _column, _parse, _positive  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402

from dbconfig import TARGET as DEFAULT_TARGET


def run(conn, csv_text):
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()
    # The sheet is the canonical raw source.  Keeping every 30-second row in
    # the small EC2 PostgreSQL volume quickly consumes its disk.  Set this to
    # true only for a temporary forensic capture; the operational values below
    # (quotes, ranges and fundamentals) are always retained.
    store_raw_payloads = os.environ.get("STORE_RAW_PAYLOADS", "false").lower() in {"1", "true", "yes"}
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    counts = {"rows": len(rows), "securities": 0, "quotes": 0, "ranges": 0, "fundamentals": 0,
              "skipped_no_price": 0, "rejected": 0}

    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('google_sheet_live', 'running') RETURNING id")
        run_id = cur.fetchone()[0]

        for row in rows:
            symbol = (_column(row, "Symbol") or "").strip().upper()
            price = _positive(_column(row, "Price", "CMP"))
            if not symbol or price is None or symbol in EXCLUDED_SYMBOLS:
                counts["skipped_no_price"] += 1
                continue

            volume = _positive(_column(row, "Volume"))
            mcap_inr = _positive(_column(row, "marketcap", "Market Cap"))
            pe = _parse(_column(row, "pe"))
            eps = _parse(_column(row, "eps"))
            high52 = _positive(_column(row, "high52", "52 Week High"))
            low52 = _positive(_column(row, "low52", "52 Week Low"))
            payload = json.dumps(row, sort_keys=True)

            # Add a lightweight security record for every valid Sheet symbol. This keeps the
            # full live universe available without importing the historical multi-GB database.
            cur.execute("SELECT id FROM securities WHERE symbol = %s", (symbol,))
            known = cur.fetchone()
            if known is None:
                cur.execute(
                    """INSERT INTO securities (symbol, yahoo_ticker, company_name, validation_status, validated_at)
                       VALUES (%s, %s, %s, 'accepted', %s)
                       RETURNING id""",
                    (symbol, f"{symbol}.NS", symbol, now),
                )
                known = (cur.fetchone()[0],)
                counts["created_securities"] = counts.get("created_securities", 0) + 1
            try:
                with conn.transaction():
                    cur.execute(
                        """UPDATE securities SET validation_status = 'accepted', validated_at = %s
                           WHERE id = %s RETURNING id""",
                        (now, known[0]),
                    )
                    sec_id = cur.fetchone()[0]
                    counts["securities"] += 1

                    raw_id = None
                    if store_raw_payloads:
                        cur.execute(
                            """INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                               VALUES (%s, %s, 'google_sheet_live', %s, %s, %s) RETURNING id""",
                            (run_id, sec_id, now, Jsonb(row), hashlib.sha256(payload.encode()).hexdigest()),
                        )
                        raw_id = cur.fetchone()[0]

                    cur.execute(
                        """INSERT INTO price_quotes (security_id, quoted_at, price, volume, source)
                           VALUES (%s, %s, %s, %s, 'google_sheet') ON CONFLICT DO NOTHING""",
                        (sec_id, now, price, None if volume is None else int(volume)),
                    )
                    counts["quotes"] += 1

                    if high52 and low52 and high52 >= low52:
                        cur.execute(
                            """INSERT INTO price_ranges_52w (security_id, high_52w, low_52w, as_of, source)
                               VALUES (%s, %s, %s, %s, 'google_sheet')
                               ON CONFLICT (security_id) DO UPDATE SET high_52w = EXCLUDED.high_52w,
                                   low_52w = EXCLUDED.low_52w, as_of = EXCLUDED.as_of, source = EXCLUDED.source""",
                            (sec_id, high52, low52, today),
                        )
                        counts["ranges"] += 1

                    cur.execute(
                        """INSERT INTO fundamental_source_snapshots (security_id, as_of_date, source, raw_payload_id,
                               market_cap_cr, pe_ratio, eps_inr)
                           VALUES (%s, %s, 'google_sheet', %s, %s, %s, %s)
                           ON CONFLICT (security_id, as_of_date, source) DO NOTHING""",
                        (sec_id, today, raw_id,
                         None if mcap_inr is None else mcap_inr / 1e7,
                         pe if pe is not None and abs(pe) < 1e6 else None,
                         eps),
                    )
                    counts["fundamentals"] += 1
            except psycopg.errors.CheckViolation as e:
                counts["rejected"] += 1
                cur.execute(
                    """INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('sheet_row_rejected', 'securities', 'fail', %s)""",
                    (Jsonb({"symbol": symbol, "error": str(e).splitlines()[0][:200]}),),
                )

        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
               VALUES ('sheet_import_summary', 'ingest_runs', 'pass', %s)""",
            (Jsonb({**counts, "run_id": run_id}),),
        )
        cur.execute(
            """UPDATE ingest_runs SET status = 'ok', finished_at = now(), rows_received = %s, rows_accepted = %s
               WHERE id = %s""",
            (counts["rows"], counts["quotes"], run_id),
        )
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    args = ap.parse_args()

    csv_text = fetch_live_sheet()
    with psycopg.connect(args.target) as conn:
        counts = run(conn, csv_text)
        conn.commit()
    for k, v in counts.items():
        print(f"{k:18} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
