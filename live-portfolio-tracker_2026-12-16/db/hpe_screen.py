"""Historical P/E screen (rule hpe_v1). Writes the qualifying stocks to hpe_screen_daily; the Top 15 tab reads rank <= 15.

Gates (a stock must pass all):
  A. median year-end P/E of the last 5 fiscal years is below the current P/E (Screener stock_pe)
  B. net profit rose in each of the last 3 fiscal years
  C. ROCE in the latest fiscal year is above ROCE three years earlier
  D. excluded: current P/E at or below the universe median AND latest-year profit growth below zero
Ranking among those that pass (lower average rank is better):
  PEG ratio (lower), operating margin % (higher), 3-year EPS CAGR % (higher)

Year-end P/E = share price on or just before the fiscal year end / that year's EPS. Prices are not split-adjusted
in every case, so a year with a split or bonus can show a wrong P/E (see the notes in the output).

Usage: ./venv/bin/python db/hpe_screen.py
"""
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import psycopg  # noqa: E402
from dbconfig import TARGET  # noqa: E402

RULE_ID = "hpe_v1"
HIST_YEARS = 5


def _f(x):
    return None if x is None else float(x)


def run(conn, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    with conn.cursor() as cur:
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, stock_pe, peg_ratio
                       FROM screener_top_ratios WHERE stock_pe IS NOT NULL
                       ORDER BY security_id, as_of_date DESC""")
        cur_ratios = {r[0]: (_f(r[1]), _f(r[2])) for r in cur.fetchall()}

        cur.execute("""SELECT s.id, s.symbol FROM securities s WHERE COALESCE(s.is_active, true)""")
        symbols = dict(cur.fetchall())

        cur.execute("""SELECT security_id, fiscal_year_end, eps, net_profit_cr, roce_pct, opm_pct
                       FROM annual_history_screener WHERE fiscal_year_end <= %s
                       ORDER BY security_id, fiscal_year_end""", (today,))
        hist = {}
        for sid, fy, eps, np_, roce, opm in cur.fetchall():
            hist.setdefault(sid, []).append((fy, _f(eps), _f(np_), _f(roce), _f(opm)))

        cur.execute("""SELECT DISTINCT ON (f.fy, p.security_id) p.security_id, f.fy, p.close_price
                       FROM (SELECT DISTINCT fiscal_year_end AS fy FROM annual_history_screener) f
                       JOIN prices_daily p ON p.trade_date <= f.fy AND p.trade_date >= f.fy - interval '10 days'
                       ORDER BY f.fy, p.security_id, p.trade_date DESC""")
        price_at = {(r[0], r[1]): _f(r[2]) for r in cur.fetchall()}

    current_pes = [pe for pe, _ in cur_ratios.values() if pe and pe > 0]
    universe_median_pe = statistics.median(current_pes) if current_pes else None

    candidates = []
    stats = {"with_history": 0, "fail_A": 0, "fail_B": 0, "fail_C": 0, "fail_D": 0}
    for sid, yrs in hist.items():
        if sid not in symbols or sid not in cur_ratios:
            continue
        current_pe, peg = cur_ratios[sid]
        if not current_pe or current_pe <= 0:
            continue
        stats["with_history"] += 1
        series = []
        for fy, eps, np_, roce, opm in yrs[-HIST_YEARS:]:
            p = price_at.get((sid, fy))
            pe = (p / eps) if (p and eps and eps > 0) else None
            series.append({"fy": fy.isoformat(), "pe": round(pe, 2) if pe else None})
        pes = [s["pe"] for s in series if s["pe"]]
        if len(pes) < 3:
            continue
        # A year more than 5x away from the stock's own median is a data error (EPS or split), not a valuation: drop it
        rough = statistics.median(pes)
        for s in series:
            if s["pe"] and (s["pe"] > 5 * rough or s["pe"] < rough / 5):
                s["pe"] = None
                s["dropped"] = "outlier"
        pes = [s["pe"] for s in series if s["pe"]]
        if len(pes) < 3:
            continue
        hist_median = statistics.median(pes)
        if not hist_median < current_pe:
            stats["fail_A"] += 1
            continue
        recent = yrs[-4:]
        if len(recent) < 4 or any(r[2] is None for r in recent):
            stats["fail_B"] += 1
            continue
        profits = [r[2] for r in recent]
        if not all(profits[i] > profits[i - 1] for i in range(1, 4)):
            stats["fail_B"] += 1
            continue
        roces = [r[3] for r in recent]
        if roces[0] is None or roces[-1] is None or not roces[-1] > roces[0]:
            stats["fail_C"] += 1
            continue
        latest_growth = (profits[-1] / profits[-2] - 1) * 100 if profits[-2] else None
        if universe_median_pe and current_pe <= universe_median_pe and latest_growth is not None and latest_growth < 0:
            stats["fail_D"] += 1
            continue
        eps0, eps3 = recent[0][1], recent[-1][1]
        eps_cagr = ((eps3 / eps0) ** (1 / 3) - 1) * 100 if (eps0 and eps3 and eps0 > 0 and eps3 > 0) else None
        candidates.append({
            "security_id": sid, "symbol": symbols[sid], "current_pe": current_pe, "hist_median_pe": hist_median,
            "peg_ratio": peg if peg and peg > 0 else None, "opm_pct": recent[-1][4],
            "eps_cagr_3y_pct": eps_cagr, "profit_growth_pct": latest_growth,
            "roce_latest_pct": roces[-1], "roce_3y_ago_pct": roces[0], "pe_history": series,
        })

    # Rank: PEG low is good, margin high is good, EPS growth high is good. Missing values rank last.
    def rank_by(key, reverse):
        vals = [(c[key], c["security_id"]) for c in candidates if c[key] is not None]
        vals.sort(key=lambda v: v[0], reverse=reverse)
        pos = {sid: i + 1 for i, (_, sid) in enumerate(vals)}
        return {c["security_id"]: pos.get(c["security_id"], len(candidates)) for c in candidates}

    r_peg = rank_by("peg_ratio", reverse=False)
    r_opm = rank_by("opm_pct", reverse=True)
    r_eps = rank_by("eps_cagr_3y_pct", reverse=True)
    for c in candidates:
        c["score"] = (r_peg[c["security_id"]] + r_opm[c["security_id"]] + r_eps[c["security_id"]]) / 3
    candidates.sort(key=lambda c: (c["score"], c["symbol"]))
    for i, c in enumerate(candidates, 1):
        c["rank"] = i

    with conn.cursor() as cur:
        cur.execute("DELETE FROM hpe_screen_daily WHERE as_of_date = %s AND rule_id = %s", (today, RULE_ID))
        for c in candidates:
            cur.execute("""INSERT INTO hpe_screen_daily (as_of_date, rule_id, security_id, rank, current_pe, hist_median_pe,
                             peg_ratio, opm_pct, eps_cagr_3y_pct, profit_growth_pct, roce_latest_pct, roce_3y_ago_pct, pe_history)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        (today, RULE_ID, c["security_id"], c["rank"], c["current_pe"], c["hist_median_pe"], c["peg_ratio"],
                         c["opm_pct"], c["eps_cagr_3y_pct"], c["profit_growth_pct"], c["roce_latest_pct"],
                         c["roce_3y_ago_pct"], json.dumps(c["pe_history"])))
    conn.commit()
    return {"as_of": today.isoformat(), "universe_median_pe": universe_median_pe, "qualifying": len(candidates),
            "stats": stats, "top15": [c["symbol"] for c in candidates[:15]]}


if __name__ == "__main__":
    with psycopg.connect(TARGET) as conn:
        print(json.dumps(run(conn), indent=2))
