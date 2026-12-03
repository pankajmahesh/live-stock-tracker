"""Build stock_final: one value per field per stock, chosen by the rules below.

Rules
    price, 52-week range, volume       Google Sheet (latest quote and range)
    price                              Google Sheet latest quote (yfinance quote if the sheet has none)
    market cap, P/E                    Screener.in headline (screener_top_ratios) wherever it has a value
    EPS                                Screener.in headline (screener_top_ratios) wherever it has a value when the
                                       yfinance check on that field failed and yfinance has a value
    company, sector, industry, segment securities table (from yfinance file)
    ROE, ROCE, debt to equity          Screener.in headline ratios only (screener_top_ratios, latest row)
    free cash flow                     company statements only (annual_financials.fcf_cr, latest year)
    other fundamentals (debt, PB...)   yfinance snapshot only
    day change                         none yet (NULL)

    A field with no validation result yet is marked 'unvalidated' in field_sources.
    A value is never filled with 0. Missing means NULL.

Usage:
    python db/build_final.py [--target ...]
"""
import argparse
import sys

import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET as DEFAULT_TARGET
TOLERANCE_PCT = {"market_cap_cr": 5.0, "pe": 10.0, "eps": 10.0}

FUND_COLS = ["pb_ratio", "revenue_cr", "operating_cf_cr", "fcf_cr", "total_debt_cr", "total_cash_cr",
             "roe", "roce", "roa", "operating_margin", "profit_margin", "revenue_growth", "earnings_growth",
             "debt_to_equity", "insider_holding_pct", "avg_volume"]
FUND_MAP = {"pb_ratio": "pb_ratio", "revenue_cr": "revenue_cr", "operating_cf_cr": "operating_cf_cr",
            "fcf_cr": "fcf_cr", "total_debt_cr": "total_debt_cr", "total_cash_cr": "total_cash_cr",
            "roe": "roe", "roce": "roce", "roa": "roa", "operating_margin": "operating_margin",
            "profit_margin": "profit_margin", "revenue_growth": "revenue_growth",
            "earnings_growth": "earnings_growth", "debt_to_equity": "debt_to_equity",
            "insider_holding_pct": "insider_holding_pct", "avg_volume": "avg_volume"}


def latest_validation(cur):
    """Latest yf_validate result per (security, field). 'warn' means unavailable."""
    cur.execute("""SELECT DISTINCT ON (security_id, check_name) security_id, check_name, status
                   FROM data_quality_checks WHERE check_name LIKE 'yf_validate:%' AND security_id IS NOT NULL
                   ORDER BY security_id, check_name, checked_at DESC""")
    return {(sid, name.split(":", 1)[1]): status for sid, name, status in cur.fetchall()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=DEFAULT_TARGET)
    args = ap.parse_args()

    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, symbol, company_name, sector, industry, segment, yahoo_ticker FROM securities""")
        sec = {r[0]: dict(zip(["id", "symbol", "company_name", "sector", "industry", "segment", "yahoo_ticker"], r))
               for r in cur.fetchall()}

        # Latest sheet quote is the price of record (yfinance quotes are newer but are validation data)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, price, volume
                       FROM price_quotes WHERE source = 'google_sheet'
                       ORDER BY security_id, quoted_at DESC""")
        quote = {r[0]: {"price": r[1], "volume": r[2]} for r in cur.fetchall()}

        # Day change comes from the latest yfinance quote (the sheet has no day change)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, day_change_pct
                       FROM price_quotes WHERE source = 'yfinance' AND day_change_pct IS NOT NULL
                       ORDER BY security_id, quoted_at DESC""")
        dchg = {r[0]: r[1] for r in cur.fetchall()}

        cur.execute("SELECT security_id, high_52w, low_52w FROM price_ranges_52w WHERE source = 'google_sheet'")
        rng = {r[0]: {"high_52w": r[1], "low_52w": r[2]} for r in cur.fetchall()}

        cur.execute("""SELECT DISTINCT ON (security_id) security_id, market_cap_cr, pe_ratio, eps_inr
                       FROM fundamental_source_snapshots WHERE source = 'google_sheet'
                       ORDER BY security_id, as_of_date DESC""")
        sheet_f = {r[0]: {"market_cap_cr": r[1], "pe_ratio": r[2], "eps_inr": r[3]} for r in cur.fetchall()}

        cur.execute(f"""SELECT DISTINCT ON (security_id) security_id, market_cap_cr, pe_ratio, eps_inr,
                               {", ".join(FUND_COLS)}
                        FROM fundamental_source_snapshots WHERE source = 'yfinance'
                        ORDER BY security_id, as_of_date DESC""")
        yf_cols = ["security_id", "market_cap_cr", "pe_ratio", "eps_inr"] + FUND_COLS
        yf_f = {r[0]: dict(zip(yf_cols, r)) for r in cur.fetchall()}

        val = latest_validation(cur)

        # ROE and ROCE: Screener.in headline ratios, the single source (percent in the table, stored as a ratio)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, roe_pct, roce_pct, debt_to_equity,
                              current_price, market_cap_cr, stock_pe, eps_inr, as_of_date
                       FROM screener_top_ratios ORDER BY security_id, as_of_date DESC""")
        scr = {r[0]: {"roe": r[1], "roce": r[2], "de": r[3], "price": r[4], "mcap": r[5], "pe": r[6],
                      "eps": r[7], "as_of": r[8]} for r in cur.fetchall()}

        # FCF: company statements, the single source (operating cash flow minus capex, latest year with a value)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, fcf_cr, fiscal_year_end
                       FROM annual_financials WHERE fcf_cr IS NOT NULL
                       ORDER BY security_id, fiscal_year_end DESC""")
        stmt_fcf = {r[0]: {"fcf_cr": r[1], "fiscal_year_end": r[2]} for r in cur.fetchall()}

        # yfinance values saved by the validator (covers every stock it has reached, not only the 45)
        cur.execute("""SELECT DISTINCT ON (security_id, check_name) security_id, check_name, detail->>'yfinance'
                       FROM data_quality_checks
                       WHERE check_name IN ('yf_validate:market_cap_cr', 'yf_validate:pe', 'yf_validate:eps')
                         AND security_id IS NOT NULL
                       ORDER BY security_id, check_name, checked_at DESC""")
        yfv = {}
        for sid, name, raw in cur.fetchall():
            if raw not in (None, "None", ""):
                yfv[(sid, name.split(":", 1)[1])] = float(raw)

        # yfinance latest quote, used when the stock has no sheet quote (price, volume, day change)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, price, volume
                       FROM price_quotes WHERE source = 'yfinance' ORDER BY security_id, quoted_at DESC""")
        yq = {r[0]: {"price": r[1], "volume": r[2]} for r in cur.fetchall()}

        # screen tab CMP, last-resort price (tab 130 preferred, then tab 500)
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, cmp_inr
                       FROM screener_metrics WHERE cmp_inr IS NOT NULL
                       ORDER BY security_id, CASE source_tab WHEN 'tab130' THEN 0 ELSE 1 END""")
        tabcmp = {r[0]: r[1] for r in cur.fetchall()}

        rows = []
        for sid, s in sec.items():
            if sid not in quote and sid not in yq:
                continue   # price only from Google Sheet or Yahoo Finance; no price, no final row
            price_from_sheet = sid in quote
            if price_from_sheet:
                q = quote[sid]
            elif sid in yq:
                q = yq[sid]
            else:
                continue
            r = rng.get(sid, {})
            sh = sheet_f.get(sid, {})
            yf = yf_f.get(sid, {})
            sources = {}

            def pick(field, sheet_value, yf_key, prefer_yf=False):
                """Sheet value, unless its validation failed and yfinance has a value.
                prefer_yf: use yfinance whenever it has a value (the sheet rounds P/E and EPS to whole numbers)."""
                v_status = val.get((sid, field))
                yv = yf.get(yf_key) if yf_key else None
                if yv is None and yf_key:
                    yv = yfv.get((sid, field))
                if prefer_yf and yv is not None:
                    sources[field] = {"source": "yfinance", "reason": "full precision (sheet rounds to whole numbers)"}
                    return yv
                if v_status is None and sheet_value is not None and yv is not None:
                    # No validator result yet: compare directly with the same tolerance
                    tol = TOLERANCE_PCT.get(field)
                    if tol is not None and abs(float(sheet_value) - float(yv)) / abs(float(yv)) * 100 > tol:
                        v_status = "fail"
                status = v_status or "unvalidated"
                if status == "warn":
                    status = "unavailable"
                if sheet_value is not None and v_status == "fail" and yv is not None:
                    sources[field] = {"source": "yfinance", "reason": "sheet failed validation", "validation": v_status}
                    return yv
                if sheet_value is not None:
                    sources[field] = {"source": "google_sheet", "validation": status}
                    return sheet_value
                if yv is not None:
                    sources[field] = {"source": "yfinance", "reason": "no sheet value", "validation": status}
                    return yv
                return None

            price = q["price"]
            if price_from_sheet:
                sources["price"] = {"source": "google_sheet", "validation": val.get((sid, "price"), "unvalidated")}
            else:
                sources["price"] = {"source": "yfinance", "reason": "no sheet quote"}
            if sid in dchg:
                sources["day_change_pct"] = {"source": "yfinance"}
            row = {
                "security_id": sid, "symbol": s["symbol"], "company_name": s["company_name"],
                "sector": s["sector"], "industry": s["industry"], "segment": s["segment"],
                "yahoo_ticker": s["yahoo_ticker"], "price": price, "day_change_pct": dchg.get(sid),
                "volume": q["volume"],
                "high_52w": r.get("high_52w"), "low_52w": r.get("low_52w"),
                "market_cap_cr": pick("market_cap_cr", sh.get("market_cap_cr"), "market_cap_cr"),
                "pe_ratio": pick("pe", sh.get("pe_ratio"), "pe_ratio", prefer_yf=True),
                "eps_inr": pick("eps", sh.get("eps_inr"), "eps_inr", prefer_yf=True),
            }
            if sid in scr:
                for field, pct in (("roe", scr[sid]["roe"]), ("roce", scr[sid]["roce"])):
                    row[field] = None if pct is None else float(pct) / 100
                    if pct is not None:
                        sources[field] = {"source": "screener_top", "as_of": str(scr[sid]["as_of"])}
                row["debt_to_equity"] = None if scr[sid]["de"] is None else float(scr[sid]["de"])
                if scr[sid]["de"] is not None:
                    sources["debt_to_equity"] = {"source": "screener_top", "as_of": str(scr[sid]["as_of"])}
            else:
                row["roe"] = row["roce"] = row["debt_to_equity"] = None
            if sid in stmt_fcf:
                row["fcf_cr"] = stmt_fcf[sid]["fcf_cr"]
                sources["fcf_cr"] = {"source": "annual_statements",
                                     "fiscal_year_end": str(stmt_fcf[sid]["fiscal_year_end"])}
            else:
                row["fcf_cr"] = None
            for col in FUND_COLS:
                if col in ("roe", "roce", "fcf_cr", "debt_to_equity"):
                    continue
                if yf.get(col) is not None:
                    row[FUND_MAP[col]] = yf[col]
                    sources[col] = {"source": "yfinance"}
                else:
                    row[FUND_MAP[col]] = None
            if r:
                sources["high_52w"] = sources["low_52w"] = {
                    "source": "google_sheet",
                    "validation": val.get((sid, "range_52w_high"), "unvalidated")}
            # price, market cap and P/E: Screener.in is the source wherever Screener has a value
            if sid in scr:
                if scr[sid]["mcap"] is not None:
                    row["market_cap_cr"] = float(scr[sid]["mcap"])
                    sources["market_cap_cr"] = {"source": "screener_top", "as_of": str(scr[sid]["as_of"])}
                if scr[sid]["pe"] is not None:
                    row["pe_ratio"] = float(scr[sid]["pe"])
                    sources["pe"] = {"source": "screener_top", "as_of": str(scr[sid]["as_of"])}
                if scr[sid]["eps"] is not None:
                    row["eps_inr"] = float(scr[sid]["eps"])
                    sources["eps"] = {"source": "screener_top", "as_of": str(scr[sid]["as_of"])}
            row["field_sources"] = sources
            rows.append(row)

        # fundamental_snapshots: one final row per stock, same values as stock_final
        fund_cols = ["market_cap_cr", "pe_ratio", "eps_inr"] + FUND_COLS
        for row in rows:
            fund_row = {c: row.get(c) for c in fund_cols}
            cur.execute(
                f"""INSERT INTO fundamental_snapshots (security_id, as_of_date, {", ".join(fund_cols)})
                    VALUES (%s, CURRENT_DATE, {", ".join(["%s"] * len(fund_cols))})
                    ON CONFLICT (security_id) DO UPDATE SET as_of_date = EXCLUDED.as_of_date,
                        {", ".join(f"{c} = EXCLUDED.{c}" for c in fund_cols)}, built_at = now()""",
                [row["security_id"]] + [fund_row[c] for c in fund_cols])

        cur.execute("DELETE FROM stock_final")
        cols = [c for c in rows[0].keys() if c != "field_sources"] + ["field_sources"]
        sql = (f"INSERT INTO stock_final ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})")
        for row in rows:
            params = [Jsonb(row[c]) if c == "field_sources" else row[c] for c in cols]
            cur.execute(sql, params)
        conn.commit()

    print(f"stock_final rows: {len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
