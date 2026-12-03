"""Load a sample of stocks from the existing data into the platinum schema.

Usage:
    python db/load_sample.py --target postgresql://user:pass@host:port/db \
        --symbols RELIANCE,WIPRO,TMCV,HEROMOTOCO,AXISBANK [--dry-run]

Sources (read-only):
    assets/portfolio.db                         live SQLite (stocks_master, nse_52w_analysis,
                                                 nse_insider_trades, earnings_data, workflow_health,
                                                 data_quarantine)
    _archived_data/portfolio_root_2026-10-11.db archived SQLite (price_history, analyst_ratings,
                                                 block_deals, conviction_history)
    data/fundamentals/fundamentals_*.json       yfinance fundamentals (latest file)

Rules
    * Placeholder values become NULL, not copies: stocks_master day_change = 0 and
      high52w/low52w = 0 are unknown, not real.
    * Every row keeps its source tag. Legacy values are tagged legacy_*.
    * Rows that fail a schema constraint are not written. Each rejection is recorded
      in data_quality_checks with the reason.
    * Idempotent: re-running does not duplicate rows.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import sqlite3
import sys

import psycopg
from psycopg.types.json import Jsonb

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIVE_DB = os.path.join(ROOT, "assets", "portfolio.db")
ARCHIVE_DB = os.path.join(ROOT, "_archived_data", "portfolio_root_2026-10-11.db")
FUND_GLOB = os.path.join(ROOT, "data", "fundamentals", "fundamentals_*.json")
CORE15_EFFECTIVE = dt.date(2026, 10, 11)   # date the Core 15 was verified (per backend comment)
UNKNOWN = {0, 0.0, None}                  # sentinel values the legacy pipeline wrote for "no data"

stats = {}
INCLUDE_UNVERIFIED = False

# Sources excluded by default, with the reason recorded in data_quality_checks
EXCLUDED = {
    "prices_daily": "archive price history not verified: RELIANCE closes ~9,000 vs live price 1,163",
    "analyst_ratings": "analyst ratings not verified: target and current prices inconsistent with live prices",
    "block_deals": "block deals not verified: RELIANCE deal prices ~2,800 vs live price 1,163",
    "ownership_snapshots": "insider holdings not verified: RELIANCE pledge 34% is implausible",
    "conviction_snapshots": "legacy conviction not verified: scores depend on quality inputs that were empty",
    "earnings_events": "earnings data tagged 'mock' in live DB and round-number pattern in archive",
}


def unverified_rows(db, sql, params=()):
    """Rows from an unverified source. Empty unless --include-unverified is set."""
    return sqlite_rows(db, sql, params) if INCLUDE_UNVERIFIED else []


def note_exclusions(cur):
    for table, reason in EXCLUDED.items():
        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
               VALUES (%s, %s, 'warn', %s)""",
            (f"excluded:{table}", table, Jsonb({"reason": reason, "included": INCLUDE_UNVERIFIED})),
        )


def cross_check(cur, sec_id, sym, live_row, wrange_row, fund_row):
    """Compare the sheet price and 52-week range with yfinance. Record pass or fail."""
    if not fund_row:
        return
    sheet_price = live_row.get("current_price") if live_row else None
    yf_price = fund_row.get("regularMarketPrice") or fund_row.get("currentPrice")
    if sheet_price and yf_price:
        dev = abs(sheet_price - yf_price) / yf_price * 100
        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
               VALUES ('price_vs_yfinance', 'price_quotes', %s, %s, %s)""",
            (sec_id, "pass" if dev <= 5 else "fail", Jsonb({"sheet": sheet_price, "yfinance": yf_price,
                                                           "deviation_pct": round(dev, 2)})),
        )
    if wrange_row and fund_row.get("fiftyTwoWeekHigh") and wrange_row.get("high_52w"):
        dev_hi = abs(wrange_row["high_52w"] - fund_row["fiftyTwoWeekHigh"]) / fund_row["fiftyTwoWeekHigh"] * 100
        dev_lo = abs(wrange_row["low_52w"] - fund_row["fiftyTwoWeekLow"]) / fund_row["fiftyTwoWeekLow"] * 100
        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
               VALUES ('range_52w_vs_yfinance', 'price_ranges_52w', %s, %s, %s)""",
            (sec_id, "pass" if max(dev_hi, dev_lo) <= 2 else "fail",
             Jsonb({"sheet_high": wrange_row["high_52w"], "sheet_low": wrange_row["low_52w"],
                    "yf_high": fund_row["fiftyTwoWeekHigh"], "yf_low": fund_row["fiftyTwoWeekLow"]})),
        )


def count(table, key):
    stats.setdefault(table, {"loaded": 0, "skipped": 0, "rejected": 0})[key] += 1


def sqlite_rows(db, sql, params=()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def parse_ts(value):
    if value is None or value == "":
        return None
    try:
        return dt.datetime.fromisoformat(str(value))
    except ValueError:
        return None


def parse_date(value):
    ts = parse_ts(value)
    if ts:
        return ts.date()
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def known(value):
    return None if value in UNKNOWN else value


def reject(cur, table, security_id, reason, detail):
    count(table, "rejected")
    cur.execute(
        """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
           VALUES (%s, %s, %s, 'fail', %s)""",
        (f"load:{table}", table, security_id, Jsonb({"reason": reason, **detail})),
    )


def write(conn, cur, table, sql, params, security_id):
    """Write one row inside a savepoint. A constraint violation rejects only that row."""
    try:
        with conn.transaction():
            cur.execute(sql, params)
            if cur.rowcount == 0:
                count(table, "skipped")
            else:
                count(table, "loaded")
    except psycopg.errors.CheckViolation as e:
        reject(cur, table, security_id, "check_violation", {"error": str(e).splitlines()[0][:200]})
    except psycopg.errors.UniqueViolation:
        count(table, "skipped")
    except psycopg.errors.ForeignKeyViolation as e:
        reject(cur, table, security_id, "foreign_key", {"error": str(e).splitlines()[0][:200]})


def latest_fundamentals_file():
    files = sorted(glob.glob(FUND_GLOB))
    if not files:
        raise SystemExit("no fundamentals file found in data/fundamentals/")
    return files[-1]


def load(conn, symbols):
    fund_path = latest_fundamentals_file()
    fund_raw = open(fund_path, "rb").read()
    fund = {s["symbol"]: s for s in json.loads(fund_raw)["stocks"]}
    fund_fetched = json.loads(fund_raw)["fetched_at"][:10]
    fund_date = dt.date.fromisoformat(fund_fetched)

    live = {r["symbol"]: r for r in sqlite_rows(
        LIVE_DB, f"SELECT * FROM stocks_master WHERE symbol IN ({','.join('?' * len(symbols))})", symbols)}
    wrange = {r["symbol"]: r for r in sqlite_rows(
        LIVE_DB, f"SELECT * FROM nse_52w_analysis WHERE symbol IN ({','.join('?' * len(symbols))})", symbols)}

    with conn.cursor() as cur:
        # --- ingest run and raw payloads (lineage) ------------------------------
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('yfinance_fundamentals', 'running') RETURNING id")
        run_fund = cur.fetchone()[0]
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('legacy_sqlite', 'running') RETURNING id")
        run_legacy = cur.fetchone()[0]

        # --- securities and universe ---------------------------------------------
        sec_id = {}
        for sym in symbols:
            f = fund.get(sym, {})
            s = live.get(sym, {})
            segment = "bank_nbfc" if f.get("sector") == "Financial Services" else "corporate"
            cur.execute(
                """INSERT INTO securities (symbol, yahoo_ticker, company_name, sector, industry, segment,
                                           validation_status, validated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (symbol) DO UPDATE SET
                       yahoo_ticker = EXCLUDED.yahoo_ticker,
                       company_name = COALESCE(EXCLUDED.company_name, securities.company_name),
                       sector = COALESCE(EXCLUDED.sector, securities.sector),
                       industry = COALESCE(EXCLUDED.industry, securities.industry),
                       segment = EXCLUDED.segment
                   RETURNING id""",
                (sym, f.get("yahoo_ticker"), f.get("longName"), f.get("sector"), f.get("industry"), segment,
                 s.get("validation_status"), parse_ts(s.get("validated_at") or s.get("updated_at"))),
            )
            sec_id[sym] = cur.fetchone()[0]
            count("securities", "loaded")

        for sym in symbols:
            cur.execute(
                """INSERT INTO universe_members (list_code, security_id, effective_from)
                   SELECT 'core15', %s, %s WHERE NOT EXISTS (
                       SELECT 1 FROM universe_members WHERE list_code='core15'
                       AND security_id=%s AND effective_to IS NULL)""",
                (sec_id[sym], CORE15_EFFECTIVE, sec_id[sym]),
            )

        note_exclusions(cur)

        # --- raw payload for the fundamentals JSON entry -------------------------
        raw_ids = {}
        for sym in symbols:
            if sym not in fund:
                continue
            payload = json.dumps(fund[sym], sort_keys=True, default=str)
            cur.execute(
                """INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                   VALUES (%s, %s, 'yfinance', %s, %s, %s) RETURNING id""",
                (run_fund, sec_id[sym], parse_ts(fund_fetched + "T00:00:00"), Jsonb(json.loads(payload)),
                 hashlib.sha256(payload.encode()).hexdigest()),
            )
            raw_ids[sym] = cur.fetchone()[0]

        # --- live quote from stocks_master (legacy) -----------------------------
        for sym in symbols:
            s = live.get(sym)
            if not s or s["current_price"] in UNKNOWN:
                continue
            write(conn, cur, "price_quotes",
                  """INSERT INTO price_quotes (security_id, quoted_at, price, day_change_pct, volume, source)
                     VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                  (sec_id[sym], parse_ts(s["updated_at"]), s["current_price"],
                   known(s["day_change"]), known(int(s["volume"])) if s["volume"] else None,
                   s.get("source") or "legacy_stocks_master"), sec_id[sym])

        for sym in symbols:
            cross_check(cur, sec_id[sym], sym, live.get(sym), wrange.get(sym), fund.get(sym))

        # --- 52-week range (Google Sheet, via nse_52w_analysis) ------------------
        for sym in symbols:
            w = wrange.get(sym)
            if not w or w["high_52w"] in UNKNOWN or w["low_52w"] in UNKNOWN:
                continue
            write(conn, cur, "price_ranges_52w",
                  """INSERT INTO price_ranges_52w (security_id, high_52w, low_52w, as_of, source)
                     VALUES (%s, %s, %s, %s, 'google_sheet') ON CONFLICT (security_id) DO UPDATE SET
                       high_52w=EXCLUDED.high_52w, low_52w=EXCLUDED.low_52w, as_of=EXCLUDED.as_of""",
                  (sec_id[sym], w["high_52w"], w["low_52w"], parse_date(w["loaded_at"])), sec_id[sym])

        # --- fundamentals: yfinance snapshot ------------------------------------
        for sym in symbols:
            f = fund.get(sym)
            if not f or sym not in raw_ids:
                continue
            cr = lambda v: None if v is None else v / 1e7   # INR to crore
            # Yahoo reports debt to equity as a percentage (46.3 = 0.463)
            de = None if f.get("debtToEquity") is None else f["debtToEquity"] / 100
            insider = None if f.get("heldPercentInsiders") is None else f["heldPercentInsiders"] * 100
            write(conn, cur, "fundamental_snapshots",
                  """INSERT INTO fundamental_snapshots (security_id, as_of_date, source, raw_payload_id,
                       market_cap_cr, pe_ratio, pb_ratio, eps_inr, revenue_cr, operating_cf_cr, fcf_cr,
                       total_debt_cr, total_cash_cr, roe, roa, operating_margin, profit_margin,
                       revenue_growth, earnings_growth, debt_to_equity, insider_holding_pct, avg_volume)
                     VALUES (%s,%s,'yfinance',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                     ON CONFLICT (security_id, as_of_date, source) DO NOTHING""",
                  (sec_id[sym], fund_date, raw_ids[sym],
                   cr(f.get("marketCap")), f.get("trailingPE"), f.get("priceToBook"), f.get("trailingEps"),
                   cr(f.get("totalRevenue")), cr(f.get("operatingCashflow")), cr(f.get("freeCashflow")),
                   cr(f.get("totalDebt")), cr(f.get("totalCash")),
                   f.get("returnOnEquity"), f.get("returnOnAssets"), f.get("operatingMargins"),
                   f.get("profitMargins"), f.get("revenueGrowth"), f.get("earningsGrowth"),
                   de, insider, None if f.get("averageVolume") is None else int(f["averageVolume"])),
                  sec_id[sym])

        # --- fundamentals: 52-week sheet (pe, market cap in rupees) -------------
        for sym in symbols:
            w = wrange.get(sym)
            if not w or (w["pe"] in UNKNOWN and w["market_cap"] in UNKNOWN):
                continue
            write(conn, cur, "fundamental_snapshots",
                  """INSERT INTO fundamental_snapshots (security_id, as_of_date, source, pe_ratio, market_cap_cr)
                     VALUES (%s, %s, 'google_sheet', %s, %s) ON CONFLICT DO NOTHING""",
                  (sec_id[sym], parse_date(w["loaded_at"]), known(w["pe"]),
                   None if known(w["market_cap"]) is None else w["market_cap"] / 1e7), sec_id[sym])

        # --- legacy conviction (stocks_master.confidence_score) -----------------
        # Stored as a legacy snapshot, not a conviction run: the writer and model are unknown.
        for sym in symbols:
            s = live.get(sym)
            if not s or s["confidence_score"] is None or not INCLUDE_UNVERIFIED:
                continue
            write(conn, cur, "conviction_snapshots",
                  """INSERT INTO conviction_snapshots (security_id, observed_at, conviction_score, source)
                     VALUES (%s, %s, %s, 'legacy_stocks_master')""",
                  (sec_id[sym], parse_ts(s["updated_at"]), s["confidence_score"]), sec_id[sym])

        # --- archived conviction history (component scores) ---------------------
        for r in unverified_rows(ARCHIVE_DB,
                             f"SELECT * FROM conviction_history WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            trend = r["trend"] if r["trend"] in ("uptrend", "downtrend", "sideways") else None
            write(conn, cur, "conviction_snapshots",
                  """INSERT INTO conviction_snapshots (security_id, observed_at, conviction_score, technical_score,
                       screening_score, dcf_score, quality_score, trend, source)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'legacy_archive')""",
                  (sec_id[sym], parse_ts(r["timestamp"]), r["conviction_score"], r["technical_score"],
                   r["screening_score"], r["dcf_score"], r["quality_score"], trend), sec_id[sym])

        # --- archived daily prices -------------------------------------------
        for r in unverified_rows(ARCHIVE_DB,
                             f"SELECT * FROM price_history WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "prices_daily",
                  """INSERT INTO prices_daily (security_id, trade_date, close_price, volume, source)
                     VALUES (%s, %s, %s, %s, 'legacy_archive') ON CONFLICT DO NOTHING""",
                  (sec_id[sym], parse_date(r["date"] or r["timestamp"]), r["close_price"],
                   known(r["volume"]) if r["volume"] else None), sec_id[sym])

        # --- ownership (promoter holding, pledge) -------------------------------
        for r in unverified_rows(ARCHIVE_DB,
                             f"SELECT * FROM nse_insider_trades WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "ownership_snapshots",
                  """INSERT INTO ownership_snapshots (security_id, observed_at, promoter_holding_pct,
                       pledge_pct, source) VALUES (%s, %s, %s, %s, 'nse_legacy') ON CONFLICT DO NOTHING""",
                  (sec_id[sym], parse_ts(r["timestamp"]), r["promoter_holding"], r.get("pledge_pct")), sec_id[sym])

        # --- earnings ----------------------------------------------------------
        for r in unverified_rows(LIVE_DB,
                             f"SELECT * FROM earnings_data WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "earnings_events",
                  """INSERT INTO earnings_events (security_id, earnings_date, eps_actual, eps_forecast,
                       revenue_growth_yoy, source) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                  (sec_id[sym], parse_date(r["earnings_date"]), r["eps_current"], r["eps_forecast"],
                   r["revenue_growth_yoy"], r.get("data_source") or "legacy_live"), sec_id[sym])

        # --- analyst ratings and block deals (archive) -------------------------
        for r in unverified_rows(ARCHIVE_DB,
                             f"SELECT * FROM analyst_ratings WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "analyst_ratings",
                  """INSERT INTO analyst_ratings (security_id, analyst_firm, rating, target_price, current_price,
                       upside_pct, rated_on, recorded_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                  (sec_id[sym], r["analyst_firm"] or "unknown", r["rating"] or "unknown",
                   known(r["target_price"]), known(r["current_price"]), r["upside_downside"],
                   parse_date(r["date"] or r["timestamp"]), parse_ts(r["timestamp"])), sec_id[sym])

        for r in unverified_rows(ARCHIVE_DB,
                             f"SELECT * FROM block_deals WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "block_deals",
                  """INSERT INTO block_deals (security_id, deal_date, deal_type, quantity, price, buyer_seller, source)
                     VALUES (%s,%s,%s,%s,%s,%s,'nse_legacy')""",
                  (sec_id[sym], parse_date(r["date"] or r["timestamp"]), r["deal_type"] or "unknown",
                   known(r["quantity"]), known(r["price"]), r["buyer_seller"]), sec_id[sym])

        # --- operations: workflow health, quarantine ---------------------------
        for r in sqlite_rows(LIVE_DB,
                             f"SELECT * FROM workflow_health WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            write(conn, cur, "workflow_runs",
                  """INSERT INTO workflow_runs (cycle_id, security_id, status, error, consecutive_failures, observed_at)
                     VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (cycle_id, security_id) DO NOTHING""",
                  (r["cycle_id"], sec_id[sym], r["status"] or "unknown", r["error"],
                   r["consecutive_failures"] or 0, parse_ts(r["timestamp"]) or dt.datetime.now()), sec_id[sym])

        for r in sqlite_rows(LIVE_DB,
                             f"SELECT * FROM data_quarantine WHERE symbol IN ({','.join('?' * len(symbols))})",
                             symbols):
            sym = r["symbol"]
            try:
                payload = Jsonb(json.loads(r["payload"]))
            except (TypeError, ValueError):
                payload = Jsonb({"raw_text": r["payload"]})   # keep the text, do not drop it
            write(conn, cur, "data_quarantine",
                  """INSERT INTO data_quarantine (symbol, security_id, source, reason, payload, fetched_at, quarantined_at)
                     VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                  (sym, sec_id[sym], r["source"] or "unknown", r["reason"] or "unknown", payload,
                   parse_ts(r["fetched_at"]), parse_ts(r["created_at"]) or dt.datetime.now()), sec_id[sym])

        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                    (len(fund), len(fund), run_fund))
        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now() WHERE id=%s", (run_legacy,))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--symbols", required=True)
    ap.add_argument("--dry-run", action="store_true", help="roll back at the end")
    ap.add_argument("--include-unverified", action="store_true",
                    help="also load archive and legacy sources that failed verification")
    args = ap.parse_args()
    global INCLUDE_UNVERIFIED
    INCLUDE_UNVERIFIED = args.include_unverified
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]

    with psycopg.connect(args.target) as conn:
        load(conn, symbols)
        if args.dry_run:
            conn.rollback()
            print("dry run: rolled back")
        else:
            conn.commit()
    for table in sorted(stats):
        s = stats[table]
        print(f"{table:24} loaded={s['loaded']:4} skipped={s['skipped']:4} rejected={s['rejected']:4}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
