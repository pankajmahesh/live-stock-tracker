"""Load the data we already have into PostgreSQL. No external fetching.

What is loaded
    securities             yahoo_ticker for all stocks (SYMBOL.NS)
                           company_name, sector, industry, segment for stocks in the yfinance file
    raw_payloads           one per yfinance stock entry, with SHA-256
    fundamental_source_snapshots  source 'yfinance', as_of = the yfinance fetch date, for stocks in the file

What is not loaded (no source yet)
    day_change_pct, price_quotes for non-sheet sources, ingest errors
    All other stocks' company, sector, and fundamentals: waiting for the external fetch.

Units follow the schema: money in crore, ratios as decimals, debt to equity as a ratio.
Usage:
    python db/load_what_we_have.py [--target ...]
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import sys

import psycopg
from psycopg.types.json import Jsonb

HERE = os.path.dirname(os.path.abspath(__file__))
FUND_GLOB = os.path.join(HERE, "..", "data", "fundamentals", "fundamentals_*.json")
from dbconfig import TARGET as DEFAULT_TARGET


def cr(v):
    return None if v is None else v / 1e7


def pct_to_ratio(v):
    return None if v is None else v / 100


def frac_to_pct(v):
    return None if v is None else v * 100


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    args = ap.parse_args()

    path = sorted(glob.glob(FUND_GLOB))[-1]
    raw = open(path, "rb").read()
    doc = json.loads(raw)
    fetched = dt.date.fromisoformat(doc["fetched_at"][:10])
    stats = {"tickers_set": 0, "company_set": 0, "raw_payloads": 0, "fundamentals": 0, "rejected": 0}

    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('yfinance_file', 'running') RETURNING id")
        run_id = cur.fetchone()[0]

        # yahoo_ticker for every stock that does not have one
        cur.execute("UPDATE securities SET yahoo_ticker = symbol || '.NS' WHERE yahoo_ticker IS NULL")
        stats["tickers_set"] = cur.rowcount

        for s in doc["stocks"]:
            sym = s["symbol"]
            cur.execute("SELECT id FROM securities WHERE symbol = %s", (sym,))
            row = cur.fetchone()
            if row is None:
                continue
            sec_id = row[0]
            segment = "bank_nbfc" if s.get("sector") == "Financial Services" else "corporate"

            cur.execute(
                """UPDATE securities SET company_name = %s, sector = %s, industry = %s, segment = %s,
                       yahoo_ticker = %s WHERE id = %s""",
                (s.get("longName"), s.get("sector"), s.get("industry"), segment, s.get("yahoo_ticker"), sec_id),
            )
            stats["company_set"] += 1

            payload = json.dumps(s, sort_keys=True, default=str)
            cur.execute(
                """INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                   VALUES (%s, %s, 'yfinance', %s, %s, %s) RETURNING id""",
                (run_id, sec_id, dt.datetime.combine(fetched, dt.time.min, dt.timezone.utc),
                 Jsonb(json.loads(payload)), hashlib.sha256(payload.encode()).hexdigest()),
            )
            raw_id = cur.fetchone()[0]
            stats["raw_payloads"] += 1

            try:
                with conn.transaction():
                    cur.execute(
                        """INSERT INTO fundamental_source_snapshots (security_id, as_of_date, source, raw_payload_id,
                               market_cap_cr, pe_ratio, pb_ratio, eps_inr, revenue_cr, operating_cf_cr, fcf_cr,
                               total_debt_cr, total_cash_cr, roe, roa, operating_margin, profit_margin,
                               revenue_growth, earnings_growth, debt_to_equity, insider_holding_pct, avg_volume)
                           VALUES (%s,%s,'yfinance',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, as_of_date, source) DO NOTHING""",
                        (sec_id, fetched, raw_id,
                         cr(s.get("marketCap")), s.get("trailingPE"), s.get("priceToBook"), s.get("trailingEps"),
                         cr(s.get("totalRevenue")), cr(s.get("operatingCashflow")), cr(s.get("freeCashflow")),
                         cr(s.get("totalDebt")), cr(s.get("totalCash")),
                         s.get("returnOnEquity"), s.get("returnOnAssets"), s.get("operatingMargins"),
                         s.get("profitMargins"), s.get("revenueGrowth"), s.get("earningsGrowth"),
                         pct_to_ratio(s.get("debtToEquity")), frac_to_pct(s.get("heldPercentInsiders")),
                         None if s.get("averageVolume") is None else int(s["averageVolume"])),
                    )
                    stats["fundamentals"] += 1
            except psycopg.errors.CheckViolation as e:
                stats["rejected"] += 1
                cur.execute(
                    """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                       VALUES ('yfinance_row_rejected', 'fundamental_source_snapshots', %s, 'fail', %s)""",
                    (sec_id, Jsonb({"error": str(e).splitlines()[0][:200]})),
                )

        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
               VALUES ('load_what_we_have_summary', 'ingest_runs', 'pass', %s)""",
            (Jsonb({**stats, "source_file": os.path.basename(path)}),),
        )
        cur.execute(
            """UPDATE ingest_runs SET status = 'ok', finished_at = now(), rows_received = %s, rows_accepted = %s
               WHERE id = %s""",
            (len(doc["stocks"]), stats["fundamentals"], run_id),
        )
        conn.commit()

    for k, v in stats.items():
        print(f"{k:16} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
