"""Monthly point-in-time factor study (no Ollama). Each factor is ranked across the stocks available each month and
tested against the next 12-month return. Writes data/backtest/factor_study.csv and prints summaries for the
discovery period (2017-2021) and the holdout period (2022-2025).
"""
import csv
import datetime as dt
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "db"))
sys.path.insert(0, os.path.join(ROOT, "assets"))
import backtest_conviction as bc  # noqa: E402
from pit_ollama_backtest import load_prices, on_or_before  # noqa: E402
from fetch_screener_top_ratios import num as _num  # noqa: E402


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return _num(v)

OUT = os.path.join(ROOT, "data", "backtest", "factor_study.csv")
FACTORS = ["mom_12_1", "mom_1m", "low_vol", "book_to_price", "size_small", "roe", "roce", "profit_growth", "quality_v1", "combo"]


def monthly(start=dt.date(2017, 1, 1), end=dt.date(2025, 10, 1)):
    out, y, m = [], start.year, start.month
    while dt.date(y, m, 1) <= end:
        out.append(dt.date(y, m, 1))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def main():
    px = load_prices()
    screens, face = {}, {}
    for path in glob.glob(os.path.join(ROOT, "data", "screener", "*.json")):
        sym = os.path.basename(path)[:-5]
        if sym not in px:
            continue
        try:
            loaded = bc.load_screener(path)
            if not loaded:
                continue
            screens[sym] = loaded
            raw = json.load(open(path))["data"]
            fvp = os.path.join(ROOT, "data", "screener_json", f"{sym}.json")
            fv = num(json.load(open(fvp))["headline"].get("Face Value", "").replace("₹", "").strip()) if os.path.exists(fvp) else None
            face[sym] = (fv, raw)
        except Exception:
            continue
    rows = []
    for D in monthly():
        recs = []
        for sym, s in screens.items():
            series = px[sym]
            i0 = on_or_before(series, D)
            if i0 is None or i0 < 260 or series[i0][0] < D - dt.timedelta(days=10):
                continue
            i1 = on_or_before(series, D + dt.timedelta(days=365))
            if i1 is None or series[i1][0] < D + dt.timedelta(days=355):
                continue
            p0 = series[i0][1]
            p12 = series[on_or_before(series, D - dt.timedelta(days=365))][1]
            p1m = series[on_or_before(series, D - dt.timedelta(days=30))][1]
            rets = np.diff(np.log([x[1] for x in series[i0 - 252:i0 + 1]]))
            f = bc.factors(s, D) or {}
            fv, raw = face.get(sym, (None, None))
            pb = mcap = None
            if fv and raw:
                L = max([e for e in s["np"] if e + bc.LAG <= D and s["np"][e] is not None], default=None)
                h = [x for x in raw["balanceSheet"]["headers"] if L and bc.fy_end(x) == L]
                if h:
                    cap = num(raw["balanceSheet"]["data"].get("Equity Capital", {}).get(h[0]))
                    res_ = num(raw["balanceSheet"]["data"].get("Reserves", {}).get(h[0]))
                    if cap and res_ is not None and cap + res_ > 0:
                        mcap = p0 * cap / fv
                        pb = mcap / (cap + res_)
            recs.append({"symbol": sym, "mom_12_1": (p1m / p12 - 1) * 100, "mom_1m": (p0 / p1m - 1) * 100,
                         "low_vol": -np.std(rets) * np.sqrt(252) * 100, "book_to_price": (1 / pb) if pb else None,
                         "size_small": -mcap if mcap else None, "roe": f.get("roe_current"), "roce": f.get("roce"),
                         "profit_growth": f.get("profit_cagr_3y"), "quality_v1": bc.score(f) if f else None,
                         "fwd": (series[i1][1] / p0 - 1) * 100})
        if len(recs) < 50:
            continue
        df = pd.DataFrame(recs)
        for fac in FACTORS[:-1]:
            df[fac] = pd.to_numeric(df[fac], errors="coerce")
        ranks = df[FACTORS[:-1]].rank(pct=True)
        df["combo"] = ranks.mean(axis=1)
        for fac in FACTORS:
            x = df[[fac, "fwd"]].dropna()
            if len(x) < 40:
                continue
            ic = x[fac].rank().corr(x["fwd"].rank())
            q = pd.qcut(x[fac].rank(method="first"), 5, labels=False)
            spread = x.loc[q == 4, "fwd"].mean() - x.loc[q == 0, "fwd"].mean()
            rows.append({"as_of": D.isoformat(), "factor": fac, "n": len(x), "ic": ic, "spread": spread})
    res = pd.DataFrame(rows)
    res.to_csv(OUT, index=False)
    res["period"] = np.where(pd.to_datetime(res["as_of"]) < pd.Timestamp("2022-01-01"), "discovery_2017_2021", "holdout_2022_2025")
    summary = res.groupby(["factor", "period"]).agg(months=("ic", "size"), mean_ic=("ic", "mean"),
                                                     months_positive=("ic", lambda v: (v > 0).mean()),
                                                     mean_spread=("spread", "mean")).round(3)
    print(summary.to_string())
    print()
    summary.to_csv(os.path.join(ROOT, "data", "backtest", "factor_summary.csv"))


if __name__ == "__main__":
    main()
