"""Cross-source validation. Compares sources that report the same quantity and records the result.
Nothing in the data tables is changed. Each check writes one summary row to data_quality_checks.

Checks
    fcf_screener_vs_statements   screener FCF vs our annual statements, same fiscal year (5% or 1 Cr)
    roe3y_screener_vs_statements screener 3-year ROE vs average of our last 3 years (3 points)
    mcap_final_vs_screen_tab130  final market cap vs tab 130 market cap (5%)
    sanity                       impossible values (ROCE beyond +/-200%, insider holding, D/E)
"""
import sys
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        def record(name, total, passed, detail):
            status = "pass" if total and passed / total >= 0.9 else "warn"
            cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                           VALUES (%s, 'cross_source', %s, %s)""",
                        (name, status, Jsonb({"compared": total, "agree": passed, **detail})))
            print(f"{name:32} compared={total:5} agree={passed:5} ({status})")

        cur.execute("""SELECT COUNT(*), COUNT(*) FILTER (WHERE abs(s.free_cash_flow_cr - a.fcf_cr) <= greatest(1, 0.05*abs(a.fcf_cr)))
                       FROM screener_fundamentals_yearly s JOIN annual_financials a
                         ON a.security_id = s.security_id AND a.fiscal_year_end = s.fiscal_year_end
                       WHERE s.free_cash_flow_cr IS NOT NULL AND a.fcf_cr IS NOT NULL""")
        total, passed = cur.fetchone()
        record("fcf_screener_vs_statements", total, passed, {"note": "definitions differ; not overwritten"})

        cur.execute("""WITH c AS (SELECT security_id, AVG(roe)*100 AS roe3 FROM (
                         SELECT security_id, roe, ROW_NUMBER() OVER (PARTITION BY security_id ORDER BY fiscal_year_end DESC) rn
                         FROM annual_financials WHERE roe IS NOT NULL) x WHERE rn <= 3 GROUP BY 1)
                       SELECT COUNT(*), COUNT(*) FILTER (WHERE abs(s.roe_3y_pct - c.roe3) <= 3)
                       FROM screener_company_summary s JOIN c ON c.security_id = s.security_id""")
        total, passed = cur.fetchone()
        record("roe3y_screener_vs_statements", total, passed, {"tolerance_points": 3})

        cur.execute("""SELECT COUNT(*), COUNT(*) FILTER (WHERE abs(m.market_cap_cr - f.market_cap_cr)/f.market_cap_cr <= 0.05)
                       FROM screener_metrics m JOIN stock_final f ON f.security_id = m.security_id
                       WHERE m.source_tab = 'tab130' AND f.market_cap_cr > 0""")
        total, passed = cur.fetchone()
        record("mcap_final_vs_screen_tab130", total, passed, {"tolerance_pct": 5})

        cur.execute("""SELECT COUNT(*) FILTER (WHERE roce_pct > 200 OR roce_pct < -200),
                              (SELECT COUNT(*) FROM stock_final WHERE debt_to_equity > 10),
                              (SELECT COUNT(*) FROM fundamental_snapshots WHERE insider_holding_pct > 100)
                       FROM screener_fundamentals_yearly""")
        bad_roce, high_de, bad_ins = cur.fetchone()
        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('sanity', 'cross_source', %s, %s)""",
                    ("pass" if bad_roce + bad_ins == 0 else "warn",
                     Jsonb({"roce_beyond_200pct": bad_roce, "debt_to_equity_over_10": high_de,
                            "insider_over_100pct": bad_ins})))
        print(f"{'sanity':32} roce_beyond_200={bad_roce} de_over_10={high_de} insider_over_100={bad_ins}")
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
