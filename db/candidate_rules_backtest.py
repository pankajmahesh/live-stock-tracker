"""Monthly backtest of candidate Top 15 rules, net of an assumed trading cost. Read-only.

Each month (1st of month, 2019 to 2025), every stock is scored using only data available that day.
Candidates:
  momentum_only   top 20% by 1-month-skipped 12-month price momentum
  composite       top 20% by the average of momentum, latest profit growth and latest ROCE percentiles
  quality_only    top 20% by the average of profit growth and ROCE percentiles
  approved_screen every stock that passes all three approved gates (hpe_v1, monthly version):
                  median 5-year year-end P/E below today's P/E; profit up 3 years running; ROCE up over 3 years

Each candidate is held for one month and rebalanced. Net return = gross return minus turnover x COST_PER_REPLACEMENT.
COST_PER_REPLACEMENT is an assumption (0.5% for replacing the whole portfolio: brokerage, STT, impact).
Change it here and re-run; it is not measured.

Known limits:
  - Survivorship bias: delisted or dropped stocks are missing. This flatters every candidate.
  - Equal weight, no taxes, no position limits, no slippage beyond COST_PER_REPLACEMENT.

Usage:
    ./venv/bin/python db/candidate_rules_backtest.py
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
from hpe_backtest import close_on_or_before, features, load_annual  # noqa: E402
from momentum_backtest import annual_factors, percentile_map  # noqa: E402

START_YEAR, END_YEAR = 2019, 2025
TOP_SHARE = 0.20
MIN_PORTFOLIO = 10
COST_PER_REPLACEMENT = 0.005  # ASSUMPTION: 0.5% to replace the whole portfolio
LOG_DIR = ROOT / "logs" / "harness"
CANDIDATES = ("momentum_only", "composite", "quality_only", "approved_screen")


def month_features(cur, by_sid, t: dt.date, need_fwd: bool = True):
    """Features for every stock on date t. need_fwd=False for a live ranking, where the next month is not known yet."""
    t_fwd = t + dt.timedelta(days=31)
    t_1m = t - dt.timedelta(days=30)
    t_12m = t - dt.timedelta(days=365)
    p_t = close_on_or_before(cur, t)
    p_1m = close_on_or_before(cur, t_1m)
    p_12m = close_on_or_before(cur, t_12m)
    p_fwd = close_on_or_before(cur, t_fwd) if need_fwd else {}
    feats = {}
    for sid, rows in by_sid.items():
        if not all(sid in d for d in (p_t, p_1m, p_12m)):
            continue
        if need_fwd and sid not in p_fwd:
            continue
        af = annual_factors(rows, t)
        if af is None or p_12m[sid] <= 0 or p_1m[sid] <= 0:
            continue
        f = features(rows, t)
        pe = p_t[sid] / f["latest_eps"] if (f and f.get("latest_eps")) else None
        gate_a = pe is not None and f.get("median") is not None and f["median"] < pe
        feats[sid] = {
            "momentum": p_1m[sid] / p_12m[sid] - 1,
            "growth": af["growth"],
            "roce": af["roce"],
            "gate_a": gate_a,
            "gate_b": bool(f and f.get("gate_b")),
            "gate_c": bool(f and f.get("gate_c")),
            "fwd": (p_fwd[sid] / p_t[sid] - 1) if need_fwd else None,
        }
    return feats


def picks_for(feats, pct, name):
    if name == "approved_screen":
        return [s for s, f in feats.items() if f["gate_a"] and f["gate_b"] and f["gate_c"]]
    if name == "momentum_only":
        score = {s: pct["momentum"][s] for s in feats}
    elif name == "composite":
        score = {s: (pct["momentum"][s] + pct["growth"][s] + pct["roce"][s]) / 3 for s in feats}
    else:  # quality_only
        score = {s: (pct["growth"][s] + pct["roce"][s]) / 2 for s in feats}
    ranked = sorted(score, key=lambda s: score[s], reverse=True)
    return ranked[:max(1, math.floor(len(ranked) * TOP_SHARE))]


def run():
    out = {"cost_per_replacement": COST_PER_REPLACEMENT, "top_share": TOP_SHARE, "months": []}
    prev = {c: set() for c in CANDIDATES}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        by_sid = load_annual(cur)
        for y in range(START_YEAR, END_YEAR + 1):
            for m in range(1, 13):
                t = dt.date(y, m, 1)
                feats = month_features(cur, by_sid, t)
                if len(feats) < 50:
                    continue
                pct = {k: percentile_map({s: f[k] for s, f in feats.items()}) for k in ("momentum", "growth", "roce")}
                uni_med = statistics.median(f["fwd"] for f in feats.values())
                row = {"date": t.isoformat(), "universe": len(feats), "universe_median_fwd_pct": round(uni_med * 100, 2)}
                for name in CANDIDATES:
                    picks = picks_for(feats, pct, name)
                    if len(picks) < MIN_PORTFOLIO:
                        row[name] = None
                        prev[name] = set()
                        continue
                    cur_set = set(picks)
                    turnover = 1 - len(cur_set & prev[name]) / len(cur_set) if prev[name] else 1.0
                    prev[name] = cur_set
                    gross = statistics.median(feats[s]["fwd"] for s in picks)
                    gross_ex = gross - uni_med
                    cost = turnover * COST_PER_REPLACEMENT
                    row[name] = {"n": len(picks), "turnover_pct": round(turnover * 100, 1),
                                 "gross_excess_pct": round(gross_ex * 100, 2),
                                 "net_excess_pct": round((gross_ex - cost) * 100, 2),
                                 "beats_median_net": gross_ex - cost > 0}
                out["months"].append(row)
    return out


def summarise(out):
    print(f"Net of an assumed {COST_PER_REPLACEMENT * 100:.1f}% cost per full replacement (ASSUMPTION). Survivorship bias not corrected.")
    print(f"{'candidate':<16}{'months':>7}{'avg net excess %':>18}{'t-stat':>9}{'beats median %':>16}{'avg turnover %':>16}")
    summary = {}
    for name in CANDIDATES:
        rows = [m[name] for m in out["months"] if m.get(name)]
        if len(rows) < 2:
            print(f"{name:<16}  too few months with {MIN_PORTFOLIO}+ names")
            continue
        ex = [r["net_excess_pct"] for r in rows]
        mean = statistics.mean(ex)
        sd = statistics.stdev(ex)
        t = mean / (sd / math.sqrt(len(ex))) if sd > 0 else float("nan")
        hit = sum(r["beats_median_net"] for r in rows) / len(rows) * 100
        turn = statistics.mean(r["turnover_pct"] for r in rows)
        summary[name] = {"months": len(rows), "avg_net_excess_pct": round(mean, 2), "t_stat": round(t, 2),
                         "beats_median_pct": round(hit, 1), "avg_turnover_pct": round(turn, 1)}
        print(f"{name:<16}{len(rows):>7}{mean:>18.2f}{t:>9.2f}{hit:>16.1f}{turn:>16.1f}")
    out["summary"] = summary
    return out


if __name__ == "__main__":
    res = summarise(run())
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"candidate_rules_{dt.date.today().isoformat()}.json"
    path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"\nSaved: {path}")
