"""Rule-based quality and value score v2 (non-financial stocks). Writes quality_scores with every factor kept in components.
v2 changes (from the backtest, see data/backtest): price to book cheapness is the main factor; debt to equity
and P/E versus industry are removed (debt to equity pointed the wrong way in the backtest; the P/E factor
duplicated the valuation signal). v1 rows remain in quality_scores under quality_rules_v1 for comparison.

Factors (weight, max 100 in total)
    pb_cheap           45   price to book (Screener headline, latest). 1 at <=1.0x, 0 at >=5.0x
    roe_current        10   ROE, latest year (final table, from Screener). 0 at <=5%, 1 at >=25%
    roe_3y              5   ROE, 3-year average (screener). 0 at <=5%, 1 at >=25%
    roce                5   ROCE, latest (final table, from Screener). 0 at <=5%, 1 at >=25%
    profit_cagr_3y      5   3-year profit CAGR (screener). 0 at <=0%, 1 at >=25%
    sales_cagr_3y       5   3-year sales CAGR (screener). 0 at <=0%, 1 at >=20%
    fcf_years           5   share of last 3 years with free cash flow above 1 Cr (company statements: OCF minus capex)
    fcf_yield           5   latest free cash flow / market cap, against the G-sec rate. 0 at <=G-sec, 1 at >=G-sec+3pts
    pledge              5   promoter pledge. 1 at 0%, 0 at >=20%
    momentum_1y        10   1-year price return (prices_daily). 0 at <=-30%, 1 at >=+30%

Rules
    * a missing factor is left out and the other weights are rescaled. Nothing is filled with a default.
    * a stock is scored only if at least 70% of the total weight is available; otherwise status insufficient_data.
    * financial companies (segment bank_nbfc) are not scored in v1: status not_applicable.
Usage: python db/score_conviction.py
"""
import sys
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET
MODEL = "quality_rules_v2"
# 10-year G-sec yield: latest value in gsec_yields (read at run time, see main)
MIN_COVERAGE = 0.70
WEIGHTS = {"pb_cheap": 45, "roe_current": 10, "roe_3y": 5, "roce": 5, "profit_cagr_3y": 5,
           "sales_cagr_3y": 5, "fcf_years": 5, "fcf_yield": 5, "pledge": 5, "momentum_1y": 10}
assert sum(WEIGHTS.values()) == 100


def lin(x, lo, hi):
    """Map x linearly from [lo, hi] onto [0, 1], clamped. hi may be below lo (lower is better)."""
    if x is None:
        return None
    t = (x - lo) / (hi - lo)
    return max(0.0, min(1.0, t))


def main():
    stats = {"scored": 0, "insufficient_data": 0, "not_applicable": 0}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT yield_date, yield_pct, source FROM gsec_yields WHERE tenor_years = 10
                       ORDER BY yield_date DESC LIMIT 1""")
        gsec_date, GSEC_10Y_PCT, gsec_source = cur.fetchone()
        GSEC_10Y_PCT = float(GSEC_10Y_PCT)
        cur.execute("""
            SELECT s.id, s.symbol, s.segment, f.market_cap_cr, f.roe, f.roce, f.debt_to_equity, f.pe_ratio,
                   sc.roe_3y_pct, sc.profit_cagr_3y_pct, sc.sales_cagr_3y_pct,
                   pl.pledged_pct, tab.industry_pe, tab.profit_var_3y_pct, tab.roe_3y_pct, ptb.price_to_book
            FROM securities s
            LEFT JOIN stock_final f ON f.security_id = s.id
            LEFT JOIN LATERAL (SELECT roe_3y_pct, profit_cagr_3y_pct, sales_cagr_3y_pct FROM screener_company_summary c
                               WHERE c.security_id = s.id ORDER BY as_of_date DESC LIMIT 1) sc ON true
            LEFT JOIN LATERAL (SELECT pledged_pct FROM pledge_disclosures p WHERE p.security_id = s.id
                               ORDER BY as_of_date DESC LIMIT 1) pl ON true
            LEFT JOIN LATERAL (SELECT industry_pe, profit_var_3y_pct, roe_3y_pct FROM screener_metrics m
                               WHERE m.security_id = s.id ORDER BY CASE source_tab WHEN 'tab130' THEN 0 ELSE 1 END
                               LIMIT 1) tab ON true
            LEFT JOIN LATERAL (SELECT price_to_book FROM screener_top_ratios t WHERE t.security_id = s.id
                               ORDER BY as_of_date DESC LIMIT 1) ptb ON true
        """)
        rows = cur.fetchall()
        # replace this model's previous scores, so each stock has one current score per run
        cur.execute("DELETE FROM quality_scores WHERE model_version = %s", (MODEL,))
        for (sid, sym, segment, mcap, roe, roce, de, pe, roe3, pcagr, scagr, pledge, ind_pe, pcagr_tab, roe3_tab, pb) in rows:
            if segment == "bank_nbfc":
                cur.execute("""INSERT INTO quality_scores (security_id, model_version, status, score, components, missing_inputs)
                               VALUES (%s, %s, 'not_applicable', NULL, %s, '{}')""",
                            (sid, MODEL, Jsonb({"reason": "financial company: v1 does not score banks, NBFCs or insurers"})))
                stats["not_applicable"] += 1
                continue

            # annual statements: free cash flow over the last 3 years, and latest year for yield
            cur.execute("""SELECT fiscal_year_end, fcf_cr FROM annual_financials WHERE security_id = %s
                           ORDER BY fiscal_year_end DESC LIMIT 3""", (sid,))
            fcf_rows = cur.fetchall()
            fcf_latest = fcf_rows[0][1] if fcf_rows else None
            fcf_years = None
            if len(fcf_rows) == 3 and all(v is not None for _, v in fcf_rows):
                fcf_years = sum(1 for _, v in fcf_rows if float(v) > 1) / 3

            cur.execute("""SELECT close_price FROM prices_daily WHERE security_id = %s ORDER BY trade_date DESC LIMIT 1""", (sid,))
            last = cur.fetchone()
            cur.execute("""SELECT close_price FROM prices_daily WHERE security_id = %s
                           AND trade_date <= (SELECT MAX(trade_date) FROM prices_daily WHERE security_id = %s) - 365
                           ORDER BY trade_date DESC LIMIT 1""", (sid, sid))
            year_ago = cur.fetchone()
            mom = None
            if last and year_ago and float(year_ago[0]) > 0:
                mom = (float(last[0]) / float(year_ago[0]) - 1) * 100

            roe_now = None if roe is None else float(roe) * 100
            roce_now = None if roce is None else float(roce) * 100
            fcf_yield = None
            if fcf_latest is not None and mcap and float(mcap) > 0:
                fcf_yield = float(fcf_latest) / float(mcap) * 100
            pb_val = None if pb is None or float(pb) <= 0 else float(pb)

            raw = {
                "roe_current": roe_now,
                "roe_3y": roe3 if roe3 is not None else roe3_tab,
                "roce": roce_now,
                "profit_cagr_3y": pcagr if pcagr is not None else pcagr_tab,
                "sales_cagr_3y": scagr,
                "fcf_years": fcf_years,
                "fcf_yield": fcf_yield,
                "pledge": None if pledge is None else float(pledge),
                "pb_cheap": pb_val,
                "momentum_1y": mom,
            }
            scores = {
                "roe_current": lin(raw["roe_current"], 5, 25),
                "roe_3y": lin(None if raw["roe_3y"] is None else float(raw["roe_3y"]), 5, 25),
                "roce": lin(raw["roce"], 5, 25),
                "profit_cagr_3y": lin(None if raw["profit_cagr_3y"] is None else float(raw["profit_cagr_3y"]), 0, 25),
                "sales_cagr_3y": lin(None if raw["sales_cagr_3y"] is None else float(raw["sales_cagr_3y"]), 0, 20),
                "fcf_years": raw["fcf_years"],
                "fcf_yield": None if fcf_yield is None else lin(fcf_yield, GSEC_10Y_PCT, GSEC_10Y_PCT + 3),
                "pledge": None if raw["pledge"] is None else lin(raw["pledge"], 20, 0),
                "pb_cheap": lin(raw["pb_cheap"], 5.0, 1.0),
                "momentum_1y": lin(mom, -30, 30),
            }
            available = [k for k, v in scores.items() if v is not None]
            coverage = sum(WEIGHTS[k] for k in available) / 100
            missing = [k for k in WEIGHTS if k not in available]
            components = {k: {"value": None if raw[k] is None else round(float(raw[k]), 4),
                              "score": None if scores[k] is None else round(scores[k], 4),
                              "weight": WEIGHTS[k]} for k in WEIGHTS}
            components["gsec_10y_pct"] = {"value": GSEC_10Y_PCT, "as_of": gsec_date.isoformat(), "source": gsec_source}
            components["coverage"] = round(coverage, 2)
            if coverage < MIN_COVERAGE:
                status, score = "insufficient_data", None
                stats["insufficient_data"] += 1
            else:
                total_w = sum(WEIGHTS[k] for k in available)
                score = round(sum(WEIGHTS[k] * scores[k] for k in available) / total_w * 100, 2)
                status = "scored"
                stats["scored"] += 1
            cur.execute("""INSERT INTO quality_scores (security_id, model_version, status, score, components, missing_inputs)
                           VALUES (%s, %s, %s, %s, %s, %s)""",
                        (sid, MODEL, status, score, Jsonb(components), missing))
        conn.commit()
    print(f"G-sec 10y {GSEC_10Y_PCT}% as of {gsec_date}")
    print(f"model {MODEL}: scored {stats['scored']}, insufficient data {stats['insufficient_data']}, "
          f"not applicable {stats['not_applicable']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
