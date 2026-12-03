"""Validate imported sheet data against yfinance, stock by stock.

Compares, per security in Postgres:
    price (latest quote)          tolerance 5%
    52-week high and low          tolerance 2%
    market cap (crore)            tolerance 5%
    P/E (trailing)                tolerance 10%
    EPS (trailing)                tolerance 10%

Each comparison writes one row to data_quality_checks:
    status = pass | fail | unavailable (yfinance has no value to compare)
Nothing in the data tables is changed.

Raw yfinance values are cached to data/fundamentals/yf_validation_<date>.json.

Usage:
    python db/validate_with_yfinance.py [--target ...] [--limit N] [--sleep 1.0]
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

from decimal import Decimal

import psycopg
import yfinance as yf
from psycopg.types.json import Jsonb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "data", "fundamentals")
from dbconfig import TARGET as DEFAULT_TARGET

TOL = {"price": 5.0, "range_52w": 2.0, "market_cap_cr": 5.0, "pe": 10.0, "eps": 10.0}


def yahoo_ticker(symbol):
    return f"{symbol}.NS"


def fetch_yf(symbol):
    info = yf.Ticker(yahoo_ticker(symbol)).info or {}
    return {
        "regularMarketPrice": info.get("regularMarketPrice") or info.get("currentPrice"),
        "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
        "marketCap": info.get("marketCap"),
        "trailingPE": info.get("trailingPE"),
        "trailingEps": info.get("trailingEps"),
    }


def compare(ours, theirs, tol_pct):
    """Return (status, deviation_pct). unavailable when either side is missing."""
    if ours in (None, 0) or theirs in (None, 0):
        return "unavailable", None
    dev = abs(float(ours) - float(theirs)) / abs(float(theirs)) * 100
    return ("pass" if dev <= tol_pct else "fail"), round(dev, 2)


def latest_sheet_values(conn):
    """Latest sheet price, 52w range, market cap, P/E, EPS per security."""
    sql = """
        SELECT s.id, s.symbol,
               q.price, r.high_52w, r.low_52w,
               f.market_cap_cr, f.pe_ratio, f.eps_inr
        FROM securities s
        LEFT JOIN v_latest_quote q ON q.security_id = s.id
        LEFT JOIN price_ranges_52w r ON r.security_id = s.id
        LEFT JOIN LATERAL (
            SELECT market_cap_cr, pe_ratio, eps_inr FROM fundamental_source_snapshots x
            WHERE x.security_id = s.id AND x.source = 'google_sheet'
            ORDER BY as_of_date DESC LIMIT 1) f ON true
        WHERE q.price IS NOT NULL
        ORDER BY s.symbol
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [c.name for c in cur.description]
        return [{k: (float(v) if isinstance(v, Decimal) else v) for k, v in zip(cols, r)}
                for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=1.0)
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    stamp = dt.date.today().isoformat()
    cache_path = os.path.join(OUT_DIR, f"yf_validation_{stamp}.json")

    with psycopg.connect(args.target) as conn:
        rows = latest_sheet_values(conn)
    if args.limit:
        rows = rows[: args.limit]
    print(f"validating {len(rows)} stocks against yfinance", flush=True)

    cache, summary = {}, {"pass": 0, "fail": 0, "unavailable": 0}
    fail_examples = []
    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('yfinance_validation', 'running') RETURNING id")
        run_id = cur.fetchone()[0]

        for i, r in enumerate(rows, 1):
            sym = r["symbol"]
            try:
                yv = fetch_yf(sym)
            except Exception as e:
                yv = {"error": str(e)[:200]}
            cache[sym] = yv

            checks = {
                "price": (r["price"], yv.get("regularMarketPrice"), TOL["price"]),
                "range_52w_high": (r["high_52w"], yv.get("fiftyTwoWeekHigh"), TOL["range_52w"]),
                "range_52w_low": (r["low_52w"], yv.get("fiftyTwoWeekLow"), TOL["range_52w"]),
                "market_cap_cr": (None if r["market_cap_cr"] is None else float(r["market_cap_cr"]),
                                  None if yv.get("marketCap") is None else yv["marketCap"] / 1e7,
                                  TOL["market_cap_cr"]),
                "pe": (None if r["pe_ratio"] is None else float(r["pe_ratio"]), yv.get("trailingPE"), TOL["pe"]),
                "eps": (None if r["eps_inr"] is None else float(r["eps_inr"]), yv.get("trailingEps"), TOL["eps"]),
            }
            for field, (ours, theirs, tol) in checks.items():
                status, dev = compare(ours, theirs, tol)
                if "error" in yv and theirs is None:
                    status, dev = "unavailable", None
                summary[status] += 1
                detail = {"ours": ours, "yfinance": theirs, "deviation_pct": dev, "tolerance_pct": tol,
                          "result": status}
                # data_quality_checks allows pass|warn|fail; "unavailable" is stored as warn
                db_status = "warn" if status == "unavailable" else status
                cur.execute(
                    """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                       VALUES (%s, 'fundamental_source_snapshots', %s, %s, %s)""",
                    (f"yf_validate:{field}", r["id"], db_status, Jsonb(detail)),
                )
                if status == "fail" and len(fail_examples) < 200:
                    fail_examples.append({"symbol": sym, "field": field, **detail})
            if i % 25 == 0 or i == len(rows):
                conn.commit()
                print(f"{i}/{len(rows)} done  {summary}", flush=True)
            time.sleep(args.sleep)

        cur.execute("""UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s
                       WHERE id=%s""", (len(rows), len(rows), run_id))
        conn.commit()

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"validated_at": dt.datetime.now().isoformat(timespec="seconds"), "summary": summary,
                   "failures": fail_examples, "yfinance": cache}, f, indent=2, default=str)
    print(f"done. summary={summary}. cache={cache_path}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
