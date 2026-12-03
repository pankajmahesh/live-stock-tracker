"""Daily ratings and business tests for the rated stocks (rule ids rating_v1 and business_v1).

rating_v1: A (score 70 and above), B (60 to 70), C (50 to 60), D (40 to 50), E (below 40), from quality_rules_v2.
business_v1: three data tests from stored annual financials (growth, margins, cash and debt). Test 4 is stored as NULL.
Financial companies (no quality score) are not rated here.
"""
import datetime as dt
from collections import defaultdict

import psycopg

from dbconfig import TARGET


def band(x: float) -> str:
    if x >= 70: return "A"
    if x >= 60: return "B"
    if x >= 50: return "C"
    if x >= 40: return "D"
    return "E"


def main() -> None:
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.id, s.symbol, q.score, q.status FROM securities s
                       LEFT JOIN LATERAL (SELECT score, status FROM quality_scores x WHERE x.security_id = s.id
                                          AND x.model_version = 'quality_rules_v2' ORDER BY computed_at DESC LIMIT 1) q ON true
                       WHERE COALESCE(s.is_active, true)""")
        stocks = cur.fetchall()
        cur.execute("DELETE FROM stock_ratings WHERE as_of_date = %s AND rule_id = 'rating_v1'", (today,))
        rated = unrated = 0
        for sid, sym, score, status in stocks:
            if status == "scored" and score is not None:
                cur.execute("INSERT INTO stock_ratings (security_id, as_of_date, quality_score, rating, rule_id) VALUES (%s, %s, %s, %s, 'rating_v1')",
                            (sid, today, score, band(float(score))))
                rated += 1
            else:
                cur.execute("INSERT INTO stock_ratings (security_id, as_of_date, quality_score, rating, rule_id, reason) VALUES (%s, %s, NULL, NULL, 'rating_v1', %s)",
                            (sid, today, status or "no score"))
                unrated += 1
        print(f"ratings: {rated} rated, {unrated} not rated", flush=True)

        cur.execute("""SELECT s.id, s.symbol, a.fiscal_year_end, a.sales_cr, a.net_profit_cr, a.opm_pct, a.borrowings_cr, a.cfo_cr,
                              a.reserves_cr, a.equity_capital_cr
                       FROM securities s JOIN annual_history_screener a ON a.security_id = s.id
                       WHERE COALESCE(s.is_active, true) AND s.id IN (SELECT security_id FROM stock_ratings WHERE rule_id = 'rating_v1' AND rating IS NOT NULL)
                       ORDER BY s.id, a.fiscal_year_end""")
        by = defaultdict(list)
        for r in cur.fetchall():
            by[(r[0], r[1])].append(r[2:])
        cur.execute("DELETE FROM business_tests WHERE as_of_date = %s AND rule_id = 'business_v1'", (today,))
        stored = 0
        for (sid, sym), hist in by.items():
            h = [x for x in hist if x[1] is not None and x[2] is not None]
            if len(h) < 4:
                cur.execute("INSERT INTO business_tests (security_id, as_of_date, years_of_history, rule_id) VALUES (%s, %s, %s, 'business_v1')", (sid, today, len(h)))
                stored += 1
                continue
            l4 = h[-4:]
            sales = [float(x[1]) for x in l4]
            prof = [float(x[2]) for x in l4]
            growth = all(sales[i] > sales[i - 1] for i in range(1, 4)) and all(prof[i] > prof[i - 1] for i in range(1, 4))
            opm = [float(x[3]) for x in l4 if x[3] is not None]
            margin = len(opm) == 4 and (max(opm) - min(opm)) <= 3 and opm[-1] >= opm[0] - 1
            last = h[-1]
            eq = float(last[6] or 0) + float(last[7] or 0)
            cash = last[5] is not None and float(last[5]) > 0
            debt = last[4] is not None and eq > 0 and float(last[4]) / eq <= 1.0
            cur.execute("""INSERT INTO business_tests (security_id, as_of_date, years_of_history, growth_3y, margins_steady, cash_and_debt_ok, pressure_temporary, rule_id)
                           VALUES (%s, %s, %s, %s, %s, %s, NULL, 'business_v1')""",
                        (sid, today, len(h), growth, margin, cash and debt))
            stored += 1
        print(f"business tests: {stored} stored", flush=True)
        conn.commit()


if __name__ == "__main__":
    main()
