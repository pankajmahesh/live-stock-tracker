"""Fetch annual financial statements from yfinance and store one row per stock per fiscal year.

Lines per year: revenue, EBIT, net income, equity, total assets, current liabilities,
operating cash flow, capex, free cash flow. ROE = net income / total equity.
ROCE = EBIT / (total assets - current liabilities). A ratio is NULL if an input is missing or zero.
Raw statements are stored in raw_payloads (source 'yfinance_financials').

Resumable: stocks already stored today are skipped.
Usage: python db/fetch_financials.py [--sleep 0.8] [--limit N]
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import sys
import time

import psycopg
import yfinance as yf
from psycopg.types.json import Jsonb

from dbconfig import TARGET


def cell(df, row_names, col):
    """First available line item among the alternatives, in crore. None if missing."""
    for name in row_names:
        if name in df.index:
            v = df.loc[name, col]
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                return float(v) / 1e7
    return None


def ratio(num, den):
    if num is None or den in (None, 0):
        return None
    return num / den


def statements(yahoo):
    t = yf.Ticker(yahoo)
    return t.income_stmt, t.balance_sheet, t.cashflow


def rows_for(inc, bal, cf):
    cols = sorted(set(inc.columns) | set(bal.columns) | set(cf.columns), reverse=True)[:4]
    out = []
    for c in cols:
        revenue = cell(inc, ["Total Revenue", "Operating Revenue"], c) if c in inc.columns else None
        ebit = cell(inc, ["EBIT", "Operating Income"], c) if c in inc.columns else None
        ni = cell(inc, ["Net Income Common Stockholders", "Net Income"], c) if c in inc.columns else None
        eq = cell(bal, ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"], c) if c in bal.columns else None
        ta = cell(bal, ["Total Assets"], c) if c in bal.columns else None
        cl = cell(bal, ["Current Liabilities"], c) if c in bal.columns else None
        ocf = cell(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities", "Cash Flowsfromusedin Operating Activities Direct"], c) if c in cf.columns else None
        capex = cell(cf, ["Capital Expenditure"], c) if c in cf.columns else None
        if capex is not None:
            capex = -abs(capex)            # capex is reported negative; store as a negative outflow
        fcf = None if ocf is None or capex is None else ocf + capex
        capital = None if ta is None or cl is None else ta - cl
        out.append({
            "fiscal_year_end": c.date(), "revenue_cr": revenue, "ebit_cr": ebit, "net_income_cr": ni,
            "total_equity_cr": eq, "total_assets_cr": ta, "current_liabilities_cr": cl,
            "operating_cf_cr": ocf, "capex_cr": capex, "fcf_cr": fcf,
            "roe": ratio(ni, eq), "roce": ratio(ebit, capital) if capital and capital > 0 else None,
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=0.8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--exclude-screened", action="store_true",
                    help="skip stocks that appear in a screen tab (tab 500 or tab 130)")
    ap.add_argument("--force", action="store_true", help="refetch stocks already fetched today")
    ap.add_argument("--symbols", default="", help="comma-separated symbols to fetch (default: all)")
    args = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        where = "WHERE TRUE" + (" AND id NOT IN (SELECT security_id FROM screener_metrics)" if args.exclude_screened else "")
        cur.execute(f"SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS') FROM securities {where} ORDER BY symbol")
        if args.symbols:
            wanted = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
            cur.execute("SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS') FROM securities WHERE symbol = ANY(%s) ORDER BY symbol", (wanted,))
            todo_override = cur.fetchall()
        else:
            todo_override = None
        todo = cur.fetchall() if todo_override is None else todo_override
        if args.limit:
            todo = todo[: args.limit]
        cur.execute("""SELECT DISTINCT security_id FROM raw_payloads
                       WHERE source = 'yfinance_financials' AND fetched_at::date = CURRENT_DATE""")
        done = {r[0] for r in cur.fetchall()}
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('yfinance_financials', 'running') RETURNING id")
        run_id = cur.fetchone()[0]
        conn.commit()

        counts = {"stored": 0, "years": 0, "no_statements": 0, "skipped": 0, "rejected": 0}
        for i, (sec_id, symbol, yahoo) in enumerate(todo, 1):
            if sec_id in done and not args.force:
                counts["skipped"] += 1
                continue
            try:
                inc, bal, cf = statements(yahoo)
            except Exception as e:
                inc = bal = cf = None
                err = str(e)[:200]
            if inc is None or inc.empty:
                counts["no_statements"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('financials_missing', 'annual_financials', %s, 'warn', %s)""",
                            (sec_id, Jsonb({"symbol": symbol, "yahoo": yahoo})))
            else:
                raw = {"income_stmt": inc.to_json(date_format="iso"), "balance_sheet": bal.to_json(date_format="iso"),
                       "cashflow": cf.to_json(date_format="iso")}
                payload = json.dumps(raw, sort_keys=True)
                cur.execute("""INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                               VALUES (%s, %s, 'yfinance_financials', %s, %s, %s) RETURNING id""",
                            (run_id, sec_id, now, Jsonb(raw), hashlib.sha256(payload.encode()).hexdigest()))
                raw_id = cur.fetchone()[0]
                for r in rows_for(inc, bal, cf):
                    try:
                        with conn.transaction():
                            cur.execute("""INSERT INTO annual_financials (security_id, fiscal_year_end, revenue_cr, ebit_cr,
                                               net_income_cr, total_equity_cr, total_assets_cr, current_liabilities_cr,
                                               operating_cf_cr, capex_cr, fcf_cr, roe, roce, raw_payload_id, fetched_at)
                                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                           ON CONFLICT (security_id, fiscal_year_end) DO UPDATE SET
                                               revenue_cr=EXCLUDED.revenue_cr, ebit_cr=EXCLUDED.ebit_cr,
                                               net_income_cr=EXCLUDED.net_income_cr, total_equity_cr=EXCLUDED.total_equity_cr,
                                               total_assets_cr=EXCLUDED.total_assets_cr,
                                               current_liabilities_cr=EXCLUDED.current_liabilities_cr,
                                               operating_cf_cr=EXCLUDED.operating_cf_cr, capex_cr=EXCLUDED.capex_cr,
                                               fcf_cr=EXCLUDED.fcf_cr, roe=EXCLUDED.roe, roce=EXCLUDED.roce,
                                               raw_payload_id=EXCLUDED.raw_payload_id, fetched_at=EXCLUDED.fetched_at""",
                                        (sec_id, r["fiscal_year_end"], r["revenue_cr"], r["ebit_cr"], r["net_income_cr"],
                                         r["total_equity_cr"], r["total_assets_cr"], r["current_liabilities_cr"],
                                         r["operating_cf_cr"], r["capex_cr"], r["fcf_cr"], r["roe"], r["roce"],
                                         raw_id, now))
                        counts["years"] += 1
                    except psycopg.errors.CheckViolation as e:
                        counts["rejected"] += 1
                        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                                       VALUES ('financials_row_rejected', 'annual_financials', %s, 'fail', %s)""",
                                    (sec_id, Jsonb({"symbol": symbol, "year": str(r["fiscal_year_end"]),
                                                    "error": str(e).splitlines()[0][:200]})))
                counts["stored"] += 1
            if i % 25 == 0:
                conn.commit()
                print(f"{i}/{len(todo)} {counts}", flush=True)
            time.sleep(args.sleep)

        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('financials_fetch_summary', 'ingest_runs', 'pass', %s)""",
                    (Jsonb({**counts, "run_id": run_id}),))
        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                    (len(todo), counts["stored"], run_id))
        conn.commit()
    print(f"done {counts}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
