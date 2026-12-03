"""Compute the strict rule for every security from stored data (writes strict_rule_all).

Criteria (all must pass)
    profit growth, 3-year CAGR   > 15%     screener_company_summary.profit_cagr_3y_pct (else screener tab 'Profit Var 3Yrs %')
    ROE, current year            > 15%     latest annual_financials.roe (else tab 'ROE %')
    ROE, 3-year average          > 15%     screener_company_summary.roe_3y_pct (else tab 'ROE 3Yr %')
    FCF, each of last 3 years    > 1 Cr    screener_fundamentals_yearly (else annual_financials)
    debt to equity               < 1       stock_final.debt_to_equity
    pledged %                    < 20%     NSE shareholding filing (pledge_disclosures), else screener tab 'Pledged %'
    market cap                   > 500 Cr  stock_final.market_cap_cr
A missing criterion is unknown, never a pass. Unknown alone gives NULL.
Usage: python db/flag_all_securities.py
"""
import sys
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET


def judge(value, ok):
    if value is None:
        return "unknown"
    return "pass" if ok(float(value)) else "fail"


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT s.id, s.symbol,
                   sc.profit_cagr_3y_pct, sc.roe_3y_pct,
                   st.roe, st.debt_to_equity, st.market_cap_cr,
                   tab.profit_var_3y_pct, tab.roe_pct, tab.roe_3y_pct, COALESCE(nse.pledged_pct, tab.pledged_pct)
            FROM securities s
            LEFT JOIN LATERAL (SELECT profit_cagr_3y_pct, roe_3y_pct FROM screener_company_summary c
                               WHERE c.security_id = s.id ORDER BY as_of_date DESC LIMIT 1) sc ON true
            LEFT JOIN stock_final st ON st.security_id = s.id
            LEFT JOIN LATERAL (SELECT pledged_pct FROM pledge_disclosures pd WHERE pd.security_id = s.id
                               ORDER BY as_of_date DESC LIMIT 1) nse ON true
            LEFT JOIN LATERAL (SELECT profit_var_3y_pct, roe_pct, roe_3y_pct, pledged_pct FROM screener_metrics m
                               WHERE m.security_id = s.id ORDER BY CASE source_tab WHEN 'tab130' THEN 0 ELSE 1 END
                               LIMIT 1) tab ON true
        """)
        rows = cur.fetchall()
        counts = {"true": 0, "false": 0, "null": 0}
        for (sid, sym, cagr_s, roe3_s, roe_fin, de, mcap, cagr_t, roe_t, roe3_t, pledge) in rows:
            cur.execute("""SELECT fiscal_year_end, fcf_cr FROM annual_financials
                           WHERE security_id = %s AND fcf_cr IS NOT NULL ORDER BY fiscal_year_end DESC LIMIT 3""", (sid,))
            fcf = cur.fetchall()
            cur.execute("""SELECT roe FROM annual_financials WHERE security_id = %s AND roe IS NOT NULL
                           ORDER BY fiscal_year_end DESC LIMIT 1""", (sid,))
            roe_annual = cur.fetchone()
            roe_now = (float(roe_annual[0]) * 100) if roe_annual else roe_t
            cagr = cagr_s if cagr_s is not None else cagr_t
            roe3 = roe3_s if roe3_s is not None else roe3_t

            crit = {
                "profit_cagr_3y": (cagr, lambda x: x > 15),
                "roe_current": (roe_now, lambda x: x > 15),
                "roe_3y_avg": (roe3, lambda x: x > 15),
                "debt_to_equity": (None if de is None else float(de), lambda x: x < 1),
                "pledged_pct": (pledge, lambda x: x < 20),
                "market_cap_cr": (None if mcap is None else float(mcap), lambda x: x > 500),
            }
            detail = {k: {"value": None if v is None else float(v), "result": judge(v, ok)} for k, (v, ok) in crit.items()}
            if len(fcf) < 3 or any(v is None for _, v in fcf):
                detail["fcf_each_year_gt_1cr"] = {"values": [None if v is None else float(v) for _, v in fcf], "result": "unknown"}
            else:
                vals = [float(v) for _, v in fcf]
                detail["fcf_each_year_gt_1cr"] = {"values": vals,
                                                  "result": "pass" if all(v > 1 for v in vals) else "fail"}
            failed = [k for k, v in detail.items() if v["result"] == "fail"]
            unknown = [k for k, v in detail.items() if v["result"] == "unknown"]
            flag = False if failed else (None if unknown else True)
            counts["true" if flag is True else "false" if flag is False else "null"] += 1
            cur.execute("""INSERT INTO strict_rule_all (security_id, checked_at, strict_rule, failed_criteria,
                               unknown_criteria, detail) VALUES (%s, now(), %s, %s, %s, %s)
                           ON CONFLICT (security_id) DO UPDATE SET checked_at = now(), strict_rule = EXCLUDED.strict_rule,
                               failed_criteria = EXCLUDED.failed_criteria, unknown_criteria = EXCLUDED.unknown_criteria,
                               detail = EXCLUDED.detail""",
                        (sid, flag, failed, unknown, Jsonb(detail)))
        conn.commit()
    print(f"securities: {len(rows)}  TRUE {counts['true']}  FALSE {counts['false']}  NULL {counts['null']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
