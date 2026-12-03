"""
P1: Portfolio Blueprint
Portfolio data, stocks, holdings, and top conviction stocks.

Endpoints:
  - GET /api/portfolio — Full portfolio with conviction scores
  - GET /api/top15/conviction — Top 15 conviction stocks
  - GET /api/stocks/master — All stocks master data
  - GET /api/stocks/master/{symbol} — Single stock analysis
  - GET /api/prices — Current prices for all symbols
"""

import datetime
import logging
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

portfolio_bp = APIRouter(prefix="/api", tags=["portfolio"])


def get_portfolio_map():
    """Get portfolio configuration."""
    try:
        from portfolio_map import PORTFOLIO
        return PORTFOLIO
    except Exception as e:
        logger.error(f"Failed to load PORTFOLIO: {e}")
        return {}


def get_stocks_master(symbol: str = None):
    """Get stocks master data from database."""
    try:
        from pg_stocks import get_stocks_master as _get_stocks_master
        return _get_stocks_master(symbol)
    except Exception as e:
        logger.error(f"Failed to get stocks master: {e}")
        return {"ok": False, "error": str(e)}


@portfolio_bp.get("/portfolio")
def get_portfolio():
    """Get portfolio from DB cache (conviction + legacy holdings)."""
    portfolio = get_portfolio_map()
    stocks = get_stocks_master()

    if not stocks.get("ok"):
        return {
            "asOf": datetime.datetime.now().isoformat(),
            "holdings": [],
            "source": "db_cache"
        }

    out = []
    for s in stocks.get("stocks", []):
        meta = portfolio.get(s["symbol"], {})
        out.append({
            "symbol": s["symbol"],
            "name": meta.get("name", s["symbol"]),
            "slot": meta.get("slot"),
            "qty": meta.get("qty", 0),
            "avg": meta.get("avg", 0),
            "stop": meta.get("stop", 0),
            "latest": s["current_price"],
            "fiftyTwoWeekHigh": s["high52w"],
            "fiftyTwoWeekLow": s["low52w"],
            "trend": s["trend"],
            "confidence": s["confidence_score"]
        })

    return {
        "asOf": datetime.datetime.now().isoformat(),
        "holdings": out,
        "source": "db_cache",
        "updated_by_agents": "every 15 minutes"
    }


# DEPRECATED: Use backend.py @app.get("/api/top15/conviction") instead
# This blueprint endpoint is superseded by the main backend endpoint which uses
# core 15 conviction stocks with proper weighting
# @portfolio_bp.get("/top15/conviction")
# def get_top15_conviction():
#     """Get top 15 stocks by conviction score."""
#     DISABLED - use backend.py endpoint


@portfolio_bp.get("/stocks/master")
def get_all_stocks_master():
    """Get all stocks from master table."""
    stocks = get_stocks_master()

    if not stocks.get("ok"):
        return {"status": "error", "error": stocks.get("error")}

    return {
        "status": "ok",
        "count": len(stocks.get("stocks", [])),
        "stocks": stocks.get("stocks", []),
        "asOf": datetime.datetime.now().isoformat()
    }


@portfolio_bp.get("/stocks/master/{symbol}")
def get_stock_master(symbol: str):
    """Get single stock from master table."""
    symbol = symbol.upper()
    stock = get_stocks_master(symbol)

    if not isinstance(stock, dict) or "error" in stock:
        raise HTTPException(404, f"No data for {symbol}")

    return {
        "symbol": symbol,
        "name": stock.get("name"),
        "price": stock.get("current_price"),
        "dayChange": stock.get("day_change"),
        "trend": stock.get("trend"),
        "volatility": stock.get("volatility"),
        "confidence": stock.get("confidence_score"),
        "insight": stock.get("latest_insight"),
        "model": stock.get("ollama_model"),
        "updated_at": stock.get("updated_at"),
        "source": "db_cache"
    }


# /prices is served from PostgreSQL by backend.py (@app.get('/api/prices'))
