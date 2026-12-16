"""Published value-rule BUY list (rule value_roe_v1, see db/forward_log.py).

Every entry is a candidate, not a validated signal. The historical test showed a small tilt
(BUY calls about +2 points over the base rate, 7 of 10 years positive). Forward results will
decide whether it stays. The list is served from the latest run in signal_forward_log.
"""
import datetime

from fastapi import APIRouter, HTTPException

value_signals_bp = APIRouter(prefix="/api", tags=["signals"])

RULE_ID = "value_roe_v1"
STATUS = "candidate, unvalidated"
EVIDENCE = ("Historical test 2016-2025 (monthly, 61,805 calls): BUY calls beat the median-stock base rate "
            "by +2.1 points overall, +1.4 in 2016-2021 and +2.7 in 2022-2025; positive in 7 of 10 years. "
            "Survivorship bias and approximate share counts may overstate this. No forward results yet.")


@value_signals_bp.get("/signals/value-buy")
def value_buy_list():
    """Latest value_roe_v1 BUY list (cheap P/B and high ROE, bottom 20% of rank score)."""
    from pg import connect

    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(as_of_date) FROM signal_forward_log WHERE rule_id = %s", (RULE_ID,))
        run = cur.fetchone()[0]
        if run is None:
            raise HTTPException(404, "No value_roe_v1 run recorded yet")
        cur.execute("""
            SELECT symbol, pb_ratio, roe_pct, rank_score, price_at_call
            FROM signal_forward_log
            WHERE rule_id = %s AND as_of_date = %s AND call = 'BUY'
            ORDER BY rank_score, symbol
        """, (RULE_ID, run))
        rows = cur.fetchall()
    return {
        "rule_id": RULE_ID,
        "as_of_date": run.isoformat(),
        "status": STATUS,
        "evidence": EVIDENCE,
        "count": len(rows),
        "buy": [
            {"symbol": s, "pb_ratio": float(pb), "roe_pct": float(roe), "rank_score": float(rk),
             "price_at_call": float(px), "status": STATUS}
            for s, pb, roe, rk, px in rows
        ],
        "asOf": datetime.datetime.now().isoformat(),
    }
