"""Import cached screener.in company data (data/screener/*.json) into PostgreSQL.

Writes
    screener_company_summary      profit CAGR 3y, sales CAGR 3y, ROE 3y average (percent)
    screener_fundamentals_yearly  free cash flow (INR crore) and ROCE (percent) per fiscal year

Rules
    * a cached file with status 'not_found' is recorded as a data quality check, not imported
    * a stock must already exist in securities (matched by symbol); unknown symbols are recorded
    * values are parsed from screener's text ('-2%' -> -2.0); a value that cannot be read is NULL
    * every write keeps the raw screener payload (raw_payloads) for traceability

Usage: python db/import_screener_company.py [--dir data/screener]
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import sys

import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def pct(v):
    if v is None:
        return None
    m = re.search(r"-?\d+(\.\d+)?", str(v).replace(",", ""))
    return float(m.group(0)) if m else None


def fy_date(label):
    """'Mar 2026' -> 2026-03-31 (screener's fiscal years end in March)."""
    m = re.match(r"([A-Za-z]{3})\s+(\d{4})", label or "")
    if not m:
        return None
    month = {"Mar": 3, "Jun": 6, "Sep": 9, "Dec": 12}.get(m.group(1))
    if not month:
        return None
    year = int(m.group(2))
    last_day = {3: 31, 6: 30, 9: 30, 12: 31}[month]
    return dt.date(year, month, last_day)


def latest_number(values):
    """Return the last usable figure from a Screener period-value mapping."""
    for value in reversed(list((values or {}).values())):
        parsed = pct(value)
        if parsed is not None:
            return parsed
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=TARGET)
    ap.add_argument("--dir", default=os.path.join(ROOT, "data", "screener"))
    args = ap.parse_args()

    today = dt.date.today()
    # Raw Screener pages are retained in the cached files / remote archive;
    # keeping another copy in compact EC2 PostgreSQL exhausts disk space.
    store_raw_payloads = os.environ.get("STORE_RAW_PAYLOADS", "false").lower() in {"1", "true", "yes"}
    stats = {"files": 0, "imported": 0, "not_found": 0, "unknown_symbol": 0, "years": 0}
    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol FROM securities")
        by_symbol = {sym: sid for sid, sym in cur.fetchall()}
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('screener_company', 'running') RETURNING id")
        run_id = cur.fetchone()[0]

        for path in sorted(glob.glob(os.path.join(args.dir, "*.json"))):
            stats["files"] += 1
            doc = json.load(open(path, encoding="utf-8"))
            sym = doc["symbol"]
            if doc.get("status") != "ok":
                stats["not_found"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                               VALUES ('screener_not_found', 'screener_company_summary', 'warn', %s)""",
                            (Jsonb({"symbol": sym, "url": doc.get("url")}),))
                continue
            sid = by_symbol.get(sym)
            if sid is None:
                stats["unknown_symbol"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                               VALUES ('screener_unknown_symbol', 'screener_company_summary', 'warn', %s)""",
                            (Jsonb({"symbol": sym}),))
                continue

            d = doc["data"]
            fetched = dt.datetime.fromisoformat(doc["fetched_at"].replace("Z", "+00:00"))
            raw_id = None
            if store_raw_payloads:
                payload = json.dumps(doc, sort_keys=True)
                cur.execute("""INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                               VALUES (%s, %s, 'screener_company', %s, %s, %s) RETURNING id""",
                            (run_id, sid, fetched, Jsonb(doc), hashlib.sha256(payload.encode()).hexdigest()))
                raw_id = cur.fetchone()[0]

            cagr = d.get("CAGRs", {})
            cur.execute("""INSERT INTO screener_company_summary (security_id, as_of_date, profit_cagr_3y_pct,
                               sales_cagr_3y_pct, roe_3y_pct, raw_payload_id)
                           VALUES (%s, %s, %s, %s, %s, %s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET
                               profit_cagr_3y_pct = EXCLUDED.profit_cagr_3y_pct,
                               sales_cagr_3y_pct = EXCLUDED.sales_cagr_3y_pct,
                               roe_3y_pct = EXCLUDED.roe_3y_pct,
                               raw_payload_id = EXCLUDED.raw_payload_id, built_at = now()""",
                        (sid, today,
                         pct(cagr.get("Compounded Profit Growth", {}).get("3 Years")),
                         pct(cagr.get("Compounded Sales Growth", {}).get("3 Years")),
                         pct(cagr.get("Return on Equity", {}).get("3 Years")),
                         raw_id))

            # The public headline block does not include promoter holding or
            # D/E. Fill them from the cached full Screener sections.
            balance = d.get("balanceSheet", {}).get("data", {}) or {}
            borrowings = latest_number(balance.get("Borrowings"))
            equity_capital = latest_number(balance.get("Equity Capital"))
            reserves = latest_number(balance.get("Reserves"))
            debt_to_equity = (borrowings / (equity_capital + reserves)
                              if borrowings is not None and equity_capital is not None and reserves is not None
                              and equity_capital + reserves > 0 else None)
            shareholding = d.get("shareholding", {}).get("data", {}) or {}
            promoter_pct = latest_number(shareholding.get("Promoters"))
            cur.execute("""INSERT INTO screener_top_ratios (security_id, as_of_date, debt_to_equity, promoter_pct, url)
                           VALUES (%s, %s, %s, %s, %s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET
                             debt_to_equity = COALESCE(EXCLUDED.debt_to_equity, screener_top_ratios.debt_to_equity),
                             promoter_pct = COALESCE(EXCLUDED.promoter_pct, screener_top_ratios.promoter_pct)""",
                        (sid, today, debt_to_equity, promoter_pct, doc.get("url") or f"https://www.screener.in/company/{sym}/"))

            fcf = d.get("cashFlow", {}).get("data", {}).get("Free Cash Flow", {}) or {}
            roce = d.get("ratios", {}).get("data", {}).get("ROCE %", {}) or {}
            for label in sorted(set(fcf) | set(roce)):
                fy = fy_date(label)
                if fy is None:
                    continue
                f_val = fcf.get(label)
                cur.execute("""INSERT INTO screener_fundamentals_yearly (security_id, fiscal_year_end,
                                   free_cash_flow_cr, roce_pct, raw_payload_id)
                               VALUES (%s, %s, %s, %s, %s)
                               ON CONFLICT (security_id, fiscal_year_end) DO UPDATE SET
                                   free_cash_flow_cr = EXCLUDED.free_cash_flow_cr,
                                   roce_pct = EXCLUDED.roce_pct, raw_payload_id = EXCLUDED.raw_payload_id""",
                            (sid, fy, None if f_val is None else float(f_val), pct(roce.get(label)), raw_id))
                stats["years"] += 1
            stats["imported"] += 1

        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('screener_company_import_summary', 'ingest_runs', 'pass', %s)""",
                    (Jsonb({**stats, "run_id": run_id}),))
        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                    (stats["files"], stats["imported"], run_id))
        conn.commit()
    for k, v in stats.items():
        print(f"{k:16} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
