"""Point-in-time factor test on 10 years of history (2016-2025).

For each month-end t: factors use the latest fiscal year with fiscal_year_end + 90 days <= t (reporting lag).
Stocks are ranked on each factor and split into five groups. The spread is the mean 12-month return of the
best group minus the worst group, both measured against the median stock that month.
Banks, NBFCs and insurers are excluded (margins and debt mean something different there).

Caveats printed with the results: universe is today's survivors (flatters results), shares are estimated from
equity capital and today's face value, and 12-month windows overlap, so per-month t-stats are overstated.
The non-overlapping t-stat uses one start month per year (January) to avoid that.

Usage: ./venv/bin/python db/factor_test_history.py
"""
import bisect
import csv
import datetime as dt
import math
import statistics
from collections import defaultdict
from pathlib import Path

import psycopg

from dbconfig import TARGET
LAG_DAYS = 90
SPLIT = "2022-01-01"
OUT = Path(__file__).resolve().parent.parent / "data" / "backtest" / "factor_test_history.csv"

# name -> True if a higher value is better
FACTORS = {
    "pb_low": False, "roe": True, "roce": True, "opm": True, "opm_change_3y": True,
    "debt_to_equity_low": False, "sales_cagr_3y": True, "profit_cagr_3y": True,
    "cfo_to_profit": True, "interest_cover": True, "fcf_margin": True, "momentum_12_1": True,
    "pb_vs_peers_low": False, "roe_vs_peers": True,
}


def load():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol, COALESCE(segment,'') FROM securities")
        meta = {i: (s, seg) for i, s, seg in cur.fetchall()}
        cur.execute("""SELECT security_id, fiscal_year_end, sales_cr, net_profit_cr, equity_capital_cr, reserves_cr,
                              face_value, opm_pct, borrowings_cr, cfo_cr, fcf_cr, roce_pct, interest_cr, pbt_cr
                       FROM annual_history_screener ORDER BY security_id, fiscal_year_end""")
        fin = defaultdict(list)
        for r in cur.fetchall():
            fin[r[0]].append(r[1:])
        cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily WHERE close_price > 0 "
                    "ORDER BY security_id, trade_date")
        dates, vals = defaultdict(list), defaultdict(list)
        for sid, d, p in cur.fetchall():
            dates[sid].append(d)
            vals[sid].append(float(p))
        cur.execute("""SELECT p.security_id, s2.id FROM company_peers p
                       JOIN securities s2 ON s2.symbol = p.peer_screener_id
                       JOIN securities s1 ON s1.id = p.security_id
                       WHERE s2.id <> p.security_id
                         AND p.source_as_of = (SELECT MAX(x.source_as_of) FROM company_peers x WHERE x.security_id = p.security_id)""")
        peers = defaultdict(set)
        for sid, peer_id in cur.fetchall():
            peers[sid].add(peer_id)
    return meta, fin, dates, vals, peers


def f(x):
    return None if x is None else float(x)


def main():
    meta, fin, dates, vals, peers = load()

    def px(sid, day):
        ds = dates.get(sid)
        if not ds:
            return None
        i = bisect.bisect_right(ds, day) - 1
        return vals[sid][i] if i >= 0 else None

    months = []
    d = dt.date(2016, 7, 1)
    while d <= dt.date(2025, 10, 1):
        months.append(d)
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)

    # results[factor][month] = spread in percentage points
    spreads = {k: {} for k in FACTORS}
    counts = {}
    for t in months:
        t_fwd = t + dt.timedelta(days=365)
        cut = t - dt.timedelta(days=LAG_DAYS)
        rows = []
        for sid, recs in fin.items():
            if meta.get(sid, ("", ""))[1] == "bank_nbfc":
                continue
            avail = [r for r in recs if r[0] <= cut]
            if not avail:
                continue
            cur_r = avail[-1]
            fye = cur_r[0]
            (_, sales, np_, eq_cap, res, fv, opm, bor, cfo, fcf, roce, intr, pbt) = cur_r
            sales, np_, eq_cap, res, fv = f(sales), f(np_), f(eq_cap), f(res), f(fv)
            if eq_cap is None or res is None or not fv or fv <= 0:
                continue
            book = eq_cap + res
            if book <= 0:
                continue
            p0, p1 = px(sid, t), px(sid, t_fwd)
            if not p0 or not p1:
                continue
            shares = eq_cap * 1e7 / fv
            pb = p0 / (book * 1e7 / shares) if shares > 0 else None
            # three years earlier (same fiscal-year spacing)
            past = [r for r in avail if r[0] <= fye.replace(year=fye.year - 3) + dt.timedelta(days=10)]
            old = past[-1] if past else None
            opm_c = None
            sales_g = prof_g = None
            if old is not None:
                if opm is not None and old[6] is not None:
                    opm_c = float(opm) - float(old[6])
                if sales and f(old[1]) and f(old[1]) > 0:
                    sales_g = (sales / f(old[1])) ** (1 / 3) - 1
                if np_ and f(old[2]) and np_ > 0 and f(old[2]) > 0:
                    prof_g = (np_ / f(old[2])) ** (1 / 3) - 1
            interest = f(intr)
            cover = None
            if pbt is not None and interest is not None:
                cover = 50.0 if interest <= 0.01 else min(50.0, (f(pbt) + interest) / interest)
            # 12-1 momentum
            m_a = px(sid, t - dt.timedelta(days=365))
            m_b = px(sid, t - dt.timedelta(days=30))
            mom = (m_b / m_a - 1) if m_a and m_b else None
            rows.append({
                "sid": sid,
                "ret": p1 / p0 - 1,
                "pb_low": pb if pb and pb > 0 else None,
                "roe": np_ / book if np_ is not None else None,
                "roce": f(roce),
                "opm": f(opm),
                "opm_change_3y": opm_c,
                "debt_to_equity_low": f(bor) / book if bor is not None else None,
                "sales_cagr_3y": sales_g,
                "profit_cagr_3y": prof_g,
                "cfo_to_profit": f(cfo) / np_ if cfo is not None and np_ and np_ > 0 else None,
                "interest_cover": cover,
                "fcf_margin": f(fcf) / sales if fcf is not None and sales and sales > 0 else None,
                "momentum_12_1": mom,
            })
        if len(rows) < 100:
            continue
        # peer-relative factors: own value divided by (or minus) the median of peers that are in the universe
        by_sid = {r["sid"]: r for r in rows}
        for r in rows:
            r["pb_vs_peers_low"] = None
            r["roe_vs_peers"] = None
            group = [by_sid[q] for q in peers.get(r["sid"], ()) if q in by_sid]
            pbs = [g["pb_low"] for g in group if g["pb_low"]]
            roes = [g["roe"] for g in group if g["roe"] is not None]
            if len(pbs) >= 3 and r["pb_low"]:
                r["pb_vs_peers_low"] = r["pb_low"] / statistics.median(pbs)
            if len(roes) >= 3 and r["roe"] is not None:
                r["roe_vs_peers"] = r["roe"] - statistics.median(roes)
        counts[t] = len(rows)
        med = statistics.median(r["ret"] for r in rows)
        for name, higher_better in FACTORS.items():
            have = [r for r in rows if r[name] is not None]
            if len(have) < 100:
                continue
            have.sort(key=lambda r: r[name], reverse=higher_better)
            k = len(have) // 5
            top = statistics.mean(r["ret"] - med for r in have[:k])
            bottom = statistics.mean(r["ret"] - med for r in have[-k:])
            spreads[name][t] = (top - bottom) * 100

    def summary(name, sel):
        vs = [v for m, v in spreads[name].items() if sel(m)]
        if len(vs) < 6:
            return None
        sd = statistics.pstdev(vs)
        return {"n": len(vs), "mean": statistics.mean(vs), "pos": sum(v > 0 for v in vs) / len(vs),
                "t_nonoverlap": None}

    def nonoverlap_t(name):
        vs = [v for m, v in spreads[name].items() if m.month == 1]
        if len(vs) < 5:
            return None, len(vs)
        sd = statistics.stdev(vs)
        return (statistics.mean(vs) / (sd / math.sqrt(len(vs))) if sd else None), len(vs)

    print(f"months tested: {len(counts)}, stocks per month: {min(counts.values())} to {max(counts.values())}")
    print("spread = best fifth minus worst fifth, 12-month excess return, percentage points\n")
    print(f"{'factor':22s} {'all':>7s} {'<2022':>7s} {'2022+':>7s} {'% months +':>10s} {'t (yearly)':>10s}")
    rows_out = []
    for name in sorted(FACTORS, key=lambda n: -(summary(n, lambda m: True) or {"mean": -99})["mean"]):
        a = summary(name, lambda m: True)
        e = summary(name, lambda m: m.isoformat() < SPLIT)
        l = summary(name, lambda m: m.isoformat() >= SPLIT)
        t_, ny = nonoverlap_t(name)
        if not a:
            continue
        print(f"{name:22s} {a['mean']:7.1f} {e['mean'] if e else float('nan'):7.1f} "
              f"{l['mean'] if l else float('nan'):7.1f} {a['pos']*100:9.0f}% {t_ if t_ is not None else float('nan'):10.2f}")
        rows_out.append({"factor": name, "mean_all": round(a["mean"], 2),
                         "mean_early": round(e["mean"], 2) if e else None, "mean_late": round(l["mean"], 2) if l else None,
                         "pct_months_positive": round(a["pos"] * 100), "t_yearly": round(t_, 2) if t_ is not None else None,
                         "n_months": a["n"]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
