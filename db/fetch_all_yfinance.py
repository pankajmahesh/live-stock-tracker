"""Fetch the full yfinance record for every security and load it into PostgreSQL.

For each security:
    raw_payloads           full yfinance info JSON (source 'yfinance_full'), with SHA-256
    securities             company_name, sector, industry, segment, yahoo_ticker
    fundamental_source_snapshots  source 'yfinance', as_of = today (upserted)
    price_quotes           yfinance price, volume, day change % (source 'yfinance')

Failures are retried with backoff. A stock that still has no data is recorded in
data_quality_checks as 'yf_fetch_missing'; nothing is filled with a default.

Resumable: stocks already fetched today (raw_payloads with source 'yfinance_full') are skipped.

Usage:
    python db/fetch_all_yfinance.py [--target ...] [--sleep 0.6] [--limit N]
"""
import argparse
import datetime as dt
import hashlib
import json
import sys
import time

import psycopg
import yfinance as yf
from psycopg.types.json import Jsonb

from dbconfig import TARGET as DEFAULT_TARGET
RETRIES = 3


def validate_info(info):
    """Return (valid, reason) without inventing or repairing provider values."""
    if not isinstance(info, dict) or not info:
        return False, "empty provider response"
    price = info.get("regularMarketPrice") or info.get("currentPrice")
    if price is not None and (not isinstance(price, (int, float)) or price <= 0):
        return False, "invalid price"
    for field in ("fiftyTwoWeekHigh", "fiftyTwoWeekLow"):
        value = info.get(field)
        if value is not None and (not isinstance(value, (int, float)) or value <= 0):
            return False, f"invalid {field}"
    high = info.get("fiftyTwoWeekHigh")
    low = info.get("fiftyTwoWeekLow")
    if high is not None and low is not None and low > high:
        return False, "52-week low exceeds high"
    for field in ("heldPercentInsiders",):
        value = info.get(field)
        if value is not None and (not isinstance(value, (int, float)) or not 0 <= value <= 1):
            return False, f"invalid {field}"
    for field in ("marketCap", "totalRevenue", "totalDebt", "totalCash", "averageVolume"):  # cash flows may be negative
        value = info.get(field)
        if value is not None and (not isinstance(value, (int, float)) or value < 0):
            return False, f"invalid {field}"
    return True, None


def fetch_info(yahoo):
    last = None
    for attempt in range(RETRIES):
        try:
            info = yf.Ticker(yahoo).info or {}
            if info:
                return info, None
            last = "empty response"
        except Exception as e:  # network, rate limit, bad symbol
            last = str(e)[:200]
        time.sleep(2 ** attempt)
    return None, last


def cr(v):
    return None if v is None else v / 1e7


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    ap.add_argument("--sleep", type=float, default=0.6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--exclude-screened", action="store_true",
                    help="skip stocks that appear in a screen tab (tab 500 or tab 130)")
    ap.add_argument("--force", action="store_true", help="refetch stocks already fetched today")
    ap.add_argument("--only-missing", action="store_true", help="only stocks with no yfinance record yet")
    ap.add_argument("--symbols", default="", help="comma-separated symbols to fetch, e.g. PIRAMALFIN,POONAWALLA")
    args = ap.parse_args()

    today = dt.date.today()
    now = dt.datetime.now(dt.timezone.utc)
    counts = {"fetched": 0, "skipped_done_today": 0, "missing": 0, "rejected": 0}

    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        where = "WHERE TRUE" + (" AND id NOT IN (SELECT security_id FROM screener_metrics)" if args.exclude_screened else "")
        if args.symbols:
            wanted = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
            where += " AND symbol = ANY(%s)"
            cur.execute(f"""SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS')
                           FROM securities {where} ORDER BY symbol""", (wanted,))
            todo = cur.fetchall()
            where = None
        if args.only_missing:
            where += " AND id NOT IN (SELECT security_id FROM raw_payloads WHERE source = 'yfinance_full')"
        if where is not None:
            cur.execute(f"""SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS')
                           FROM securities {where} ORDER BY symbol""")
            todo = cur.fetchall()
        if args.limit:
            todo = todo[: args.limit]

        cur.execute("""SELECT security_id FROM raw_payloads WHERE source = 'yfinance_full'
                       AND fetched_at::date = CURRENT_DATE""")
        done_today = {r[0] for r in cur.fetchall()}

        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('yfinance_full', 'running') RETURNING id")
        run_id = cur.fetchone()[0]
        conn.commit()

        for i, (sec_id, symbol, yahoo) in enumerate(todo, 1):
            if sec_id in done_today and not args.force:
                counts["skipped_done_today"] += 1
                continue

            info, err = fetch_info(yahoo)
            if info is None:
                counts["missing"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('yf_fetch_missing', 'securities', %s, 'warn', %s)""",
                            (sec_id, Jsonb({"symbol": symbol, "yahoo": yahoo, "error": err})))
                time.sleep(args.sleep)
                continue

            valid, validation_error = validate_info(info)
            if not valid:
                counts["rejected"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('yf_row_rejected', 'securities', %s, 'fail', %s)""",
                            (sec_id, Jsonb({"symbol": symbol, "yahoo": yahoo, "error": validation_error})))
                time.sleep(args.sleep)
                continue

            payload = json.dumps(info, sort_keys=True, default=str)
            sha = hashlib.sha256(payload.encode()).hexdigest()
            try:
                with conn.transaction():
                    cur.execute("""INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                                   VALUES (%s, %s, 'yfinance_full', %s, %s, %s) RETURNING id""",
                                (run_id, sec_id, now, Jsonb(json.loads(payload)), sha))
                    raw_id = cur.fetchone()[0]

                    segment = "bank_nbfc" if info.get("sector") == "Financial Services" else "corporate"
                    cur.execute("""UPDATE securities SET
                                       company_name = COALESCE(%s, company_name),
                                       sector = COALESCE(%s, sector),
                                       industry = COALESCE(%s, industry),
                                       segment = %s,
                                       yahoo_ticker = %s
                                   WHERE id = %s""",
                                (info.get("longName") or info.get("shortName"), info.get("sector"),
                                 info.get("industry"), segment, yahoo, sec_id))

                    de = info.get("debtToEquity")
                    ins = info.get("heldPercentInsiders")
                    cur.execute("""INSERT INTO fundamental_source_snapshots (security_id, as_of_date, source, raw_payload_id,
                               market_cap_cr, pe_ratio, pb_ratio, eps_inr, revenue_cr, operating_cf_cr, fcf_cr,
                               total_debt_cr, total_cash_cr, roe, roa, operating_margin, profit_margin,
                               revenue_growth, earnings_growth, debt_to_equity, insider_holding_pct, avg_volume)
                           VALUES (%s,%s,'yfinance',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, as_of_date, source) DO UPDATE SET
                               raw_payload_id = EXCLUDED.raw_payload_id,
                               market_cap_cr = COALESCE(EXCLUDED.market_cap_cr, fundamental_source_snapshots.market_cap_cr),
                               pe_ratio = COALESCE(EXCLUDED.pe_ratio, fundamental_source_snapshots.pe_ratio),
                               pb_ratio = COALESCE(EXCLUDED.pb_ratio, fundamental_source_snapshots.pb_ratio),
                               eps_inr = COALESCE(EXCLUDED.eps_inr, fundamental_source_snapshots.eps_inr),
                               revenue_cr = COALESCE(EXCLUDED.revenue_cr, fundamental_source_snapshots.revenue_cr),
                               operating_cf_cr = COALESCE(EXCLUDED.operating_cf_cr, fundamental_source_snapshots.operating_cf_cr),
                               fcf_cr = COALESCE(EXCLUDED.fcf_cr, fundamental_source_snapshots.fcf_cr),
                               total_debt_cr = COALESCE(EXCLUDED.total_debt_cr, fundamental_source_snapshots.total_debt_cr),
                               total_cash_cr = COALESCE(EXCLUDED.total_cash_cr, fundamental_source_snapshots.total_cash_cr),
                               roe = COALESCE(EXCLUDED.roe, fundamental_source_snapshots.roe),
                               roa = COALESCE(EXCLUDED.roa, fundamental_source_snapshots.roa),
                               operating_margin = COALESCE(EXCLUDED.operating_margin, fundamental_source_snapshots.operating_margin),
                               profit_margin = COALESCE(EXCLUDED.profit_margin, fundamental_source_snapshots.profit_margin),
                               revenue_growth = COALESCE(EXCLUDED.revenue_growth, fundamental_source_snapshots.revenue_growth),
                               earnings_growth = COALESCE(EXCLUDED.earnings_growth, fundamental_source_snapshots.earnings_growth),
                               debt_to_equity = COALESCE(EXCLUDED.debt_to_equity, fundamental_source_snapshots.debt_to_equity),
                               insider_holding_pct = COALESCE(EXCLUDED.insider_holding_pct, fundamental_source_snapshots.insider_holding_pct),
                               avg_volume = COALESCE(EXCLUDED.avg_volume, fundamental_source_snapshots.avg_volume)"""
,
                                (sec_id, today, raw_id,
                                 cr(info.get("marketCap")), info.get("trailingPE"), info.get("priceToBook"),
                                 info.get("trailingEps"), cr(info.get("totalRevenue")),
                                 cr(info.get("operatingCashflow")), cr(info.get("freeCashflow")),
                                 cr(info.get("totalDebt")), cr(info.get("totalCash")),
                                 info.get("returnOnEquity"), info.get("returnOnAssets"),
                                 info.get("operatingMargins"), info.get("profitMargins"),
                                 info.get("revenueGrowth"), info.get("earningsGrowth"),
                                 None if de is None else de / 100,
                                 None if ins is None or not (0 <= ins <= 1) else ins * 100,  # >100% is a data error: NULL
                                 None if info.get("averageVolume") is None else int(info["averageVolume"])))

                    price = info.get("regularMarketPrice") or info.get("currentPrice")
                    if price and price > 0:
                        vol = info.get("regularMarketVolume") or info.get("volume")
                        cur.execute("""INSERT INTO price_quotes (security_id, quoted_at, price, day_change_pct, volume, source)
                                       VALUES (%s, %s, %s, %s, %s, 'yfinance') ON CONFLICT DO NOTHING""",
                                    (sec_id, now, price, info.get("regularMarketChangePercent"),
                                     None if not vol else int(vol)))
                counts["fetched"] += 1
            except psycopg.errors.CheckViolation as e:
                counts["rejected"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('yf_row_rejected', 'fundamental_source_snapshots', %s, 'fail', %s)""",
                            (sec_id, Jsonb({"symbol": symbol, "error": str(e).splitlines()[0][:200]})))

            if i % 25 == 0:
                conn.commit()
                print(f"{i}/{len(todo)} {counts}", flush=True)
            time.sleep(args.sleep)

        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('yfinance_full_summary', 'ingest_runs', 'pass', %s)""",
                    (Jsonb({**counts, "run_id": run_id}),))
        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                    (len(todo), counts["fetched"], run_id))
        conn.commit()
    print(f"done {counts}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
