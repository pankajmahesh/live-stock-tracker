"""Top 15 rule v2: fundamentals gates AND a bullish technical read, ranked by 12-month momentum.

RULE_ID = "approved_screen_bullish_v1". A new frozen rule. The earlier rule (approved_screen_top15_v1)
keeps its own record in logs/harness/ and its forward log is not changed.

A stock qualifies only if it passes all three gates (A, B, C, as in db/top15_rule.py) AND its technical
bias from assets/technical_api.py is bullish (score 2 or more out of 3). Ranking: 12-month momentum
skipping the last month. Top 15.

Technical reads are withheld (counted as insufficient_data) when:
- fewer than MIN_ROWS daily closes exist up to the date,
- the last close is more than MAX_STALE_DAYS older than the date (suspended or delisted),
- any one-day close move in the window exceeds JUMP_LIMIT (usually a split, bonus or demerger, since
  prices are not adjusted).

Back-test: equal-weight mean returns. A pick with no price within MAX_STALE_DAYS after the month-end
counts as a total loss (-100%). The universe for the excess return is every stock with fundamentals
at that month, including those that later stop trading. Months with fewer than MIN_PORTFOLIO
qualifiers are counted as skipped, not as zero returns.

Usage:
    ./venv/bin/python db/bullish_top15_rule.py            # today's list, writes logs/harness/top15_bullish_latest.json
    ./venv/bin/python db/bullish_top15_rule.py backtest   # monthly back-test, writes logs/harness/bullish_rule_backtest_*.json

Code only. No model or AI text is involved.
"""
import bisect
import datetime as dt
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "assets"))

import psycopg  # noqa: E402
from dbconfig import TARGET  # noqa: E402
from hpe_backtest import load_annual  # noqa: E402
from candidate_rules_backtest import (  # noqa: E402
    COST_PER_REPLACEMENT, MIN_PORTFOLIO, month_features, START_YEAR, END_YEAR,
)
from technical_api import analyse  # noqa: E402

RULE_ID = "approved_screen_bullish_v1"
TOP_N = 15
LOG_DIR = ROOT / "logs" / "harness"
BULLISH_SCORE = 2
WINDOW = 320
MIN_ROWS = 200          # the 200-day average needs 200 closes; shorter histories would score on fewer indicators
MAX_STALE_DAYS = 7
JUMP_LIMIT = 0.40       # one-day close move above this is treated as a corporate action, not a trade
FWD_DAYS = 31


def load_prices(cur, since: dt.date | None = None):
    """All daily rows per security, ascending: (date, open, high, low, close, volume).

    Prices are split-adjusted: every row before a split_like corporate action (db/detect_corporate_actions.py)
    is multiplied by that action's factor (1/n for splits, m for consolidations), and volume by the inverse.
    Rows flagged data_error (isolated bad prints) are left out. Unexplained moves stay as they are; bias_as_of
    and fwd_return still withhold them."""
    actions = {}
    bad_days = {}
    # Older/restored databases can legitimately predate this optional table.
    # In that case keep raw prices rather than failing to generate the list.
    cur.execute("SELECT to_regclass('public.corporate_actions')")
    if cur.fetchone()[0] is not None:
        cur.execute("""SELECT security_id, ex_date, factor FROM corporate_actions
                       WHERE kind IN ('split_like', 'verified_split') AND factor IS NOT NULL
                       ORDER BY security_id, ex_date""")
        for sid, ex, f in cur.fetchall():
            actions.setdefault(sid, []).append((ex, float(f)))
        cur.execute("SELECT security_id, ex_date FROM corporate_actions WHERE kind = 'data_error'")
        for sid, d in cur.fetchall():
            bad_days.setdefault(sid, set()).add(d)
    sql = """SELECT security_id, trade_date, open_price, high_price, low_price, close_price, volume
             FROM prices_daily WHERE close_price IS NOT NULL"""
    params = ()
    if since is not None:
        sql += " AND trade_date >= %s"
        params = (since,)
    cur.execute(sql + " ORDER BY security_id, trade_date", params)
    by_sid = {}
    for sid, d, o, h, l, c, v in cur.fetchall():
        if d in bad_days.get(sid, ()):   # bad print found by db/detect_corporate_actions.py: leave the row out
            continue
        by_sid.setdefault(sid, []).append((d, o, h, l, c, v))
    for sid, rows in by_sid.items():
        acts = actions.get(sid)
        if not acts:
            continue
        adj = []
        for d, o, h, l, c, v in rows:
            factor = 1.0      # price multiplier: 1/n for every split after this date
            vol_mult = 1.0    # volume multiplier: n for every split after this date (more shares traded)
            for ex, f in acts:
                if d < ex:
                    factor *= f
                    vol_mult /= f
            if factor == 1.0:
                adj.append((d, o, h, l, c, v))
                continue
            scale = lambda x: None if x is None else float(x) * factor
            adj.append((d, scale(o), scale(h), scale(l), scale(c),
                        None if v is None else float(v) * vol_mult))
        by_sid[sid] = adj
    return by_sid


def bias_as_of(rows, t):
    """Technical bias from rows dated on or before t. None when the read is not reliable (see module doc)."""
    if not rows:
        return None
    dates = [r[0] for r in rows]
    end = bisect.bisect_right(dates, t)
    if end == 0 or (t - dates[end - 1]).days > MAX_STALE_DAYS:
        return None
    window = rows[max(0, end - WINDOW):end]
    if len(window) < MIN_ROWS:
        return None
    closes = [float(r[4]) for r in window]
    for a, b in zip(closes[:-1], closes[1:]):
        if a > 0 and abs(b / a - 1) > JUMP_LIMIT:
            return None
    return analyse(window, None)["score"]


def fwd_return(rows, t):
    """Return from the close on or before t to the close on or before t + FWD_DAYS. -1.0 if the stock has stopped trading."""
    if not rows:
        return None
    dates = [r[0] for r in rows]
    i0 = bisect.bisect_right(dates, t) - 1
    if i0 < 0 or (t - dates[i0]).days > MAX_STALE_DAYS:
        return None
    t_fwd = t + dt.timedelta(days=FWD_DAYS)
    i1 = bisect.bisect_right(dates, t_fwd) - 1
    if i1 <= i0 or (t_fwd - dates[i1]).days > MAX_STALE_DAYS:
        return -1.0
    # A corporate action inside the window (split, bonus, demerger) makes the raw price ratio wrong.
    # Withhold the stock for this month instead of booking a fake loss or gain.
    for k in range(i0 + 1, i1 + 1):
        a, b = float(rows[k - 1][4]), float(rows[k][4])
        if a > 0 and abs(b / a - 1) > JUMP_LIMIT:
            return None
    return float(rows[i1][4]) / float(rows[i0][4]) - 1


def qualifies(feats_row, score):
    return bool(feats_row["gate_a"] and feats_row["gate_b"] and feats_row["gate_c"]
                and score is not None and score >= BULLISH_SCORE)


def run_live():
    requested_date = dt.date.today()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        # Daily-close data is not present before market close, on weekends, or
        # on holidays. Use the latest available trading date rather than fail.
        cur.execute("SELECT MAX(trade_date) FROM prices_daily")
        latest_close = cur.fetchone()[0]
        if latest_close is None:
            raise SystemExit("no daily-close data is available; not writing a list")
        today = min(requested_date, latest_close)
        by_sid = load_annual(cur)
        cur.execute("SELECT id FROM securities WHERE COALESCE(is_active, true)")
        active = {r[0] for r in cur.fetchall()}
        feats = {s: f for s, f in month_features(cur, by_sid, today, need_fwd=False).items() if s in active}
        if len(feats) < 50:
            raise SystemExit(f"only {len(feats)} active stocks have data for {today}; not writing a list")
        # Live scoring needs one-year momentum plus the 200-day technical
        # window. Limiting this read prevents a small production instance
        # from loading its entire historical archive into memory.
        prices = load_prices(cur, since=today - dt.timedelta(days=500))
        scores = {sid: bias_as_of(prices.get(sid, []), today) for sid in active}
        passers = [s for s, f in feats.items() if qualifies(f, scores.get(s))]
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
            "technical_score": scores.get(sid),
            "pe_now": None if pe is None else float(pe),
            "price_screener": None if px is None else float(px),
        })
    # counts cover every active stock, scored the same way as the qualification
    counts = {"bullish": 0, "bearish": 0, "neutral": 0, "insufficient_data": 0}
    for sid in active:
        s = scores.get(sid)
        if s is None:
            counts["insufficient_data"] += 1
        elif s >= BULLISH_SCORE:
            counts["bullish"] += 1
        elif s <= -BULLISH_SCORE:
            counts["bearish"] += 1
        else:
            counts["neutral"] += 1
    out = {"rule_id": RULE_ID, "as_of": today.isoformat(), "universe_checked": len(feats),
           "passed_fundamentals": sum(1 for f in feats.values() if f["gate_a"] and f["gate_b"] and f["gate_c"]),
           "qualified": len(passers), "technical_counts": counts,
           "status": "not validated", "stocks": stocks}
    out["track_record"] = latest_track_record()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "top15_bullish_latest.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def latest_track_record():
    files = sorted(LOG_DIR.glob("bullish_rule_backtest_*.json"))
    if not files:
        return None
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    return {"source_file": str(files[-1]), "cost_per_replacement_pct": data["cost_per_replacement"] * 100,
            "summary": data.get("summary")}


def run_backtest():
    out = {"rule_id": RULE_ID, "cost_per_replacement": COST_PER_REPLACEMENT, "months": []}
    prev = set()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        by_sid = load_annual(cur)
        prices = load_prices(cur)
        for y in range(START_YEAR, END_YEAR + 1):
            for m in range(1, 13):
                t = dt.date(y, m, 1)
                feats = month_features(cur, by_sid, t, need_fwd=False)
                if len(feats) < 50:
                    prev = set()
                    out["months"].append({"date": t.isoformat(), "status": "too few stocks"})
                    continue
                fwd = {s: fwd_return(prices.get(s, []), t) for s in feats}
                fwd = {s: v for s, v in fwd.items() if v is not None}
                uni_mean = statistics.mean(fwd.values()) if fwd else None
                scores = {sid: bias_as_of(prices.get(sid, []), t) for sid in feats}
                passers = [s for s, f in feats.items() if qualifies(f, scores[s])]
                picks = sorted(passers, key=lambda s: feats[s]["momentum"], reverse=True)[:TOP_N]
                row = {"date": t.isoformat(), "universe": len(feats), "qualified": len(passers)}
                if len(picks) < MIN_PORTFOLIO or uni_mean is None or any(s not in fwd for s in picks):
                    row["status"] = "skipped (fewer than %d qualifiers)" % MIN_PORTFOLIO if len(picks) < MIN_PORTFOLIO else "skipped (no outcome)"
                    prev = set()
                else:
                    cur_set = set(picks)
                    turnover = 1 - len(cur_set & prev) / len(cur_set) if prev else 1.0
                    prev = cur_set
                    gross_ex = statistics.mean(fwd[s] for s in picks) - uni_mean
                    net_ex = gross_ex - turnover * COST_PER_REPLACEMENT
                    row["status"] = "scored"
                    row["rule"] = {"n": len(picks), "turnover_pct": round(turnover * 100, 1),
                                   "gross_excess_pct": round(gross_ex * 100, 2),
                                   "net_excess_pct": round(net_ex * 100, 2),
                                   "beats_universe_net": net_ex > 0}
                out["months"].append(row)
    rows = [m["rule"] for m in out["months"] if m.get("rule")]
    skipped = sum(1 for m in out["months"] if str(m.get("status", "")).startswith("skipped"))
    out["months_total"] = len(out["months"])
    out["months_skipped"] = skipped
    if len(rows) >= 2:
        ex = [r["net_excess_pct"] for r in rows]
        sd = statistics.stdev(ex)
        out["summary"] = {
            "months_scored": len(rows),
            "months_skipped": skipped,
            "avg_net_excess_pct": round(statistics.mean(ex), 2),
            "t_stat_naive": round(statistics.mean(ex) / (sd / math.sqrt(len(ex))), 2) if sd > 0 else None,
            "months_beating_universe_pct": round(sum(r["beats_universe_net"] for r in rows) / len(rows) * 100, 1),
            "avg_turnover_pct": round(statistics.mean(r["turnover_pct"] for r in rows), 1),
            "note": ("Equal-weight mean returns. Missing future prices count as -100%. Stocks that stop trading "
                     "are kept in the universe. t-stat ignores overlap between 31-day windows, so it is optimistic. "
                     "Prices are split-adjusted for 1/n splits and bonuses (db/detect_corporate_actions.py). Any other "
                     "one-day move above 40% inside the entry or forward window withholds the stock for that month."),
        }
    stamp = dt.date.today().strftime("%Y%m%d")
    path = LOG_DIR / f"bullish_rule_backtest_{stamp}.json"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out, path


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        res, path = run_backtest()
        print(json.dumps(res.get("summary", {"note": "too few scored months"}), indent=2))
        print(f"report: {path}")
    else:
        res = run_live()
        print(f"{RULE_ID} as of {res['as_of']}: {len(res['stocks'])} stocks; "
              f"technical bullish {res['technical_counts']['bullish']}, bearish {res['technical_counts']['bearish']}, "
              f"neutral {res['technical_counts']['neutral']}, insufficient {res['technical_counts']['insufficient_data']}")
        for s in res["stocks"]:
            print(f"  {s['rank']:>2} {str(s['symbol']):<12} tech {s['technical_score']:+d}  momentum {s['momentum_12_1_pct']}%")
