"""Alerts, entry targets, conviction history and top stocks from PostgreSQL, in the shapes the API already returns."""
import logging
from datetime import datetime, timedelta

import psycopg

from pg import connect

logger = logging.getLogger(__name__)


def _f(v):
    return None if v is None else float(v)


def get_recent_alerts(symbol: str = None, limit: int = 10) -> dict:
    try:
        sql = """SELECT a.id, s.symbol, a.alert_type, a.conviction_score, a.threshold, a.message,
                        a.telegram_sent, a.created_at
                 FROM alerts a LEFT JOIN securities s ON s.id = a.security_id"""
        params = []
        if symbol:
            sql += " WHERE s.symbol = %s"
            params.append(symbol)
        sql += " ORDER BY a.created_at DESC LIMIT %s"
        params.append(limit)
        with connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            alerts = [{"id": r[0], "symbol": r[1], "alert_type": r[2], "conviction_score": _f(r[3]),
                       "threshold": _f(r[4]), "message": r[5], "telegram_sent": bool(r[6]),
                       "timestamp": r[7].isoformat() if r[7] else None} for r in cur.fetchall()]
        return {"ok": True, "alerts": alerts}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_entry_targets(symbol: str) -> dict:
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT t.entry_price, t.target_price, t.stop_loss, t.conviction_score, t.computed_at
                           FROM entry_targets t JOIN securities s ON s.id = t.security_id
                           WHERE s.symbol = %s ORDER BY t.computed_at DESC LIMIT 1""", (symbol,))
            row = cur.fetchone()
        if not row:
            return {"ok": False, "error": "No targets"}
        return {"ok": True, "target": {"entry_price": _f(row[0]), "target_price": _f(row[1]),
                                       "stop_loss": _f(row[2]), "conviction_score": _f(row[3]),
                                       "timestamp": row[4].isoformat() if row[4] else None}}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_conviction_trend(symbol: str, days: int = 7) -> dict:
    try:
        cutoff = datetime.now() - timedelta(days=days)
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT h.conviction_score, h.technical_score, h.screening_score, h.dcf_score,
                                  h.quality_score, h.trend, h.recorded_at
                           FROM conviction_history h JOIN securities s ON s.id = h.security_id
                           WHERE s.symbol = %s AND h.recorded_at > %s ORDER BY h.recorded_at ASC""",
                        (symbol, cutoff))
            rows = [{"conviction_score": _f(r[0]), "technical_score": _f(r[1]), "screening_score": _f(r[2]),
                     "dcf_score": _f(r[3]), "quality_score": _f(r[4]), "trend": r[5],
                     "timestamp": r[6].isoformat() if r[6] else None} for r in cur.fetchall()]
        if not rows:
            return {"ok": False, "error": "No history"}
        change = rows[-1]["conviction_score"] - rows[0]["conviction_score"]
        return {"ok": True, "symbol": symbol, "history": rows,
                "current_conviction": rows[-1]["conviction_score"], "change": change,
                "trend": "📈 Up" if change > 0 else "📉 Down"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_top_conviction_stocks(limit: int = 15) -> dict:
    """Top stocks by the current quality_rules_v2 score (same ranking as /api/top15/conviction)."""
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT s.symbol, s.company_name, q.price, f.day_change_pct, r.high_52w, r.low_52w,
                                  qs.score, qs.computed_at
                           FROM quality_scores qs
                           JOIN securities s ON s.id = qs.security_id
                           LEFT JOIN stock_final f ON f.security_id = s.id
                           LEFT JOIN LATERAL (SELECT price FROM price_quotes pq WHERE pq.security_id = s.id
                                              AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
                           LEFT JOIN price_ranges_52w r ON r.security_id = s.id
                           WHERE qs.model_version = 'quality_rules_v2' AND qs.status = 'scored'
                           ORDER BY qs.score DESC, s.symbol LIMIT %s""", (limit,))
            stocks = [{"symbol": r[0], "company_name": r[1], "current_price": _f(r[2]), "day_change": _f(r[3]),
                       "high52w": _f(r[4]), "low52w": _f(r[5]), "conviction_score": _f(r[6]),
                       "updated_at": r[7].isoformat() if r[7] else None} for r in cur.fetchall()]
        return {"ok": True, "stocks": stocks, "count": len(stocks),
                "source": "quality_rules_v2 (PostgreSQL)"}
    except Exception as e:
        return {"ok": False, "error": str(e), "stocks": []}


def get_workflow_health_summary() -> dict:
    """Latest workflow cycle counts, and symbols on a failure streak (workflow_health)."""
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT cycle_id, COUNT(*) AS total,
                                  COUNT(*) FILTER (WHERE status = 'success') AS success,
                                  COUNT(*) FILTER (WHERE status = 'error') AS failed
                           FROM workflow_health
                           WHERE cycle_id = (SELECT cycle_id FROM workflow_health ORDER BY recorded_at DESC LIMIT 1)
                           GROUP BY cycle_id""")
            row = cur.fetchone()
            cur.execute("""SELECT s.symbol, w.status, w.consecutive_failures, w.error, w.recorded_at
                           FROM workflow_health w LEFT JOIN securities s ON s.id = w.security_id
                           WHERE w.consecutive_failures >= 2
                           ORDER BY w.consecutive_failures DESC, w.recorded_at DESC""")
            streaks = [{"symbol": r[0], "status": r[1], "consecutive_failures": r[2], "error": r[3],
                        "timestamp": r[4].isoformat() if r[4] else None} for r in cur.fetchall()]
        cycle = {"cycle_id": row[0], "total": row[1], "success": row[2], "failed": row[3]} if row else {}
        return {"ok": True, "latest_cycle": cycle, "symbols_on_failure_streak": streaks}
    except psycopg.errors.UndefinedTable:
        # workflow_health was retired with the legacy workflow tables.  The
        # current scheduler has its own live job state, so this is not a
        # backend-health failure.
        return {"ok": True, "available": False, "latest_cycle": {},
                "symbols_on_failure_streak": [], "message": "Legacy workflow history is not enabled"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
