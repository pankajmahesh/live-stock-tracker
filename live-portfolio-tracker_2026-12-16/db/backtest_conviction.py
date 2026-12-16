"""Point-in-time backtest of the conviction rules (v1, historical subset).

For each test date D (monthly, 2017-01 .. 2025-10; set by monthly_dates):
  * factors use only fiscal years whose March year-end + 6 months <= D (filing lag)
  * prices use only data on or before D
  * outcome = 12-month price return after D (price only, no dividends)
Factors kept from v1 (no history available): roe_current, roe_3y, roce, profit_cagr_3y, sales_cagr_3y,
fcf_years, debt_to_equity, momentum_1y. Dropped: pledge, pe_vs_industry, fcf_yield (not point-in-time).
Weights and thresholds are the v1 values. Coverage >= 70% of the kept weight, else no score.
Reports per date: rank IC (Spearman), mean return of each score quintile, and top minus bottom spread.
Also reports a momentum-only baseline. Output: data/backtest/conviction_backtest.csv and printed summary.
"""
import csv
import datetime as dt
import glob
import json
import os
import sys

import numpy as np
import pandas as pd
import psycopg

from dbconfig import TARGET
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LAG = dt.timedelta(days=183)
WEIGHTS = {"roe_current": 10, "roe_3y": 8, "roce": 7, "profit_cagr_3y": 12, "sales_cagr_3y": 8,
           "fcf_years": 9, "debt_to_equity": 15, "momentum_1y": 5}
TOTAL_W = sum(WEIGHTS.values())
def monthly_dates(start=dt.date(2017, 1, 1), end=dt.date(2025, 10, 1)):
    out, y, m = [], start.year, start.month
    while dt.date(y, m, 1) <= end:
        out.append(dt.date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


TEST_DATES = monthly_dates()


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def fy_end(label):
    try:
        y = int(label.split()[-1])
        return dt.date(y, 3, 31)
    except (ValueError, IndexError):
        return None


def load_screener(path):
    d = json.load(open(path, encoding="utf-8")).get("data")
    if not d:
        return None
    hdr = d["profitLoss"]["headers"]
    years = [fy_end(h) for h in hdr]

    def series(section, row, src=None):
        data = (src or d[section]["data"]).get(row, {}) if section else src.get(row, {})
        out = {}
        for h in hdr:
            e = fy_end(h)
            if e is None:
                continue
            v = data.get(h)
            out[e] = num(v)
        return out

    return {
        "np": series("profitLoss", "Net Profit"),
        "sales": series("profitLoss", "Sales"),
        "eq": {e: (None if (d["balanceSheet"]["data"].get("Equity Capital", {}).get(h) is None and d["balanceSheet"]["data"].get("Reserves", {}).get(h) is None)
                   else num(d["balanceSheet"]["data"].get("Equity Capital", {}).get(h)) + num(d["balanceSheet"]["data"].get("Reserves", {}).get(h)))
               for e, h in zip(years, hdr) if e},
        "debt": {fy_end(h): num(d["balanceSheet"]["data"].get("Borrowings", {}).get(h)) for h in hdr if fy_end(h)},
        "fcf": {fy_end(h): num(d["cashFlow"]["data"].get("Free Cash Flow", {}).get(h)) for h in d["cashFlow"]["headers"] if fy_end(h)},
        "roce": {fy_end(h): num(d["ratios"]["data"].get("ROCE %", {}).get(h)) for h in d["ratios"]["headers"] if fy_end(h)},
    }


def cagr(a, b, years):
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return ((a / b) ** (1 / years) - 1) * 100


def lin(x, lo, hi):
    if x is None:
        return None
    return max(0.0, min(1.0, (x - lo) / (hi - lo)))


def factors(s, D):
    usable = sorted(e for e in s["np"] if e + LAG <= D and s["np"][e] is not None)
    if not usable:
        return {}
    L = usable[-1]
    prev = [e for e in usable if e < L]
    f = {}
    def at(series, e):
        return series.get(e)
    # roe per year (net profit / average equity), needs the previous year's equity
    def roe_year(e):
        eq_now = at(s["eq"], e)
        prev_e = [x for x in s["eq"] if x < e and s["eq"][x] is not None]
        if eq_now is None or not prev_e or at(s["np"], e) is None:
            return None
        eq_prev = s["eq"][max(prev_e)]
        avg = (eq_now + eq_prev) / 2
        return None if avg <= 0 else at(s["np"], e) / avg * 100
    f["roe_current"] = roe_year(L)
    three = [e for e in usable[-3:]]
    rois = [roe_year(e) for e in three]
    f["roe_3y"] = None if len(three) < 3 or any(r is None for r in rois) else sum(rois) / 3
    f["roce"] = at(s["roce"], L) if L in s["roce"] else None
    # 3-year CAGRs over the last 3 usable years
    e0 = [e for e in usable if e <= L and (L.year - e.year) == 3]
    f["profit_cagr_3y"] = cagr(at(s["np"], L), at(s["np"], e0[0]), 3) if e0 else None
    e0s = [e for e in s["sales"] if s["sales"][e] is not None and (L.year - e.year) == 3 and e + LAG <= D]
    f["sales_cagr_3y"] = cagr(at(s["sales"], L), at(s["sales"], e0s[0]), 3) if e0s and at(s["sales"], L) else None
    fc = [s["fcf"].get(e) for e in usable[-3:]]
    f["fcf_years"] = None if len(usable[-3:]) < 3 or any(v is None for v in fc) else sum(1 for v in fc if v > 1) / 3
    debt, eq = at(s["debt"], L), at(s["eq"], L)
    f["debt_to_equity"] = None if debt is None or eq is None or eq <= 0 else debt / eq
    return f


def score(f):
    sc = {
        "roe_current": lin(f.get("roe_current"), 5, 25),
        "roe_3y": lin(f.get("roe_3y"), 5, 25),
        "roce": lin(f.get("roce"), 5, 25),
        "profit_cagr_3y": lin(f.get("profit_cagr_3y"), 0, 25),
        "sales_cagr_3y": lin(f.get("sales_cagr_3y"), 0, 20),
        "fcf_years": f.get("fcf_years"),
        "debt_to_equity": lin(f.get("debt_to_equity"), 2, 0.5),
        "momentum_1y": lin(f.get("momentum_1y"), -30, 30),
    }
    avail = [k for k, v in sc.items() if v is not None]
    w = sum(WEIGHTS[k] for k in avail)
    if w / TOTAL_W < 0.70:
        return None
    return sum(WEIGHTS[k] * sc[k] for k in avail) / w * 100


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol FROM securities")
        sid = {sym: i for i, sym in cur.fetchall()}
        cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily ORDER BY security_id, trade_date")
        px = {}
        for s_, d_, c_ in cur.fetchall():
            px.setdefault(s_, []).append((d_, float(c_)))

    def close_on_or_before(series, d):
        lo, hi = 0, len(series) - 1
        best = None
        while lo <= hi:
            m = (lo + hi) // 2
            if series[m][0] <= d:
                best = series[m]; lo = m + 1
            else:
                hi = m - 1
        return best

    screens = {}
    for path in glob.glob(os.path.join(ROOT, "data", "screener", "*.json")):
        sym = os.path.basename(path)[:-5]
        if sym not in sid:
            continue
        try:
            s = load_screener(path)
        except Exception:
            s = None
        if s:
            screens[sid[sym]] = s

    rows = []
    for D in TEST_DATES:
        D_end = D + dt.timedelta(days=365)
        for security, s in screens.items():
            series = px.get(security)
            if not series:
                continue
            p0 = close_on_or_before(series, D)
            p_prev = close_on_or_before(series, D - dt.timedelta(days=365))
            p1 = close_on_or_before(series, D_end)
            if not (p0 and p_prev and p1) or p0[0] < D - dt.timedelta(days=10) or p1[0] < D_end - dt.timedelta(days=10):
                continue
            if p_prev[0] < D - dt.timedelta(days=375):
                continue
            f = factors(s, D)
            f["momentum_1y"] = (p0[1] / p_prev[1] - 1) * 100
            sc = score(f)
            if sc is None:
                continue
            rows.append({"as_of": D.isoformat(), "security_id": security, "score": sc,
                         "momentum_1y": f["momentum_1y"], "fwd_12m_pct": (p1[1] / p0[1] - 1) * 100})
    out = os.path.join(ROOT, "data", "backtest", "conviction_backtest.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["as_of"])
        w.writeheader(); w.writerows(rows)
    if not rows:
        print("no observations: check data coverage"); return 1

    df = pd.DataFrame(rows)
    summ = []
    for d, g in df.groupby("as_of"):
        if len(g) < 50:
            continue
        ic = g["score"].rank().corr(g["fwd_12m_pct"].rank())
        mic = g["momentum_1y"].rank().corr(g["fwd_12m_pct"].rank())
        g = g.assign(q=pd.qcut(g["score"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]))
        qm = g.groupby("q", observed=False)["fwd_12m_pct"].mean()
        spread = qm.loc[5] - qm.loc[1]
        summ.append({"as_of": d, "n": len(g), "rank_ic": round(ic, 3), "momentum_ic": round(mic, 3),
                     "Q1_fwd_pct": round(qm.loc[1], 1), "Q5_fwd_pct": round(qm.loc[5], 1),
                     "spread_Q5_minus_Q1": round(spread, 1)})
    res = pd.DataFrame(summ)
    print(res.to_string(index=False))
    print()
    print(f"dates tested: {len(res)}   mean rank IC: {res['rank_ic'].mean():.3f}   "
          f"mean momentum IC: {res['momentum_ic'].mean():.3f}")
    print(f"mean spread Q5-Q1: {res['spread_Q5_minus_Q1'].mean():.1f} pct points; "
          f"positive in {int((res['spread_Q5_minus_Q1'] > 0).sum())} of {len(res)} dates")
    print("note: 12-month windows overlap across dates; universe is today's listed stocks (survivorship bias)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
