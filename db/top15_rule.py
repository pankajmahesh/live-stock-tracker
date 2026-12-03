"""Top 15 = the stocks that pass all three approved gates, ranked by 12-month momentum (skipping the last month).
Read-only on the DB.

Gates (hpe_v1, monthly): A median 5-year year-end P/E below today's P/E; B profit up 3 years running; C ROCE up over 3 years.
A stock is listed only if it passes all three. If more than 15 pass, the top 15 by momentum are shown.
The ranking is pure code on stored data.
No model or AI text is involved in the ranking. The output is a snapshot file read by the Top 15 tab, together with
the rule's back-test record. The record is shown next to the list, because the rule is not validated: its net
excess return has not cleared a significance threshold.

Usage:
    ./venv/bin/python db/top15_rule.py   # writes logs/harness/top15_latest.json
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402
from dbconfig import TARGET  # noqa: E402
from hpe_backtest import load_annual  # noqa: E402
from candidate_rules_backtest import COST_PER_REPLACEMENT, month_features  # noqa: E402

RULE_ID = "approved_screen_top15_v1"
TOP_N = 15
LOG_DIR = ROOT / "logs" / "harness"


def latest_track_record():
    files = sorted(LOG_DIR.glob("candidate_rules_*.json"))
    if not files:
        return None
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    return {"source_file": str(files[-1]), "cost_per_replacement_pct": data["cost_per_replacement"] * 100,
            "summary": data.get("summary", {}).get("approved_screen")}


def run():
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        by_sid = load_annual(cur)
        feats = month_features(cur, by_sid, today, need_fwd=False)
        if len(feats) < 50:
            raise SystemExit(f"only {len(feats)} stocks have data for {today}; not writing a list")
        passers = [s for s, f in feats.items() if f["gate_a"] and f["gate_b"] and f["gate_c"]]
        picks = sorted(passers, key=lambda s: feats[s]["momentum"], reverse=True)[:TOP_N]
        cur.execute("""SELECT s.id, s.symbol, s.company_name, r.stock_pe, r.current_price
                       FROM securities s
                       LEFT JOIN LATERAL (SELECT stock_pe, current_price FROM screener_top_ratios
                                          WHERE security_id = s.id ORDER BY as_of_date DESC LIMIT 1) r ON true
                       WHERE s.id = ANY(%s)""", (picks,))
        info = {sid: (sym, name, pe, px) for sid, sym, name, pe, px in cur.fetchall()}
    stocks = []
    for rank, sid in enumerate(picks, 1):
        sym, name, pe, px = info.get(sid, (None, None, None, None))
        f = feats[sid]
        stocks.append({
            "rank": rank, "symbol": sym, "company_name": name,
            "momentum_12_1_pct": round(f["momentum"] * 100, 1),
            "profit_growth_latest_pct": round(f["growth"] * 100, 1),
            "roce_latest_pct": round(f["roce"], 1),
            "pe_now": None if pe is None else float(pe),
            "price_screener": None if px is None else float(px),
        })
    out = {"rule_id": RULE_ID, "as_of": today.isoformat(), "universe_checked": len(feats),
           "status": "not validated", "track_record": latest_track_record(), "stocks": stocks}
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "top15_latest.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = run()
    print(f"{RULE_ID} as of {res['as_of']}: {len(res['stocks'])} stocks from {res['universe_checked']} checked")
    for s in res["stocks"]:
        print(f"  {s['rank']:>2} {s['symbol']:<12} momentum {s['momentum_12_1_pct']:>7}%  growth {s['profit_growth_latest_pct']:>8}%  ROCE {s['roce_latest_pct']:>6}%  P/E {s['pe_now']}")
