"""Backtest of the hpe_decision_v1 labels on past year-end decision dates.

For each decision date (1 July of each year), every stock is labelled BUY / HOLD / SELL using only data that was
published by that date (annual results count from fiscal year end + 90 days, the same rule the Top 15 chart uses).
Then the forward 12-month price return is measured for each label and compared with all stocks on the same dates.

Known limits (read before trusting the numbers):
  - Survivorship bias: only stocks still in the database are tested. Delisted or dropped stocks are missing,
    which flatters the results.
  - Returns are price only and gross of costs. Brokerage, STT and impact cost are not deducted.
  - Equal weight, no position sizing, no taxes.

Usage:
    ./venv/bin/python db/hpe_backtest.py            # prints the table and writes logs/harness/hpe_backtest_<date>.json
"""
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402
from dbconfig import TARGET  # noqa: E402
from hpe_decision import RULE_ID, decide  # noqa: E402

DECISION_YEARS = range(2019, 2026)
HORIZON_DAYS = 365
PUBLISH_LAG_DAYS = 90
LOG_DIR = ROOT / "logs" / "harness"


def load_annual(cur):
    """All annual rows with the year-end close, so P/E at each fiscal year end can be formed."""
    cur.execute("""SELECT h.security_id, h.fiscal_year_end, h.eps, h.net_profit_cr, h.roce_pct,
                          (SELECT p.close_price FROM prices_daily p
                            WHERE p.security_id = h.security_id AND p.trade_date <= h.fiscal_year_end
                            ORDER BY p.trade_date DESC LIMIT 1) AS fye_close
                   FROM annual_history_screener h
                   ORDER BY h.security_id, h.fiscal_year_end""")
    by_sid = {}
    for sid, fy, eps, profit, roce, fye_close in cur.fetchall():
        by_sid.setdefault(sid, []).append({
            "fy": fy,
            "eps": float(eps) if eps is not None else None,
            "profit": float(profit) if profit is not None else None,
            "roce": float(roce) if roce is not None else None,
            "fye_close": float(fye_close) if fye_close is not None else None,
        })
    return by_sid


def close_on_or_before(cur, day: dt.date, max_gap_days: int = 7) -> dict:
    """Last close for every stock on or before `day` (within max_gap_days)."""
    cur.execute("""SELECT DISTINCT ON (security_id) security_id, close_price
                   FROM prices_daily WHERE trade_date <= %s AND trade_date >= %s AND close_price > 0
                   ORDER BY security_id, trade_date DESC""",
                (day, day - dt.timedelta(days=max_gap_days)))
    return {sid: float(px) for sid, px in cur.fetchall()}


def features(rows, decision: dt.date):
    """Gate results and P/E for one stock, using only rows published by the decision date."""
    avail = [r for r in rows if r["fy"] + dt.timedelta(days=PUBLISH_LAG_DAYS) <= decision]
    if not avail:
        return None
    latest = avail[-1]
    # 5-year median of year-end P/E, dropping years more than 5x away from the stock's own median (data errors).
    pes = [r["fye_close"] / r["eps"] for r in avail[-5:] if r["eps"] and r["eps"] > 0 and r["fye_close"]]
    if len(pes) < 3:
        return None
    rough = statistics.median(pes)
    pes = [p for p in pes if rough / 5 <= p <= rough * 5]
    median = statistics.median(pes) if pes else None
    if not latest["eps"] or latest["eps"] <= 0:
        return None
    last4 = avail[-4:]
    if len(last4) < 4 or any(r["profit"] is None or r["roce"] is None for r in last4):
        return {"median": median, "pe": None, "gate_a": False, "gate_b": False, "gate_c": False}
    profits = [r["profit"] for r in last4]
    roces = [r["roce"] for r in last4]
    return {
        "median": median,
        "gate_b": all(profits[i] > profits[i - 1] for i in range(1, 4)),
        "gate_c": roces[-1] > roces[0],
        "latest_eps": latest["eps"],
    }


def run():
    out = {"rule_id": RULE_ID, "horizon_days": HORIZON_DAYS, "years": []}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        by_sid = load_annual(cur)
        for year in DECISION_YEARS:
            decision = dt.date(year, 7, 1)
            end = decision + dt.timedelta(days=HORIZON_DAYS)
            px0 = close_on_or_before(cur, decision)
            px1 = close_on_or_before(cur, end)
            labelled = {}
            for sid, rows in by_sid.items():
                if sid not in px0 or sid not in px1:
                    continue
                f = features(rows, decision)
                if f is None:
                    continue
                pe = px0[sid] / f["latest_eps"] if f.get("latest_eps") else None
                a = pe is not None and f["median"] is not None and f["median"] < pe
                label = decide(a, f.get("gate_b", False), f.get("gate_c", False), pe, f["median"])
                labelled[sid] = (label, px1[sid] / px0[sid] - 1)
            universe = [r for _, r in labelled.values()]
            uni_med = statistics.median(universe) if universe else None
            per_label = {}
            for lab in ("BUY", "HOLD", "SELL"):
                rets = [r for l, r in labelled.values() if l == lab]
                if not rets:
                    per_label[lab] = {"count": 0}
                    continue
                per_label[lab] = {
                    "count": len(rets),
                    "median_return_pct": round(statistics.median(rets) * 100, 2),
                    "excess_vs_universe_median_pct": round((statistics.median(rets) - uni_med) * 100, 2),
                    "share_beating_universe_median_pct": round(sum(r > uni_med for r in rets) / len(rets) * 100, 1),
                }
            out["years"].append({"decision_date": decision.isoformat(), "universe": len(universe),
                                 "universe_median_return_pct": round(uni_med * 100, 2) if uni_med is not None else None,
                                 "labels": per_label})
    return out


def print_table(out):
    print(f"Rule {out['rule_id']}, forward {out['horizon_days']} days, price return, gross of costs")
    print(f"{'decision':<12}{'universe':>9}{'uni med %':>11}  {'label':<6}{'count':>7}{'med ret %':>11}{'excess %':>10}{'beat %':>9}")
    for y in out["years"]:
        for lab in ("BUY", "HOLD", "SELL"):
            s = y["labels"][lab]
            if s["count"] == 0:
                print(f"{y['decision_date']:<12}{y['universe']:>9}{str(y['universe_median_return_pct']):>11}  {lab:<6}{0:>7}")
                continue
            print(f"{y['decision_date']:<12}{y['universe']:>9}{y['universe_median_return_pct']:>11}  {lab:<6}{s['count']:>7}"
                  f"{s['median_return_pct']:>11}{s['excess_vs_universe_median_pct']:>10}{s['share_beating_universe_median_pct']:>9}")
    # Average excess across years, per label
    print("\nAverage excess vs universe median, across years:")
    for lab in ("BUY", "HOLD", "SELL"):
        ex = [y["labels"][lab]["excess_vs_universe_median_pct"] for y in out["years"] if y["labels"][lab]["count"]]
        if ex:
            wins = sum(e > 0 for e in ex)
            print(f"  {lab:<5} average {round(sum(ex) / len(ex), 2):>6}%   positive in {wins} of {len(ex)} years")


if __name__ == "__main__":
    result = run()
    print_table(result)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"hpe_backtest_{dt.date.today().isoformat()}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\nSaved: {path}")
