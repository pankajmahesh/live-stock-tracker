"""
P1: Analysis Blueprint
Stock analysis, agent execution, and research endpoints.

Endpoints:
  - GET /api/stock/{symbol}/analysis — Cached stock analysis
  - GET /api/portfolio/analysis — Portfolio analysis summary
  - POST /api/agents/run/{symbol} — Run agents for symbol
  - POST /api/price-agent/sync-all — Sync all prices
  - GET /api/price-agent/sync/{symbol} — Sync single price
"""

import datetime
import logging
from fastapi import APIRouter, HTTPException
from typing import Dict, Any

logger = logging.getLogger(__name__)

analysis_bp = APIRouter(prefix="/api", tags=["analysis"])


def get_portfolio_map():
    """Get portfolio configuration."""
    try:
        from portfolio_map import PORTFOLIO
        return PORTFOLIO
    except Exception:
        return {}


def get_stocks_master(symbol: str = None):
    """Get stocks master data from database."""
    try:
        from pg_stocks import get_stocks_master as _get_stocks_master
        return _get_stocks_master(symbol)
    except Exception as e:
        logger.error(f"Failed to get stocks master: {e}")
        return {"ok": False, "error": str(e)}


@analysis_bp.get("/stock/{symbol}/analysis")
async def get_stock_analysis(symbol: str):
    """Get cached stock analysis from DB (updated every 15 min by agents)."""
    symbol = symbol.upper()
    portfolio = get_portfolio_map()

    if symbol not in portfolio:
        raise HTTPException(404, f"Unknown symbol: {symbol}")

    stock = get_stocks_master(symbol)
    if isinstance(stock, dict) and "error" not in stock:
        return {
            "symbol": symbol,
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
    else:
        raise HTTPException(404, f"No analysis for {symbol} yet (agents haven't analyzed it)")


@analysis_bp.get("/portfolio/analysis")
async def get_portfolio_analysis():
    """Get portfolio analysis from DB cache (updated every 15 min by agents)."""
    portfolio = get_portfolio_map()
    all_stocks = get_stocks_master()

    if not all_stocks.get("ok") or not all_stocks.get("stocks"):
        return {
            "asOf": datetime.datetime.now().isoformat(),
            "convictionSlots": [],
            "legacyHoldings": [],
            "aggregatedMetrics": {
                "totalStocks": 0,
                "avgGain": 0,
                "avgConfidence": 0,
                "bullishCount": 0
            },
            "source": "db_cache",
            "note": "Waiting for agents to populate data (every 15 min)"
        }

    stocks = all_stocks.get("stocks", [])

    # Separate conviction slots vs legacy
    conviction_slots = [s for s in stocks if portfolio.get(s["symbol"], {}).get("slot")]
    legacy = [s for s in stocks if not portfolio.get(s["symbol"], {}).get("slot")]

    # Sort conviction by confidence (highest first)
    conviction_slots.sort(key=lambda x: x.get("confidence_score", 0), reverse=True)

    # Compute aggregated metrics from cached data
    avg_confidence = (sum(s.get("confidence_score", 0) for s in stocks) / len(stocks)) if stocks else 0
    bullish_count = len([s for s in stocks if s.get("trend") == "uptrend"])
    avg_day_change = (sum(s.get("day_change", 0) for s in stocks) / len(stocks)) if stocks else 0

    return {
        "asOf": datetime.datetime.now().isoformat(),
        "convictionSlots": conviction_slots,
        "legacyHoldings": legacy,
        "aggregatedMetrics": {
            "totalStocks": len(stocks),
            "avgConfidence": round(avg_confidence * 100, 1),
            "avgDayChange": round(avg_day_change, 2),
            "bullishCount": bullish_count,
            "bearishCount": len(stocks) - bullish_count
        },
        "source": "db_cache",
        "refreshInterval": "15 minutes (by agents)"
    }


@analysis_bp.post("/agents/run/{symbol}")
async def run_agents_for_symbol(symbol: str):
    """Run agents manually for a single symbol."""
    symbol = symbol.upper()
    portfolio = get_portfolio_map()

    if symbol not in portfolio:
        raise HTTPException(404, f"Unknown symbol: {symbol}")

    try:
        from agent_manager import AgentManager
        import uuid

        meta = portfolio[symbol]
        manager = AgentManager(
            symbol=symbol,
            yahoo_ticker=meta.get("yahoo", f"{symbol}.NS"),
            company_name=meta.get("name", symbol)
        )

        cycle_id = str(uuid.uuid4())
        status = await manager.run_workflow(cycle_id)

        return {
            "symbol": symbol,
            "cycle_id": cycle_id,
            "status": status.get("workflow_status"),
            "result": status,
            "asOf": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to run agents for {symbol}: {e}")
        return {
            "symbol": symbol,
            "status": "error",
            "error": str(e),
            "asOf": datetime.datetime.now().isoformat()
        }


@analysis_bp.post("/price-agent/sync-all")
async def sync_all_prices():
    """Manually sync prices for all portfolio stocks."""
    try:
        from agent_manager import AgentManager
        from agent_manager import run_workflow_for_portfolio
        import uuid

        portfolio = get_portfolio_map()
        cycle_id = str(uuid.uuid4())

        # Run full portfolio workflow
        result = await run_workflow_for_portfolio(portfolio, cycle_id)

        return {
            "status": "ok",
            "cycle_id": cycle_id,
            "result": result,
            "asOf": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to sync all prices: {e}")
        return {
            "status": "error",
            "error": str(e),
            "asOf": datetime.datetime.now().isoformat()
        }


@analysis_bp.get("/price-agent/sync/{symbol}")
async def sync_price_for_symbol(symbol: str):
    """Manually sync price for single symbol."""
    symbol = symbol.upper()
    portfolio = get_portfolio_map()

    if symbol not in portfolio:
        raise HTTPException(404, f"Unknown symbol: {symbol}")

    try:
        from agent_manager import AgentManager
        import uuid

        meta = portfolio[symbol]
        manager = AgentManager(
            symbol=symbol,
            yahoo_ticker=meta.get("yahoo", f"{symbol}.NS"),
            company_name=meta.get("name", symbol)
        )

        cycle_id = str(uuid.uuid4())

        # Run Agent 1 only (price fetch)
        price_data = await manager.agent1.run()

        if "error" in price_data:
            return {
                "symbol": symbol,
                "status": "error",
                "error": price_data.get("error"),
                "asOf": datetime.datetime.now().isoformat()
            }

        return {
            "symbol": symbol,
            "status": "ok",
            "price": price_data.get("price"),
            "dayChange": price_data.get("dayChange"),
            "source": price_data.get("source"),
            "asOf": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to sync price for {symbol}: {e}")
        return {
            "symbol": symbol,
            "status": "error",
            "error": str(e),
            "asOf": datetime.datetime.now().isoformat()
        }
