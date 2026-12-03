"""Set screener_metrics.strict_rule_followed for every tab 500 stock.

Criteria (all must pass):
    profit growth, 3-year CAGR           > 15%     (sheet 'Profit Var 3Yrs %')
    ROE, current year                    > 15%     (sheet 'ROE %')
    ROE, 3-year average                  > 15%     (sheet 'ROE 3Yr %')
    free cash flow, each of last 3 yrs   > 1 Cr    (annual_financials)
    debt to equity                       < 1       (stock_final, from yfinance)
    pledged %                            < 20%     (sheet 'Pledged %')
    market cap                           > 500 Cr  (sheet 'Mar Cap Rs.Cr.')

Each criterion result is stored in strict_rule_detail with its value, so every flag can be traced.
Usage: python db/flag_strict_rule.py [--target ...]
"""
import sys
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET


def check(name, value, ok_fn):
    if value is None:
        return {"value": None, "result": "unknown"}
    return {"value": float(value), "result": "pass" if ok_fn(float(value)) else "fail"}


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT m.security_id, m.source_tab, m.profit_var_3y_pct, m.roe_pct, m.roe_3y_pct, m.pledged_pct,
                   m.market_cap_cr, f.debt_to_equity
            FROM screener_metrics m
            LEFT JOIN stock_final f ON f.security_id = m.security_id
        """)
        rows = cur.fetchall()
        counts = {"true": 0, "false": 0, "null": 0}
        per_tab = {}
        for sid, tab, profit3y, roe, roe3y, pledge, mcap, de in rows:
            cur.execute("""SELECT fiscal_year_end, fcf_cr FROM annual_financials
                           WHERE security_id = %s ORDER BY fiscal_year_end DESC LIMIT 3""", (sid,))
            fcf_years = cur.fetchall()
            if len(fcf_years) < 3:
                fcf = {"value": None, "years_available": len(fcf_years), "result": "unknown"}
            else:
                values = [v for _, v in fcf_years]
                if any(v is None for v in values):
                    fcf = {"values": None, "result": "unknown"}
                else:
                    fcf = {"values": [float(v) for v in values],
                           "result": "pass" if all(float(v) > 1 for v in values) else "fail"}

            detail = {
                "profit_growth_3y_cagr": check("profit", profit3y, lambda x: x > 15),
                "roe": check("roe", roe, lambda x: x > 15),
                "roe_3y_avg": check("roe3y", roe3y, lambda x: x > 15),
                "fcf_each_year_gt_1cr": fcf,
                "debt_to_equity": check("de", de, lambda x: x < 1),
                "pledged_pct": check("pledge", pledge, lambda x: x < 20),
                "market_cap_gt_500cr": check("mcap", mcap, lambda x: x > 500),
            }
            results = [v["result"] for v in detail.values()]
            if "fail" in results:
                flag = False
            elif "unknown" in results:
                flag = None
            else:
                flag = True
            counts["true" if flag is True else "false" if flag is False else "null"] += 1
            per_tab.setdefault(tab, {"true": 0, "false": 0, "null": 0})
            per_tab[tab][("true" if flag is True else "false" if flag is False else "null")] += 1
            cur.execute("""UPDATE screener_metrics SET strict_rule_followed = %s,
                               strict_rule_checked_at = now(), strict_rule_detail = %s
                           WHERE security_id = %s AND source_tab = %s""", (flag, Jsonb(detail), sid, tab))
        conn.commit()
    for tab, c in sorted(per_tab.items()):
        print(f"{tab}: TRUE {c['true']}, FALSE {c['false']}, NULL {c['null']}")
    print(f"TRUE (rule followed): {counts['true']}")
    print(f"FALSE (rule failed):  {counts['false']}")
    print(f"NULL (data missing):  {counts['null']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
