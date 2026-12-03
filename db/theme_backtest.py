"""Each theme vs the rest of the universe: average 12-month return from each 1 January, 2018 to 2025.
Theme membership is today's (stock_themes), so results carry survivorship bias toward names that did well."""
import datetime as dt
import os
import sys

import numpy as np
import pandas as pd
import psycopg

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "db"))
from pit_ollama_backtest import load_prices, on_or_before  # noqa: E402
import backtest_conviction as bc  # noqa: E402

with psycopg.connect(bc.TARGET) as conn, conn.cursor() as cur:
    cur.execute("SELECT s.symbol, t.theme FROM stock_themes t JOIN securities s ON s.id=t.security_id")
    themes = {}
    for sym, th in cur.fetchall():
        themes.setdefault(sym, set()).add(th)
px = load_prices()
rows = []
for y in range(2018, 2026):
    D = dt.date(y, 1, 1)
    for sym, series in px.items():
        i0 = on_or_before(series, D)
        i1 = on_or_before(series, D + dt.timedelta(days=365))
        if i0 is None or i1 is None or series[i0][0] < D - dt.timedelta(days=10) or series[i1][0] < D + dt.timedelta(days=355):
            continue
        ret = (series[i1][1] / series[i0][1] - 1) * 100
        for th in (themes.get(sym) or {"REST"}):
            rows.append({"year": y, "group": th, "ret": ret})
        if sym not in themes:
            rows.append({"year": y, "group": "REST_ALL", "ret": ret})
df = pd.DataFrame(rows)
rest = df[df.group == "REST_ALL"].groupby("year")["ret"].mean().rename("rest_mean")
rest_n = df[df.group == "REST_ALL"].groupby("year")["ret"].size().rename("rest_n")
tm = df[~df.group.isin(["REST", "REST_ALL"])].groupby(["year", "group"])["ret"].agg(["mean", "size"]).reset_index()
tm = tm.merge(rest, on="year").merge(rest_n, on="year")
tm["excess"] = tm["mean"] - tm["rest_mean"]
pv = tm.pivot(index="group", columns="year", values="excess").round(1)
print("Excess 12-month return vs rest of universe (percentage points), by start year (1 Jan)")
print(pv.to_string())
print()
print("Average excess across years, and years beating the rest:")
for g, sub in tm.groupby("group"):
    print(f"  {g:24s} n_years {len(sub)}  avg excess {sub['excess'].mean():+6.1f}  years positive {int((sub['excess']>0).sum())}/{len(sub)}  min stocks {int(sub['size'].min())}")
print()
print("Rest of universe avg 12m return by year:", rest.round(1).to_dict())
