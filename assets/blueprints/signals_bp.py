"""
P1: Signals Blueprint
Conviction scores, alerts, entry targets, and watchlist management.

Endpoints:
  - GET /api/conviction/history/{symbol} — Conviction score history
  - GET /api/alerts/recent — Recent alerts
  - GET /api/entry-targets/{symbol} — Entry targets for stock
  - POST /api/daily-digest — Generate daily digest
"""

import datetime
import logging
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

signals_bp = APIRouter(prefix="/api", tags=["signals"])


def get_conviction_trend(symbol: str, hours: int = 24):
    """Get conviction trend for symbol."""
    try:
        from pg_signals import get_conviction_trend
        return get_conviction_trend(symbol, hours)
    except Exception as e:
        logger.error(f"Failed to get conviction trend: {e}")
        return {"ok": False, "error": str(e)}


def get_recent_alerts(limit: int = 10):
    """Get recent alerts from database."""
    try:
        from pg_signals import get_recent_alerts as _recent_alerts
        return _recent_alerts(None, limit)
    except Exception as e:
        logger.error(f"Failed to get recent alerts: {e}")
        return {"ok": False, "error": str(e)}


def get_entry_targets(symbol: str):
    """Get entry targets for symbol."""
    try:
        from pg_signals import get_entry_targets
        return get_entry_targets(symbol)
    except Exception as e:
        logger.error(f"Failed to get entry targets: {e}")
        return {"ok": False, "error": str(e)}


@signals_bp.get("/conviction/history/{symbol}")
def get_conviction_history(symbol: str, hours: int = 24):
    """Get conviction score history for symbol."""
    symbol = symbol.upper()

    trend = get_conviction_trend(symbol, hours)
    if not trend.get("ok"):
        raise HTTPException(404, f"No conviction data for {symbol}")

    return {
        "symbol": symbol,
        "period_hours": hours,
        "history": trend.get("history", []),
        "current": trend.get("current"),
        "average": trend.get("average"),
        "trend": trend.get("trend"),  # uptrend, downtrend, sideways
        "asOf": datetime.datetime.now().isoformat()
    }


@signals_bp.get("/alerts/recent")
def get_recent_alerts_endpoint(limit: int = 10):
    """Get recent alerts."""
    alerts = get_recent_alerts(limit)

    if not alerts.get("ok"):
        return {
            "status": "error",
            "error": alerts.get("error"),
            "alerts": []
        }

    return {
        "status": "ok",
        "count": len(alerts.get("alerts", [])),
        "alerts": alerts.get("alerts", []),
        "asOf": datetime.datetime.now().isoformat()
    }


@signals_bp.get("/entry-targets/{symbol}")
def get_entry_targets_endpoint(symbol: str):
    """Get entry targets for symbol."""
    symbol = symbol.upper()

    targets = get_entry_targets(symbol)
    if not targets.get("ok"):
        raise HTTPException(404, f"No entry targets for {symbol}")

    return {
        "symbol": symbol,
        "entry": targets.get("entry"),
        "target": targets.get("target"),
        "stopLoss": targets.get("stop_loss"),
        "confidence": targets.get("confidence"),
        "reasoning": targets.get("reasoning"),
        "asOf": datetime.datetime.now().isoformat()
    }


@signals_bp.post("/daily-digest")
def generate_daily_digest():
    """Generate daily digest of top signals."""
    try:
        from pg_signals import get_top_conviction_stocks, get_recent_alerts

        # Get top 10 stocks by conviction
        top_stocks = get_top_conviction_stocks(limit=10)

        # Get top 5 alerts
        top_alerts = get_recent_alerts(limit=5)

        # Generate summary
        avg_conviction = 0
        if top_stocks.get("ok"):
            scores = [s.get("conviction_score", 0) for s in top_stocks.get("stocks", [])]
            avg_conviction = sum(scores) / len(scores) if scores else 0

        return {
            "status": "ok",
            "digest": {
                "date": datetime.datetime.now().date().isoformat(),
                "summary": {
                    "top_stocks_count": len(top_stocks.get("stocks", [])),
                    "avg_conviction": round(avg_conviction * 100, 1),
                    "recent_alerts": len(top_alerts.get("alerts", []))
                },
                "top_stocks": top_stocks.get("stocks", [])[:10],
                "recent_alerts": top_alerts.get("alerts", [])[:5]
            },
            "asOf": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to generate daily digest: {e}")
        return {"status": "error", "error": str(e)}
