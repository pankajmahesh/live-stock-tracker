"""Monthly backtest of a momentum and quality ranking (rule mq_v1). Read-only.

Each month (1st of month, 2019 to 2025), every stock is scored using only data available that day:
  momentum    price 1 month ago vs 12 months ago (skips the last month, the usual momentum convention)
  growth      latest published net profit growth (fiscal year end + 90 days, same lag as the Top 15 chart)
  quality     latest published ROCE
Each factor is turned into a percentile rank across the universe that month, and the score is the average.
The top 20% by score is the portfolio. Its next-month return is compared with the median stock that month.

Three variants are run so you can see which factor, if any, carries the result:
  composite (all three), momentum only, quality only (growth + ROCE).

Known limits (read before trusting the numbers):
  - Survivorship bias: only stocks still in the database are tested. Delisted or dropped stocks are missing.
  - Price returns only, gross of costs, equal weight, no taxes, no position limits.
  - One-month holding period, rebalanced monthly. Turnover cost is not deducted.

Usage:
    ./venv/bin/python db/momentum_backtest.py   # prints the table, writes logs/harness/mq_backtest_<date>.json
"""
import datetime as dt
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402
from dbconfig import TARGET  # noqa: E402
from hpe_backtest import PUBLISH_LAG_DAYS, close_on_or_before, load_annual  # noqa: E402

RULE_ID = "mq_v1"
START_YEAR, END_YEAR = 2019, 2025
TOP_SHARE = 0.20
LOG_DIR = ROOT / "logs" / "harness"


def first_of_month(y: int, m: int) -> dt.date:
    return dt.date(y, m, 1)


def percentile_map(values: dict) -> dict:
    """Rank each key by value, 0 (lowest) to 1 (highest)."""
    items = sorted(values.items(), key=lambda kv: kv[1])
    n = len(items)
    if n == 1:
        return {items[0][0]: 1.0}
    return {k: i / (n - 1) for i, (k, _) in enumerate(items)}


def annual_factors(rows, day: dt.date):
    """Latest published profit growth and ROCE, using only rows published by `day`."""
    avail = [r for r in rows if r["fy"] + dt.timedelta(days=PUBLISH_LAG_DAYS) <= day]
    if len(avail) < 2:
        return None
    last, prev = avail[-1], avail[-2]
    if last["profit"] is None or prev["profit"] is None or prev["profit"] <= 0 or last["roce"] is None:
        return None
    return {"growth": last["profit"] / prev["profit"] - 1, "roce": last["roce"]}


def run():
    results = {"rule_id": RULE_ID, "top_share": TOP_SHARE, "months": []}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        by_sid = load_annual(cur)
        for y in range(START_YEAR, END_YEAR + 1):
            for m in range(1, 13):
                t = first_of_month(y, m)
                t_fwd = t + dt.timedelta(days=31)
                t_1m = t - dt.timedelta(days=30)
                t_12m = t - dt.timedelta(days=365)
                p_t = close_on_or_before(cur, t)
                p_1m = close_on_or_before(cur, t_1m)
                p_12m = close_on_or_before(cur, t_12m)
                p_fwd = close_on_or_before(cur, t_fwd)

                feats = {}
                for sid, rows in by_sid.items():
                    if not all(sid in d for d in (p_t, p_1m, p_12m, p_fwd)):
                        continue
                    af = annual_factors(rows, t)
                    if af is None or p_12m[sid] <= 0 or p_1m[sid] <= 0:
                        continue
                    feats[sid] = {
                        "momentum": p_1m[sid] / p_12m[sid] - 1,
                        "growth": af["growth"],
                        "roce": af["roce"],
                        "fwd": p_fwd[sid] / p_t[sid] - 1,
                    }
                if len(feats) < 50:
                    continue

                pct = {k: percentile_map({s: f[k] for s, f in feats.items()}) for k in ("momentum", "growth", "roce")}
                variants = {
                    "composite": {s: (pct["momentum"][s] + pct["growth"][s] + pct["roce"][s]) / 3 for s in feats},
                    "momentum_only": {s: pct["momentum"][s] for s in feats},
                    "quality_only": {s: (pct["growth"][s] + pct["roce"][s]) / 2 for s in feats},
                }
                uni_med = statistics.median(f["fwd"] for f in feats.values())
                month = {"date": t.isoformat(), "universe": len(feats), "universe_median_fwd_pct": round(uni_med * 100, 2)}
                for name, score in variants.items():
                    ranked = sorted(score, key=lambda s: score[s], reverse=True)
                    k = max(1, math.floor(len(ranked) * TOP_SHARE))
                    top = [feats[s]["fwd"] for s in ranked[:k]]
                    top_med = statistics.median(top)
                    month[name] = {"n": k, "median_fwd_pct": round(top_med * 100, 2),
                                   "mean_fwd_pct": round(statistics.mean(top) * 100, 2),
                                   "excess_vs_universe_median_pct": round((top_med - uni_med) * 100, 2),
                                   "beats_universe_median": top_med > uni_med}
                results["months"].append(month)
    return results


def summarise(results):
    print(f"Rule {results['rule_id']}: top {int(TOP_SHARE * 100)}% by score, next-month return, gross of costs")
    print(f"Months tested: {len(results['months'])}")
    summary = {}
    for name in ("composite", "momentum_only", "quality_only"):
        ex = [m[name]["excess_vs_universe_median_pct"] for m in results["months"] if name in m]
        if len(ex) < 2:
            continue
        mean = statistics.mean(ex)
        sd = statistics.stdev(ex)
        t_stat = mean / (sd / math.sqrt(len(ex))) if sd > 0 else float("nan")
        hit = sum(1 for m in results["months"] if m.get(name, {}).get("beats_universe_median")) / len(ex) * 100
        summary[name] = {"months": len(ex), "avg_monthly_excess_pct": round(mean, 2),
                         "t_stat": round(t_stat, 2), "hit_rate_pct": round(hit, 1)}
        print(f"  {name:<14} avg monthly excess {mean:6.2f}%   t-stat {t_stat:5.2f}   "
              f"beats the median in {hit:5.1f}% of {len(ex)} months")
    results["summary"] = summary
    print("\nYear by year, average monthly excess (composite):")
    for y in range(START_YEAR, END_YEAR + 1):
        ex = [m["composite"]["excess_vs_universe_median_pct"] for m in results["months"]
              if m["date"].startswith(str(y)) and "composite" in m]
        if ex:
            print(f"  {y}: {statistics.mean(ex):6.2f}%  ({len(ex)} months)")
    return results


if __name__ == "__main__":
    res = summarise(run())
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"mq_backtest_{dt.date.today().isoformat()}.json"
    path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"\nSaved: {path}")
