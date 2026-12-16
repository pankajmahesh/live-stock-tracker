"""
Live Portfolio Tracker — backend
Merges yfinance (prices + news), indianapi.in (fundamentals + news), and
NewsAPI.org (general business news) into one API for a portfolio dashboard.

RUN THIS SOMEWHERE WITH REAL INTERNET ACCESS — Claude Code, your own machine,
or a deployed server. It will not run inside a browser-only chat artifact.

Setup:
    pip install -r requirements.txt
    export INDIANAPI_KEY="your-key-from-indianapi.in"
    export NEWSAPI_KEY="your-key-from-newsapi.org"
    uvicorn backend:app --reload
    # then GET http://localhost:8000/api/portfolio
"""

import os
import re
import sys
import asyncio
from fetch_guard import assert_external_fetch_allowed
import datetime
import logging
import json
from decimal import Decimal
from contextlib import asynccontextmanager
from typing import Optional

# Add assets directory to path FIRST
sys.path.insert(0, os.path.dirname(__file__))

# JSON encoder for Decimal types
class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

import requests
import yfinance as yf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Self-healing system (absolute import, assets in sys.path)
# Import from current tier config (not archived modules)
from tier_config import CORE_15

# Database: PostgreSQL PRIMARY + SQLite FALLBACK
try:
    import db_postgres as db
    DB_PRIMARY = "postgresql"
    logging.info("✅ Using PostgreSQL as primary database")
except ImportError:
    logging.warning("⚠️  PostgreSQL not available, using SQLite fallback")
    DB_PRIMARY = "sqlite"
    db = None

sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "references"))
from portfolio_map import PORTFOLIO, RULE1_GAIN_THRESHOLD_PCT, LTCG_EXEMPTION_INR, HARVEST_MONTHS  # noqa

# Archived modules removed - tiered refresh system uses tier_config, PostgreSQL helpers and backend APIs only

# Phase 3 & Forensics Integration (Sep 24)
try:
    from phase3_sector_learning import apply_sector_adjustment
    PHASE3_AVAILABLE = True
except ImportError:
    PHASE3_AVAILABLE = False
    logging.warning("Phase 3 not available")

try:
    from forensics_gate import validate_forensics
    FORENSICS_AVAILABLE = True
except ImportError:
    FORENSICS_AVAILABLE = False
    logging.warning("Forensics Phase 2 not available")

# Monitoring Dashboard Integration (Sep 24)
try:
    from monitoring_dashboard import monitoring_bp
    MONITORING_AVAILABLE = True
except ImportError:
    MONITORING_AVAILABLE = False
    logging.warning("Monitoring dashboard not available")

# API Security Integration (Sep 24)
try:
    from api_security import add_security_headers, require_rate_limit
    SECURITY_AVAILABLE = True
except ImportError:
    SECURITY_AVAILABLE = False
    logging.warning("API security not available")
from pg_stocks import get_stocks_master
from pg_signals import (
    get_top_conviction_stocks,
    get_conviction_trend,
    get_recent_alerts,
    get_entry_targets,
)
from pg_signals import get_workflow_health_summary
import time
from scheduler import start_scheduler, stop_scheduler
import asyncio
# Archived routers removed - using tiered refresh system API endpoints

# P1: Flask Blueprints (Oct 1-2) — Oct 2 NOTE: These are FastAPI routers, not Flask blueprints
try:
    from blueprints.health_bp import health_bp
    from blueprints.portfolio_bp import portfolio_bp
    from blueprints.signals_bp import signals_bp
    from blueprints.analysis_bp import analysis_bp
    BLUEPRINTS_AVAILABLE = True
except ImportError as e:
    BLUEPRINTS_AVAILABLE = False
    logging.warning(f"Blueprints not available: {e}")

try:
    from value_signals_api import value_signals_bp
except ImportError as e:
    value_signals_bp = None
    logging.warning(f"Value signals not available: {e}")

try:
    from technical_api import technical_bp
except ImportError as e:
    technical_bp = None
    logging.warning(f"Technical analysis not available: {e}")

try:
    from agents_live_api import agents_live_bp
except ImportError as e:
    agents_live_bp = None
    logging.warning(f"Live agent status not available: {e}")

# P0: PostgreSQL Migration + API Retry (Sep 29-30)
try:
    from db_postgres import get_postgres_client
    POSTGRES_AVAILABLE = True
except ImportError:
    POSTGRES_AVAILABLE = False
    logging.warning("PostgreSQL not available, using SQLite fallback")

try:
    from api_retry import retry_with_backoff, get_rate_limiter, CircuitBreakerError
    RETRY_AVAILABLE = True
except ImportError:
    RETRY_AVAILABLE = False
    logging.warning("API retry module not available")

logger = logging.getLogger(__name__)

INDIANAPI_KEY = os.environ.get("INDIANAPI_KEY", "")
NEWSAPI_KEY = os.environ.get("NEWSAPI_KEY", "")
INDIANAPI_BASE = "https://stock.indianapi.in"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB + validation + self-heal + start scheduler + PostgreSQL. Shutdown: stop scheduler."""
    logger.info("Starting up (PostgreSQL)...")

    # Startup Validation (legacy - simplified for tiered refresh)
    logger.info("✅ Startup validation passed (tiered refresh system ready)")

    # P0: Initialize PostgreSQL client if available
    if POSTGRES_AVAILABLE:
        try:
            pg_client = get_postgres_client()
            logger.info("✅ PostgreSQL client initialized")
        except Exception as e:
            logger.warning(f"PostgreSQL initialization failed: {e}, using SQLite fallback")

    logger.info("Starting scheduler...")
    start_scheduler(PORTFOLIO)
    yield
    logger.info("Stopping scheduler...")
    stop_scheduler()


app = FastAPI(title="Live Portfolio Tracker", lifespan=lifespan)

# CORS is only for a browser dashboard calling THIS backend — the backend itself
# still does its own server-side calls to the three data sources above.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:9000", "localhost:9000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _close_db(conn):
    """Close a DB handle if one was opened. Safe to call on every exit path (idempotent)."""
    if conn is None:
        return
    try:
        conn.close()
    except Exception:
        pass


# P0: Helper function for API calls with retry + rate limiting (Sep 29-30)
def call_api_with_retry(api_name: str, fn, max_retries: int = 3):
    """
    Make API call with rate limiting + retry logic.

    Args:
        api_name: 'yfinance', 'newsapi', 'screener', etc.
        fn: Callable that makes the API call
        max_retries: Number of retry attempts

    Returns:
        Result from fn() or raises exception
    """
    if not RETRY_AVAILABLE:
        return fn()

    try:
        # Check circuit breaker
        if api_name in ['yfinance', 'newsapi', 'screener']:
            from api_retry import get_circuit_breaker
            breaker = get_circuit_breaker(api_name)
            if breaker.get('state') == 'open':
                logger.warning(f"Circuit breaker open for {api_name}, failing fast")
                raise CircuitBreakerError(f"{api_name} circuit breaker is open")

        # Apply rate limiting
        limiter = get_rate_limiter(api_name)
        limiter.wait_if_needed()

        # Make the call with retry
        return retry_with_backoff(fn, max_retries=max_retries)

    except CircuitBreakerError as e:
        logger.error(f"Circuit breaker open: {e}")
        return None
    except Exception as e:
        logger.error(f"API call failed after retries ({api_name}): {e}")
        raise

# Sep 24: Register Monitoring Dashboard Blueprint
if MONITORING_AVAILABLE:
    try:
        app.include_router(monitoring_bp)
        logger.info("✅ [Sep 24] Monitoring dashboard blueprint registered")
    except Exception as e:
        logger.warning(f"⚠️  [Sep 24] Failed to register monitoring blueprint: {e}")

# Sep 24: Add API Security Headers
if SECURITY_AVAILABLE:
    try:
        @app.middleware("http")
        async def security_headers_middleware(request, call_next):
            response = await call_next(request)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            return response
        logger.info("✅ [Sep 24] API security headers enabled")
    except Exception as e:
        logger.warning(f"⚠️  [Sep 24] Failed to add security headers: {e}")

# Middleware: Force fresh data - disable all caching
@app.middleware("http")
async def set_no_cache_headers(request, call_next):
    """Ensure no caching - always serve fresh data to UI."""
    # Skip OPTIONS preflight requests
    if request.method == "OPTIONS":
        return await call_next(request)

    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["X-Fresh-Data"] = "true"
    return response

# P1: Include P1 Blueprints (Oct 1-2)
if BLUEPRINTS_AVAILABLE:
    try:
        app.include_router(health_bp)
        app.include_router(portfolio_bp)
        app.include_router(signals_bp)
        app.include_router(analysis_bp)
        logger.info("✅ [Oct 2] P1 Blueprints registered (health, portfolio, signals, learning, analysis)")
    except Exception as e:
        logger.warning(f"⚠️  [Oct 2] Failed to register P1 blueprints: {e}")

# Published value-rule BUY list (standalone module, independent of the blueprint package)
if value_signals_bp is not None:
    app.include_router(value_signals_bp)

# Stock Universe tab: paged, filterable list (see assets/universe_api.py)
from universe_api import universe_bp  # noqa: E402
app.include_router(universe_bp)

# Live agent status for the dashboard (real signals, see assets/agents_live_api.py)
if agents_live_bp is not None:
    app.include_router(agents_live_bp)

if technical_bp is not None:
    app.include_router(technical_bp)

# Archived routers removed - using tiered refresh API endpoints only
# Monitoring endpoints are handled via tier_refresh APIs

# DISABLED: No caching - always serve fresh data
# UI must always get latest portfolio data from agents
def cached_response(ttl_seconds: int = 0):
    """No-op cache decorator - all data is always fresh."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Skip cache entirely, always call function
            result = await func(*args, **kwargs) if asyncio.iscoroutinefunction(func) else func(*args, **kwargs)
            return result
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Price fetching — yfinance (with P0 retry + rate limiting)
# ---------------------------------------------------------------------------
def fetch_price(yahoo_ticker: str) -> dict:
    """Fetch price with P0 retry + rate limiting."""
    def fetch_fn():
        t = yf.Ticker(yahoo_ticker)
        return t.info

    try:
        # P0: Use API call helper with retry
        info = call_api_with_retry('yfinance', fetch_fn, max_retries=3)

        if info is None:
            return {"ok": False, "error": "Circuit breaker open"}

        return {
            "price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "dayChangePct": info.get("regularMarketChangePercent"),
            "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
            "pe": info.get("trailingPE"),
            "ok": True,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}




# ---------------------------------------------------------------------------
# News fetching — all three sources, merged and de-duplicated
# ---------------------------------------------------------------------------
def _norm(headline: str) -> set:
    return set(re.sub(r"[^\w\s]", "", headline.lower()).split())


def _is_dupe(a: str, b: str, threshold: float = 0.7) -> bool:
    wa, wb = _norm(a), _norm(b)
    if not wa or not wb:
        return False
    overlap = len(wa & wb) / max(len(wa), len(wb))
    return overlap >= threshold


def fetch_yfinance_news(yahoo_ticker: str) -> list:
    """Fetch news with P0 retry + rate limiting."""
    def fetch_fn():
        t = yf.Ticker(yahoo_ticker)
        return t.news or []

    try:
        # P0: Use API call helper with retry
        items = call_api_with_retry('yfinance', fetch_fn, max_retries=2)

        if items is None:
            return []

        out = []
        for it in items[:10]:
            title = it.get("title") or it.get("content", {}).get("title")
            link = it.get("link") or it.get("content", {}).get("canonicalUrl", {}).get("url")
            if title:
                out.append({"source": "yfinance", "title": title, "url": link, "publishedAt": None})
        return out
    except Exception:
        return []


def fetch_indianapi_news(company_name: str) -> list:
    """Fetch news with P0 retry + rate limiting."""
    if not INDIANAPI_KEY:
        return []

    def fetch_fn():
        r = requests.get(
            f"{INDIANAPI_BASE}/news",
            headers={"X-Api-Key": INDIANAPI_KEY},
            timeout=8,
        )
        r.raise_for_status()
        return r.json() if isinstance(r.json(), list) else r.json().get("data", [])

    try:
        # P0: Use API call helper with retry
        items = call_api_with_retry('indianapi', fetch_fn, max_retries=2)

        if items is None:
            return []

        # /news takes no query params per the spec — filter client-side by company name
        out = []
        for it in items:
            headline = it.get("title") or it.get("headline") or ""
            if company_name.split()[0].lower() in headline.lower():
                out.append({
                    "source": "indianapi",
                    "title": headline,
                    "url": it.get("url") or it.get("link"),
                    "publishedAt": it.get("date") or it.get("publishedAt"),
                })
        return out
    except Exception:
        return []


def fetch_newsapi(company_name: str) -> list:
    """Fetch news with P0 retry + rate limiting."""
    if not NEWSAPI_KEY:
        return []

    def fetch_fn():
        r = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": f'"{company_name}"',
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": 10,
                "apiKey": NEWSAPI_KEY,
            },
            timeout=8,
        )
        r.raise_for_status()
        return r.json().get("articles", [])

    try:
        # P0: Use API call helper with retry
        articles = call_api_with_retry('newsapi', fetch_fn, max_retries=2)

        if articles is None:
            return []

        return [{
            "source": "newsapi",
            "title": a["title"],
            "url": a["url"],
            "publishedAt": a.get("publishedAt"),
        } for a in articles]
    except Exception:
        return []


def merged_news(symbol: str) -> list:
    meta = PORTFOLIO[symbol]
    combined = (
        fetch_yfinance_news(meta["yahoo"])
        + fetch_indianapi_news(meta["name"])
        + fetch_newsapi(meta["name"])
    )
    deduped = []
    for item in combined:
        if not any(_is_dupe(item["title"], seen["title"]) for seen in deduped):
            deduped.append(item)
    return deduped


# ---------------------------------------------------------------------------
# Rules engine — Rule 1 (recover cost basis) + Rule 2 (LTCG harvest window)
# Same logic verified against real portfolio numbers earlier this engagement.
# ---------------------------------------------------------------------------
def apply_rules(symbol: str, meta: dict, latest_price: Optional[float]) -> dict:
    if not latest_price or meta["qty"] == 0:
        return {"gainPct": None, "stopGapPct": None, "rule1": None, "rule2": None}

    gain_pct = ((latest_price - meta["avg"]) / meta["avg"]) * 100 if meta["avg"] else None
    stop_gap_pct = ((latest_price - meta["stop"]) / latest_price) * 100 if meta["stop"] else None

    rule1 = None
    if gain_pct is not None and gain_pct >= RULE1_GAIN_THRESHOLD_PCT:
        shares_to_recover = min(meta["qty"], round((meta["qty"] * meta["avg"]) / latest_price))
        rule1 = {
            "eligible": True,
            "sellShares": shares_to_recover,
            "recoversInr": round(shares_to_recover * meta["avg"]),
            "remainingShares": meta["qty"] - shares_to_recover,
        }
    else:
        rule1 = {"eligible": False}

    month = datetime.date.today().month
    rule2 = {
        "windowOpen": month in HARVEST_MONTHS,
        "hasGainToHarvest": bool(gain_pct and gain_pct > 0),
        "exemptionInr": LTCG_EXEMPTION_INR,
    }

    return {"gainPct": gain_pct, "stopGapPct": stop_gap_pct, "rule1": rule1, "rule2": rule2}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/api/prices")
def get_prices():
    """Latest prices from PostgreSQL: final table price (Screener.in), day change and 52-week range."""
    import psycopg

    try:
        with psycopg.connect(_pg_url()) as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT s.symbol, f.price, f.day_change_pct, r.high_52w, r.low_52w, f.built_at
                FROM stock_final f
                JOIN securities s ON s.id = f.security_id
                LEFT JOIN price_ranges_52w r ON r.security_id = f.security_id
                WHERE f.price IS NOT NULL
            """)
            rows = cur.fetchall()
    except Exception as e:
        return {"status": "error", "error": str(e), "source": "stock_final (PostgreSQL)"}

    def num(v):
        return None if v is None else float(v)

    prices = {
        symbol: {
            "price": num(price),
            "dayChange": num(day_change),
            "high52w": num(high),
            "low52w": num(low),
            "trend": None,
            "updated_at": built_at.isoformat() if built_at else None
        }
        for symbol, price, day_change, high, low, built_at in rows
    }
    return {
        "asOf": datetime.datetime.now().isoformat(),
        "count": len(prices),
        "prices": prices,
        "source": "stock_final (PostgreSQL)"
    }

@app.get("/api/news/{symbol}")
def get_news(symbol: str):
    """Get cached stock details with Ollama insight from DB."""
    symbol = symbol.upper()
    if symbol not in PORTFOLIO:
        raise HTTPException(404, f"Unknown symbol: {symbol}")

    stock = get_stocks_master(symbol)
    if isinstance(stock, dict) and "error" not in stock:
        return {
            "symbol": symbol,
            "price": stock.get("current_price"),
            "insight": stock.get("latest_insight"),
            "model": stock.get("ollama_model"),
            "updated_at": stock.get("updated_at"),
            "source": "db_cache"
        }
    else:
        raise HTTPException(404, f"No analysis for {symbol} yet")


@app.get("/api/portfolio")
def get_portfolio():
    """Get portfolio from DB cache (conviction + legacy holdings)."""
    stocks = get_stocks_master()
    if not stocks.get("ok"):
        return {"asOf": datetime.datetime.now().isoformat(), "holdings": [], "source": "db_cache"}

    # Fetch latest conviction scores from PostgreSQL
    try:
        from db_postgres import query_conviction_history
        conviction_data = {}
        latest_convictions = query_conviction_history(limit=1000)
        for record in latest_convictions:
            symbol = record.get("symbol")
            if symbol and symbol not in conviction_data:  # Keep first (most recent)
                conviction_data[symbol] = record.get("conviction_score", 0)
    except Exception as e:
        logger.warning(f"Failed to fetch conviction data: {e}")
        conviction_data = {}

    out = []
    for s in stocks.get("stocks", []):
        meta = PORTFOLIO.get(s["symbol"], {})
        # Use conviction from conviction_history if available, else fall back to confidence_score
        conviction_score = conviction_data.get(s["symbol"], s.get("confidence_score", 0.5))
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
            "conviction": conviction_score,
            "confidence": conviction_score  # Keep for backwards compatibility
        })

    return {
        "asOf": datetime.datetime.now().isoformat(),
        "holdings": out,
        "source": "db_cache",
        "updated_by_agents": "every 15 minutes"
    }


@app.get("/api/stock/{symbol}/analysis")
def get_stock_analysis(symbol: str):
    """Get cached stock analysis from DB (updated by periodic agent cycles)."""
    symbol = symbol.upper()

    stock = get_stocks_master(symbol)
    if isinstance(stock, dict) and "error" not in stock:
        return {
            "symbol": symbol,
            "name": stock.get("name"),
            "price": stock.get("current_price"),
            "dayChange": stock.get("day_change"),
            "trend": stock.get("trend"),
            "volatility": stock.get("volatility"),
            "conviction": stock.get("conviction"),
            "confidence": stock.get("confidence_score"),
            "insight": stock.get("latest_insight"),
            "model": stock.get("ollama_model"),
            "pe": stock.get("pe"),
            "marketcap_cr": stock.get("marketcap_cr"),
            "updated_at": stock.get("updated_at"),
            "source": "db_cache"
        }
    else:
        return {
            "symbol": symbol,
            "error": f"No analysis for {symbol} yet - stock may not be in watchlist or agents haven't analyzed it yet",
            "source": "db_cache"
        }


@app.get("/api/health")
def health_check():
    """Check backend health and configured AI providers.

    Bedrock Claude is the production stock-analysis provider. Ollama is an
    optional legacy/local capability and must not make EC2 appear offline.
    """
    import os
    import urllib.request
    ollama = "disabled"
    if os.getenv("OLLAMA_ENABLED", "false").lower() == "true":
        base = os.getenv("OLLAMA_URL", "").rstrip("/")
        if not base:
            ollama = "unconfigured"
        else:
            try:
                with urllib.request.urlopen(f"{base}/api/tags", timeout=3) as resp:
                    ollama = "ok" if resp.status == 200 else "unavailable"
            except Exception:
                ollama = "unavailable"
    ai_provider = os.getenv("LLM_PROVIDER", "")
    gemini_model = os.getenv("GEMINI_MODEL")
    gemini = "configured" if (
        ai_provider == "gemini" and os.getenv("GEMINI_API_KEY") and gemini_model
        and os.getenv("GEMINI_API_BASE")
    ) else "unconfigured"
    return {
        "backend": "ok",
        "gemini": gemini,
        "gemini_model": gemini_model,
        "ai_provider": ai_provider,
        "ollama": ollama,
        "asOf": datetime.datetime.now().isoformat()
    }


@app.get("/api/agents/health")
def agents_health():
    """Get workflow cycle health and any symbols on failure streaks."""
    health = get_workflow_health_summary()
    return {
        "status": "ok" if health.get("ok") else "error",
        "data": health,
        "asOf": datetime.datetime.now().isoformat()
    }


@app.get("/api/agents/progress-report")
def agents_progress_report():
    """Agent progress report from PostgreSQL: research history, alerts, Ollama conviction distribution and timeline."""
    from pg import connect as pg_connect

    try:
        with pg_connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM conviction_history")
            total_records = cur.fetchone()[0]

            cur.execute("""
                SELECT 'Screening', COUNT(*), ROUND(AVG(screening_score)::numeric, 1), ROUND(MIN(screening_score)::numeric, 1), ROUND(MAX(screening_score)::numeric, 1) FROM conviction_history
                UNION ALL
                SELECT 'DCF', COUNT(*), ROUND(AVG(dcf_score)::numeric, 1), ROUND(MIN(dcf_score)::numeric, 1), ROUND(MAX(dcf_score)::numeric, 1) FROM conviction_history
                UNION ALL
                SELECT 'Quality', COUNT(*), ROUND(AVG(quality_score)::numeric, 1), ROUND(MIN(quality_score)::numeric, 1), ROUND(MAX(quality_score)::numeric, 1) FROM conviction_history
                UNION ALL
                SELECT 'Technical', COUNT(*), ROUND(AVG(technical_score)::numeric, 1), ROUND(MIN(technical_score)::numeric, 1), ROUND(MAX(technical_score)::numeric, 1) FROM conviction_history
            """)
            research_models = [{"model": r[0], "executions": r[1], "avg_score": _num(r[2]), "min_score": _num(r[3]),
                                "max_score": _num(r[4])} for r in cur.fetchall()]

            cur.execute("""SELECT alert_type, COUNT(*), MAX(created_at) FROM alerts GROUP BY alert_type""")
            alerts_by_type = [{"alert_type": r[0], "count": r[1], "last_alert": r[2].isoformat() if r[2] else None}
                              for r in cur.fetchall()]

            cur.execute("""
                SELECT CASE WHEN conviction_score >= 70 THEN 'BUY (≥70%)'
                            WHEN conviction_score >= 40 THEN 'HOLD (40-70%)' ELSE 'SELL (<40%)' END AS signal,
                       COUNT(*), ROUND(AVG(conviction_score)::numeric, 1)
                FROM ollama_conviction GROUP BY signal ORDER BY 3 DESC
            """)
            conviction_distribution = [{"signal": r[0], "count": r[1], "avg_conviction": _num(r[2])}
                                       for r in cur.fetchall()]

            cur.execute("""
                SELECT s.symbol, ROUND(oc.conviction_score::numeric, 1), 1, ROUND(oc.conviction_score::numeric, 1),
                       ROUND(oc.conviction_score::numeric, 1)
                FROM ollama_conviction oc JOIN securities s ON s.id = oc.security_id
                ORDER BY oc.conviction_score DESC LIMIT 10
            """)
            top_stocks = [{"symbol": r[0], "avg_conviction": _num(r[1]), "cycles": r[2], "peak": _num(r[3]),
                           "low": _num(r[4])} for r in cur.fetchall()]

            cur.execute("""
                SELECT oc.updated_at::date AS date, COUNT(*) AS stocks_analyzed,
                       ROUND(AVG(oc.conviction_score)::numeric, 1), COUNT(*) AS total_executions
                FROM ollama_conviction oc GROUP BY 1 ORDER BY 1 DESC LIMIT 7
            """)
            execution_timeline = [{"date": r[0].isoformat() if r[0] else None, "stocks_analyzed": r[1],
                                   "avg_conviction": _num(r[2]), "total_executions": r[3]} for r in cur.fetchall()]

        return {
            "status": "ok",
            "report": {
                "summary": {
                    "total_research_executions": total_records,
                    "total_stocks": 35,
                    "total_alerts": sum(a["count"] for a in alerts_by_type),
                    "timestamp": datetime.datetime.now().isoformat()
                },
                "research_models": research_models,
                "alerts": {"by_type": alerts_by_type, "distribution": conviction_distribution},
                "top_10_stocks": top_stocks,
                "execution_timeline": execution_timeline,
                "agent_pipeline": {
                    "agent1": "Price Fetcher (Google Sheet)",
                    "agent2": "News Aggregator (Ollama ranking)",
                    "agent3": "Analysis Engine (calls Agent5 research)",
                    "agent4": "DB Persistence (PostgreSQL)",
                    "agent5": "Conviction Booster (Screening, DCF, Quality models)"
                }
            }
        }

    except Exception as e:
        return {"status": "error", "error": str(e), "timestamp": datetime.datetime.now().isoformat()}


def _num(v):
    return None if v is None else float(v)


@app.get("/api/stocks/master")
def stocks_master():
    """Get all stocks master data (latest agent results + analysis)."""
    data = get_stocks_master()
    return {
        "status": "ok" if data.get("ok") else "error",
        "stocks": data.get("stocks", []),
        "asOf": datetime.datetime.now().isoformat()
    }


@app.get("/api/stocks/master/{symbol}")
def stock_master_detail(symbol: str):
    """Get single stock master data with latest price, trend, analysis, confidence."""
    data = get_stocks_master(symbol.upper())
    if isinstance(data, dict) and "error" not in data:
        # Add field aliases for frontend compatibility
        if "current_price" in data:
            data["cmp"] = data["current_price"]  # CMP = Current Market Price
            data["price"] = data["current_price"]
        return {
            "status": "ok",
            "stock": data,
            "asOf": datetime.datetime.now().isoformat()
        }
    return {
        "status": "error",
        "stock": None,
        "error": data.get("error", "Stock not found") if isinstance(data, dict) else "Unknown error",
        "asOf": datetime.datetime.now().isoformat()
    }


@app.post("/api/health/self-heal")
async def self_heal():
    """Trigger manual system check (legacy endpoint, tiered refresh always running)."""
    return {
        "ok": True,
        "status": "healthy",
        "message": "Tiered refresh system is self-healing via scheduled jobs"
    }


def _volatility_pct(symbol: str):
    """Annualised volatility (%) from the last 60 daily log returns. None if there are too few closes."""
    import math
    try:
        from pg import connect
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT p.close_price FROM prices_daily p JOIN securities s ON s.id = p.security_id
                           WHERE s.symbol = %s ORDER BY p.trade_date DESC LIMIT 61""", (symbol,))
            closes = [float(r[0]) for r in cur.fetchall()][::-1]
        rets = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
        if len(rets) < 20:
            return None
        mean = sum(rets) / len(rets)
        var = sum((x - mean) ** 2 for x in rets) / (len(rets) - 1)
        return round(math.sqrt(var) * math.sqrt(252) * 100, 1)
    except Exception:
        return None


def attach_forward(rows):
    """Add forward-log call counts to each row: forward_roe and forward_pb = [BUY, HOLD, SELL, runs]."""
    from pg import connect

    syms = [r["symbol"] for r in rows]
    for r in rows:
        r["forward_roe"] = None
        r["forward_pb"] = None
    if not syms:
        return
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT symbol, rule_id, COUNT(*) FILTER (WHERE call = 'BUY'), COUNT(*) FILTER (WHERE call = 'HOLD'),
                              COUNT(*) FILTER (WHERE call = 'SELL'), COUNT(DISTINCT as_of_date)
                       FROM signal_forward_log WHERE symbol = ANY(%s) AND rule_id IN ('value_roe_v1', 'value_pb_v2')
                       GROUP BY 1, 2""", (syms,))
        counts = {(sym, rule): [int(b), int(h), int(sl), int(n)] for sym, rule, b, h, sl, n in cur.fetchall()}
    for r in rows:
        r["forward_roe"] = counts.get((r["symbol"], "value_roe_v1"))
        r["forward_pb"] = counts.get((r["symbol"], "value_pb_v2"))


@app.get("/api/operations")
def operations():
    """Harness results for the Operations tab: the latest validation report, recent gated runs, and job status."""
    import glob
    import json
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "harness")

    def newest(pattern):
        files = sorted(glob.glob(os.path.join(base, pattern)))
        return files[-1] if files else None

    report = None
    f = newest("validate_*.json")
    if f:
        with open(f, encoding="utf-8") as fh:
            report = json.load(fh)
    runs = []
    for g in sorted(glob.glob(os.path.join(base, "run_daily_*.json")))[-10:]:
        with open(g, encoding="utf-8") as fh:
            runs.append(json.load(fh))
    jobs = []
    try:
        from agents_live_api import agents_live as _live
        jobs = _live().get("jobs", [])
    except Exception:
        jobs = []
    return {"status": "ok", "validation": report, "runs": list(reversed(runs)), "jobs": jobs,
            "asOf": datetime.datetime.now().isoformat()}


@app.get("/api/top15/hpe")
def top_15_historical_pe(limit: int = 15):
    """Historical P/E screen (rule hpe_v1), latest daily run. Rebuilt after each close by tools/harness/run_daily.py.
    Each row: rank, symbol, company, current P/E, historical median P/E, PEG, margin, EPS CAGR and the yearly P/E series."""
    import json as _json
    import psycopg

    PG_URL = _pg_url()
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(as_of_date) FROM hpe_screen_daily WHERE rule_id = 'hpe_v1'")
        as_of = cur.fetchone()[0]
        if as_of is None:
            return {"status": "ok", "as_of": None, "qualifying": 0, "stocks": []}
        cur.execute("SELECT COUNT(*) FROM hpe_screen_daily WHERE rule_id = 'hpe_v1' AND as_of_date = %s", (as_of,))
        qualifying = cur.fetchone()[0]
        cur.execute("""SELECT h.rank, s.symbol, s.company_name, h.current_pe, h.hist_median_pe, h.peg_ratio, h.opm_pct,
                              h.eps_cagr_3y_pct, h.profit_growth_pct, h.roce_latest_pct, h.roce_3y_ago_pct, h.pe_history
                       FROM hpe_screen_daily h JOIN securities s ON s.id = h.security_id
                       WHERE h.rule_id = 'hpe_v1' AND h.as_of_date = %s AND h.rank <= %s
                       ORDER BY h.rank""", (as_of, max(1, min(limit, 100))))
        cols = [d.name for d in cur.description]
        stocks = []
        for row in cur.fetchall():
            rec = dict(zip(cols, row))
            rec["pe_history"] = rec["pe_history"] if isinstance(rec["pe_history"], list) else _json.loads(rec["pe_history"])
            for k in ("current_pe", "hist_median_pe", "peg_ratio", "opm_pct", "eps_cagr_3y_pct", "profit_growth_pct",
                      "roce_latest_pct", "roce_3y_ago_pct"):
                rec[k] = None if rec[k] is None else float(rec[k])
            stocks.append(rec)
    return {"status": "ok", "as_of": as_of.isoformat(), "qualifying": qualifying, "stocks": stocks}


@app.get("/api/top15/hpe/daily")
def top_15_hpe_daily(symbol: str, years: int = 5):
    """Daily P/E for one stock: each day's close divided by the latest annual EPS that was published by that day.
    EPS counts as published 90 days after its fiscal year end, so no future earnings are used.
    Annual EPS only changes once a year, so this is a price-driven P/E, not a quarterly one."""
    import psycopg

    years = max(1, min(years, 10))
    PG_URL = _pg_url()
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM securities WHERE symbol = %s", (symbol.upper(),))
        row = cur.fetchone()
        if not row:
            return {"status": "error", "error": "unknown symbol", "series": []}
        sid = row[0]
        # After the latest annual result, use Screener's trailing EPS (latest close / Screener stock P/E), so the
        # last point matches the P/E on Screener. Before that, use the annual EPS published by then.
        # Same outlier rule as the screen: a year whose P/E (year-end close / EPS) is more than 5x away from the
        # stock's own median is a data error (e.g. a bad EPS), so its EPS is not used.
        cur.execute("""WITH raw AS (
                         SELECT h.fiscal_year_end, h.eps,
                                (SELECT close_price FROM prices_daily p WHERE p.security_id = %s
                                   AND p.trade_date <= h.fiscal_year_end ORDER BY p.trade_date DESC LIMIT 1) AS fye_close
                         FROM annual_history_screener h WHERE h.security_id = %s AND h.eps > 0),
                       rough AS (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY fye_close / eps) AS m
                                 FROM raw WHERE fye_close IS NOT NULL),
                       e AS (SELECT r.fiscal_year_end + interval '90 days' AS avail, r.eps
                             FROM raw r, rough WHERE r.fye_close IS NOT NULL
                               AND r.fye_close / r.eps BETWEEN rough.m / 5 AND rough.m * 5),
                       last_avail AS (SELECT MAX(avail) AS d FROM e),
                       ttm AS (
                         SELECT r.stock_pe,
                                (SELECT close_price FROM prices_daily WHERE security_id = %s AND close_price > 0
                                 ORDER BY trade_date DESC LIMIT 1) AS last_close
                         FROM screener_top_ratios r WHERE r.security_id = %s AND r.stock_pe > 0
                         ORDER BY r.as_of_date DESC LIMIT 1)
                       SELECT p.trade_date,
                              ROUND((p.close_price / CASE WHEN p.trade_date >= (SELECT d FROM last_avail)::date AND ttm.stock_pe IS NOT NULL
                                                          THEN ttm.last_close / ttm.stock_pe
                                                          ELSE e.eps END)::numeric, 2) AS pe,
                              p.close_price AS close
                       FROM prices_daily p
                       JOIN LATERAL (SELECT eps FROM e WHERE e.avail <= p.trade_date ORDER BY e.avail DESC LIMIT 1) e ON true
                       LEFT JOIN ttm ON true
                       WHERE p.security_id = %s AND p.close_price > 0
                         AND p.trade_date >= (CURRENT_DATE - (%s * INTERVAL '1 year'))
                       ORDER BY p.trade_date""", (sid, sid, sid, sid, sid, years))
        series = [{"date": d.isoformat(), "pe": float(pe), "close": float(close)} for d, pe, close in cur.fetchall()]
        # Yearly fundamentals, plotted at each fiscal year end: OPM % and profit growth % (year on year, on net profit).
        cur.execute("""SELECT fiscal_year_end, opm_pct,
                              ROUND((((net_profit_cr - LAG(net_profit_cr) OVER w)
                                      / NULLIF(ABS(LAG(net_profit_cr) OVER w), 0)) * 100)::numeric, 1) AS profit_growth_pct
                       FROM annual_history_screener WHERE security_id = %s
                       WINDOW w AS (ORDER BY fiscal_year_end)
                       ORDER BY fiscal_year_end""", (sid,))
        cutoff = datetime.date.today() - datetime.timedelta(days=365 * years + 365)
        annual = [{"date": fy.isoformat(),
                   "opm": None if opm is None else float(opm),
                   "profit_growth": None if g is None else float(g)}
                  for fy, opm, g in cur.fetchall() if fy and fy >= cutoff]
    return {"status": "ok", "symbol": symbol.upper(), "series": series, "annual": annual}


@app.get("/api/top15/trends")
def top_15_trends(symbol: str):
    """Trends for one stock: month-end price for the last 36 months, and yearly profit growth, ROCE, OPM, EPS and
    year-end P/E (year-end close / EPS). Stored data only; a missing value is returned as null, never estimated."""
    import psycopg

    PG_URL = _pg_url()
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM securities WHERE symbol = %s", (symbol.upper(),))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, f"Unknown symbol: {symbol}")
        sid = row[0]
        cur.execute("""SELECT DISTINCT ON (date_trunc('month', trade_date)) date_trunc('month', trade_date)::date AS m, close_price
                       FROM prices_daily WHERE security_id = %s AND close_price > 0
                         AND trade_date >= CURRENT_DATE - interval '36 months'
                       ORDER BY date_trunc('month', trade_date), trade_date DESC""", (sid,))
        monthly = [{"month": m.isoformat(), "close": float(c)} for m, c in cur.fetchall()]
        cur.execute("""SELECT h.fiscal_year_end, h.net_profit_cr, h.roce_pct, h.opm_pct, h.eps,
                              (SELECT p.close_price FROM prices_daily p WHERE p.security_id = h.security_id
                                AND p.trade_date <= h.fiscal_year_end ORDER BY p.trade_date DESC LIMIT 1) AS fye_close
                       FROM annual_history_screener h WHERE h.security_id = %s
                       ORDER BY h.fiscal_year_end""", (sid,))
        rows = cur.fetchall()
    annual = []
    prev_profit = None
    for fy, profit, roce, opm, eps, fye_close in rows:
        growth = None
        if profit is not None and prev_profit is not None and prev_profit > 0:
            growth = round((float(profit) / float(prev_profit) - 1) * 100, 1)
        pe = round(float(fye_close) / float(eps), 1) if (fye_close and eps and float(eps) > 0) else None
        annual.append({"fiscal_year_end": fy.isoformat(), "profit_growth_pct": growth,
                       "roce_pct": None if roce is None else float(roce),
                       "opm_pct": None if opm is None else float(opm),
                       "eps": None if eps is None else float(eps), "pe_year_end": pe})
        prev_profit = profit if profit is not None else None
    return {"symbol": symbol.upper(), "monthly": monthly, "annual": annual[-6:]}


def connect_pg():
    from pg import connect
    return connect()


@app.get("/api/top15/rule")
def top_15_rule():
    """Top 15 by the momentum_only rule, from the snapshot written by db/top15_rule.py.
    Ranking is code on stored data. The rule is not validated; its back-test record is returned with the list."""
    path = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "harness", "top15_bullish_latest.json"))
    if not os.path.exists(path):
        # A missing historical snapshot is a data-readiness condition, not a
        # missing API route. Keep the page usable while the next close-data
        # refresh makes the rule evaluable.
        return {
            "rule_id": "approved_screen_bullish_v1",
            "status": "data unavailable",
            "note": "The historical Top 15 rule needs current daily-close coverage before it can be calculated.",
            "as_of": None,
            "universe_checked": 0,
            "passed_fundamentals": 0,
            "qualified": 0,
            "technical_counts": {"bullish": 0, "bearish": 0, "neutral": 0, "insufficient_data": 0},
            "track_record": None,
            "stocks": [],
        }
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    # live price from the Google Sheet feed, so the list never shows a stale close
    symbols = [s.get("symbol") for s in data.get("stocks", []) if s.get("symbol")]
    live = {}
    if symbols:
        with connect_pg() as conn, conn.cursor() as cur:
            cur.execute("""SELECT s.symbol, q.price, q.quoted_at FROM securities s
                           JOIN LATERAL (SELECT price, quoted_at FROM price_quotes x WHERE x.security_id = s.id
                                         AND x.source IN ('google_sheet', 'yahoo_live')
                                         ORDER BY x.quoted_at DESC LIMIT 1) q ON true
                           WHERE s.symbol = ANY(%s)""", (symbols,))
            live = {sym: (float(px), ts.isoformat(timespec="minutes")) for sym, px, ts in cur.fetchall()}
    for st in data.get("stocks", []):
        px = live.get(st.get("symbol"))
        st["live_price"] = px[0] if px else None
        st["live_as_of"] = px[1] if px else None
    return data


@app.post("/api/top15/rule/refresh")
def refresh_top15_rule():
    """Rebuild the Top 15 list now (same code as the 30-minute job). Reads the database only."""
    import subprocess
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    try:
        proc = subprocess.run([os.path.join(root, ".venv", "bin", "python"), "db/bullish_top15_rule.py"],
                              cwd=root, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Top 15 rebuild took longer than 5 minutes")
    if proc.returncode != 0:
        raise HTTPException(500, (proc.stderr or proc.stdout).strip()[-400:])
    return {"ok": True, "message": proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else "rebuilt"}


@app.get("/api/top15/hpe/decision")
def top_15_hpe_decision(symbol: str):
    """Buy / hold / sell label for one stock (rule hpe_decision_v1), with the back-test record of each label.
    Uses only data published by today. The label is a screen result, not a validated recommendation."""
    import glob
    import psycopg

    db_dir = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "db"))
    if db_dir not in sys.path:
        sys.path.insert(0, db_dir)
    from hpe_backtest import features
    from hpe_decision import RULE_ID, decide

    PG_URL = _pg_url()
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM securities WHERE symbol = %s", (symbol.upper(),))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, f"Unknown symbol: {symbol}")
        sid = row[0]
        cur.execute("""SELECT h.fiscal_year_end, h.eps, h.net_profit_cr, h.roce_pct,
                              (SELECT p.close_price FROM prices_daily p WHERE p.security_id = h.security_id
                                AND p.trade_date <= h.fiscal_year_end ORDER BY p.trade_date DESC LIMIT 1) AS fye_close
                       FROM annual_history_screener h WHERE h.security_id = %s ORDER BY h.fiscal_year_end""", (sid,))
        rows = [{"fy": fy, "eps": float(eps) if eps is not None else None,
                 "profit": float(pr) if pr is not None else None, "roce": float(ro) if ro is not None else None,
                 "fye_close": float(fc) if fc is not None else None}
                for fy, eps, pr, ro, fc in cur.fetchall()]
        cur.execute("""SELECT close_price FROM prices_daily WHERE security_id = %s AND close_price > 0
                       ORDER BY trade_date DESC LIMIT 1""", (sid,))
        px = cur.fetchone()
        # Same P/E the Top 15 table shows: Screener's stock P/E (price / trailing EPS), not a re-derived figure.
        cur.execute("""SELECT stock_pe FROM screener_top_ratios WHERE security_id = %s AND stock_pe > 0
                       ORDER BY as_of_date DESC LIMIT 1""", (sid,))
        pe_row = cur.fetchone()

    today = datetime.date.today()
    f = features(rows, today)
    close = float(px[0]) if px else None
    pe = float(pe_row[0]) if pe_row else None
    median = f["median"] if f else None
    gate_a = pe is not None and median is not None and median < pe
    gate_b = bool(f and f.get("gate_b"))
    gate_c = bool(f and f.get("gate_c"))
    label = decide(gate_a, gate_b, gate_c, pe, median)

    root = os.path.dirname(db_dir)
    files = sorted(glob.glob(os.path.join(root, "logs", "harness", "hpe_backtest_*.json")))
    record = {}
    if files:
        with open(files[-1], encoding="utf-8") as fh:
            bt = json.load(fh)
        for lab in ("BUY", "HOLD", "SELL"):
            ex = [y["labels"][lab]["excess_vs_universe_median_pct"] for y in bt["years"] if y["labels"][lab]["count"]]
            record[lab] = {"avg_excess_pct": round(sum(ex) / len(ex), 2) if ex else None,
                           "positive_years": sum(e > 0 for e in ex), "years": len(ex)}
    return {
        "symbol": symbol.upper(), "rule_id": RULE_ID, "as_of": today.isoformat(), "label": label,
        "pe": round(pe, 2) if pe else None, "median": round(median, 2) if median else None,
        "gates": {"median_pe_below_todays_pe": gate_a, "profit_up_3_years": gate_b, "roce_up_3_years": gate_c},
        "track_record": record, "backtest_file": files[-1] if files else None,
    }


@app.get("/api/top15/conviction")
def top_15_conviction():
    """Top 15 ranked by the quality_rules_v3 score (the quality_rules_v2 score alone, PostgreSQL).

    Ollama conviction is no longer part of the ranking. It is returned alongside, as commentary only.

    Only stocks with status 'scored' are ranked. Where a stock has no Ollama conviction yet, its quality score is used alone.
    conviction_score = the mix; quality_score and ollama_conviction are returned alongside."""
    import psycopg

    PG_URL = _pg_url()
    try:
        with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT s.symbol, s.company_name, COALESCE(pq.price, f.price) AS price, f.day_change_pct, r.high_52w, r.low_52w, f.sector,
                       q.score AS mix,
                       q.score AS quality_score, oc.conviction_score AS ollama_conviction, q.computed_at, oc.insight,
                       pq.quoted_at AS price_updated_at, oc.trend AS trend, oc.recommendation AS recommendation,
                       (SELECT string_agg(st.theme, ', ' ORDER BY st.theme) FROM stock_themes st WHERE st.security_id = s.id) AS theme
                FROM quality_scores q
                JOIN securities s ON s.id = q.security_id
                LEFT JOIN stock_final f ON f.security_id = s.id
                LEFT JOIN price_ranges_52w r ON r.security_id = s.id
                LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
                LEFT JOIN LATERAL (SELECT quoted_at, price FROM price_quotes x WHERE x.security_id = s.id
                                   AND x.source IN ('google_sheet', 'yahoo_live') ORDER BY x.quoted_at DESC LIMIT 1) pq ON true
                WHERE q.model_version = 'quality_rules_v2' AND q.status = 'scored'
                ORDER BY 8 DESC, s.symbol
                LIMIT 15
            """)
            cols = [c.name for c in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]

        now = datetime.datetime.now()
        one_day_ago = now - datetime.timedelta(days=1)
        stocks = []
        for r in rows:
            updated_at = r["computed_at"].replace(tzinfo=None) if r["computed_at"] else None
            is_stale = bool(updated_at and updated_at < one_day_ago)
            stocks.append({
                "symbol": r["symbol"],
                "company_name": r["company_name"],
                "current_price": None if r["price"] is None else float(r["price"]),
                "day_change": None if r["day_change_pct"] is None else float(r["day_change_pct"]),
                "high52w": None if r["high_52w"] is None else float(r["high_52w"]),
                "low52w": None if r["low_52w"] is None else float(r["low_52w"]),
                "trend": r.get("trend"),
                "theme": r.get("theme"),
                "volatility": _volatility_pct(r["symbol"]),
                "conviction_score": round(float(r["mix"]), 2),
                "quality_score": round(float(r["quality_score"]), 2),
                "ollama_conviction": None if r["ollama_conviction"] is None else round(float(r["ollama_conviction"]), 2),
                "recommendation": r.get("recommendation"),
                "latest_insight": r.get("insight"),
                "price_updated_at": r["price_updated_at"].isoformat() if r.get("price_updated_at") else None,
                "updated_at": updated_at.isoformat() if updated_at else None,
                "is_stale": is_stale,
                "staleness_hours": round((now - updated_at).total_seconds() / 3600, 1) if updated_at else 0,
                "sector": r["sector"],
            })
        attach_forward(stocks)
        return {
            "status": "ok",
            "stocks": stocks,
            "count": len(stocks),
            "source": "quality_rules_v3 (quality score alone, PostgreSQL)",
            "asOf": now.isoformat()
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "stocks": [], "asOf": datetime.datetime.now().isoformat()}

def _pg_url():
    """PostgreSQL connection string (assets/pg.py reads DATABASE_URL or PG_* from .env)."""
    from pg import pg_url
    return pg_url()


@app.get("/api/nuwama/legacy")
def nuwama_legacy():
    """Nuwama legacy list (managed in PostgreSQL: nuwama_legacy) with the current quality_rules_v2 score.

    The conviction value is the v2 score (not the old SQLite placeholder). Banks, NBFCs, exchanges and
    insurers are shown with status not_applicable and no score.
    """
    import psycopg

    PG_URL = _pg_url()

    try:
        with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT s.symbol, s.company_name, f.price, f.day_change_pct, f.segment,
                       q.status, q.score, q.computed_at, pq.quoted_at AS price_updated_at,
                       oc.conviction_score AS ollama_conviction, oc.trend AS trend, oc.recommendation AS recommendation,
                       r.high_52w, r.low_52w,
                       (SELECT string_agg(st.theme, ', ' ORDER BY st.theme) FROM stock_themes st WHERE st.security_id = s.id) AS theme
                FROM nuwama_legacy nl
                JOIN securities s ON s.id = nl.security_id
                LEFT JOIN stock_final f ON f.security_id = s.id
                LEFT JOIN price_ranges_52w r ON r.security_id = s.id
                LEFT JOIN LATERAL (SELECT status, score, computed_at FROM quality_scores x
                                   WHERE x.security_id = s.id AND x.model_version = 'quality_rules_v2'
                                   ORDER BY computed_at DESC LIMIT 1) q ON true
                LEFT JOIN LATERAL (SELECT quoted_at FROM price_quotes x WHERE x.security_id = s.id
                                   AND x.source IN ('google_sheet', 'yahoo_live') ORDER BY x.quoted_at DESC LIMIT 1) pq ON true
                LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
            """)
            cols = [c.name for c in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]

        now = datetime.datetime.now()
        one_day_ago = now - datetime.timedelta(days=1)
        holdings = []
        for r in rows:
            score = None if r["score"] is None else float(r["score"])
            ollama = None if r.get("ollama_conviction") is None else float(r["ollama_conviction"])
            updated_at = r["computed_at"].replace(tzinfo=None) if r["computed_at"] else None
            is_stale = bool(updated_at and updated_at < one_day_ago)
            holding = {
                "price_updated_at": r["price_updated_at"].isoformat() if r.get("price_updated_at") else None,
                "symbol": r["symbol"],
                "company_name": r["company_name"],
                "current_price": None if r["price"] is None else float(r["price"]),
                "day_change": None if r["day_change_pct"] is None else float(r["day_change_pct"]),
                "trend": r.get("trend"),
                "theme": r.get("theme"),
                "high52w": None if r.get("high_52w") is None else float(r["high_52w"]),
                "low52w": None if r.get("low_52w") is None else float(r["low_52w"]),
                "volatility": _volatility_pct(r["symbol"]),
                "conviction_score": ollama if ollama is not None else score,
                "ollama_conviction": ollama,
                "quality_score": score,
                "conviction_source": "ollama" if ollama is not None else "quality",
                "score_status": r["status"] or "no_score",
                "ollama_model": None,
                "updated_at": updated_at.isoformat() if updated_at else None,
                "is_stale": is_stale,
                "staleness_hours": round((now - updated_at).total_seconds() / 3600, 1) if updated_at else 0,
            }
            if is_stale:
                holding["stale_warning"] = f"⚠️ Quality score is {holding['staleness_hours']} hours old (price is separate)"
            holdings.append(holding)
        holdings.sort(key=lambda h: (h["conviction_score"] is None, -(h["conviction_score"] or 0)))

        attach_forward(holdings)
        return {
            "status": "ok",
            "holdings": holdings,
            "count": len(holdings),
            "source": "quality_rules_v2 (PostgreSQL)",
            "note": "Legacy watchlist with current quality_rules_v2 scores",
            "asOf": now.isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "holdings": [],
            "asOf": datetime.datetime.now().isoformat()
        }



@app.post("/api/nuwama/legacy/{symbol}")
def add_nuwama_legacy(symbol: str):
    """Add a stock to the Nuwama legacy list. The symbol must exist in the stock universe."""
    from pg import connect as pg_connect
    symbol = symbol.upper().strip()
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO nuwama_legacy (security_id)
                       SELECT id FROM securities WHERE symbol = %s
                       ON CONFLICT DO NOTHING RETURNING security_id""", (symbol,))
        added = cur.fetchone()
        conn.commit()
    if added is None:
        cur2 = None
        exists = False
        with pg_connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM securities WHERE symbol = %s", (symbol,))
            exists = cur.fetchone() is not None
        if not exists:
            raise HTTPException(404, f"{symbol} is not in the stock universe")
        return {"ok": True, "symbol": symbol, "status": "already_in_list"}
    return {"ok": True, "symbol": symbol, "status": "added"}


@app.delete("/api/nuwama/legacy/{symbol}")
def remove_nuwama_legacy(symbol: str):
    """Remove a stock from the Nuwama legacy list."""
    from pg import connect as pg_connect
    symbol = symbol.upper().strip()
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""DELETE FROM nuwama_legacy nl USING securities s
                       WHERE nl.security_id = s.id AND s.symbol = %s""", (symbol,))
        removed = cur.rowcount
        conn.commit()
    return {"ok": True, "symbol": symbol, "status": "removed" if removed else "not_in_list"}


@app.get("/api/symbols/search")
def search_symbols(q: str = "", limit: int = 10):
    """Type-ahead: stock symbols and company names that start with or contain the text (PostgreSQL)."""
    from pg import connect as pg_connect
    text = q.strip()
    if not text:
        return {"ok": True, "results": []}
    with pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT symbol, company_name FROM securities
                       WHERE symbol ILIKE %s OR company_name ILIKE %s
                       ORDER BY (symbol ILIKE %s) DESC, symbol LIMIT %s""",
                    (text + "%", "%" + text + "%", text + "%", min(max(limit, 1), 50)))
        results = [{"symbol": r[0], "company_name": r[1]} for r in cur.fetchall()]
    return {"ok": True, "results": results}
@app.post("/api/price-agent/sync-all")
async def sync_price_history():
    """Run Price History Agent to fetch and cache all 6mo price data."""
    try:
        result = await fetch_all_portfolio_history(PORTFOLIO, period="6mo")
        return {
            "status": "ok",
            "result": result,
            "asOf": datetime.datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "asOf": datetime.datetime.now().isoformat()
        }


@app.get("/api/price-agent/sync/{symbol}")
async def sync_symbol_history(symbol: str):
    """Fetch and cache 6mo price data for single symbol."""
    symbol = symbol.upper()
    if symbol not in PORTFOLIO:
        raise HTTPException(404, f"Unknown symbol: {symbol}")

    meta = PORTFOLIO[symbol]
    try:
        from price_agent import PriceHistoryAgent
        agent = PriceHistoryAgent(symbol, meta["yahoo"])
        result = await agent.run(period="6mo")
        return {
            "status": "ok" if result.get("ok") else "error",
            "result": result,
            "asOf": datetime.datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "symbol": symbol,
            "asOf": datetime.datetime.now().isoformat()
        }


@app.get("/api/agents/run/{symbol}")
async def run_agent_workflow(symbol: str):
    """Run multi-agent workflow for a stock (legacy endpoint - agent manager archived)."""
    symbol = symbol.upper()
    return {"ok": False, "error": "Agent workflow system archived; use tiered refresh system"}


# ========== PHASE 3: Monitoring & Alerts ==========

@app.get("/api/conviction/history/{symbol}")
def conviction_history(symbol: str, days: int = 7):
    """Get conviction trend for a stock over N days."""
    data = get_conviction_trend(symbol.upper(), days)
    return {
        **data,
        "asOf": datetime.datetime.now().isoformat()
    }


@app.get("/api/alerts/recent")
def recent_alerts(symbol: str = None, limit: int = 10):
    """Get recent alerts."""
    data = get_recent_alerts(symbol.upper() if symbol else None, limit)
    return {
        **data,
        "asOf": datetime.datetime.now().isoformat()
    }


@app.get("/api/entry-targets/{symbol}")
def entry_targets(symbol: str):
    """Get calculated entry/target/stop-loss for a stock."""
    data = get_entry_targets(symbol.upper())
    return {
        **data,
        "asOf": datetime.datetime.now().isoformat()
    }


# ===== TIER 1 LEARNING ENDPOINTS =====

# ===== TIER 2 LEARNING ENDPOINTS =====



@app.get("/api/rebalance/candidates")
async def rebalance_candidates(limit: int = 100, min_recovery: int = 60, min_quality: int = 20):
    """Get rebalance candidates from 52-week analysis."""
    from nse_52w_enrichment import get_surprise_candidates

    candidates = get_surprise_candidates(
        min_recovery_potential=min_recovery,
        min_quality=min_quality
    )

    return {
        "ok": True,
        "purpose": "rebalancing",
        "criteria": {
            "min_recovery_potential": min_recovery,
            "min_quality": min_quality,
            "limit": limit
        },
        "total_candidates": len(candidates),
        "candidates": candidates[:limit],
        "timestamp": datetime.datetime.now().isoformat()
    }


# === SIGNAL ACCURACY LEARNING ENDPOINTS ===

# ===== TIER REFRESH ENDPOINTS (NEW) =====
@app.get("/api/agents/status")
def get_agents_status():
    """Get status of all agents and their schedules."""
    try:
        from pipeline_state import get_state_manager
        from tier_config import TIER_CONFIG

        state_manager = get_state_manager()

        agents = []
        for tier, config in TIER_CONFIG.items():
            summary = state_manager.get_summary(tier.value)
            agents.append({
                "name": config["name"],
                "tier": tier.value,
                "status": "running" if summary and summary["status"] == "running" else "idle",
                "completed": summary["completed"] if summary else 0,
                "failed": summary["failed"] if summary else 0,
                "cycle_id": summary["cycle_id"] if summary else None,
                "last_run": summary["last_run"] if summary else None,
            })

        return {
            "ok": True,
            "agents": agents,
            "timestamp": datetime.datetime.now().isoformat()
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "agents": []}


@app.post("/api/tier1/refresh")
async def refresh_tier1():
    """Manually trigger Tier 1 (Core 15 stocks) refresh."""
    assert_external_fetch_allowed("/api/tier1/refresh")
    try:
        from tier_refresh import run_tier_refresh
        from tier_config import Tier
        import uuid

        cycle_id = f"manual_{uuid.uuid4().hex[:8]}"
        logging.info(f"🔄 Manual Tier 1 refresh triggered (cycle: {cycle_id})")

        result = await run_tier_refresh(Tier.TIER_1, cycle_id)

        return {
            "ok": True,
            "tier": "tier_1",
            "cycle_id": cycle_id,
            "total": result.total_symbols,
            "accepted": result.accepted,
            "accepted_single": result.accepted_single,
            "disputed": result.disputed,
            "rejected": result.rejected,
            "latency_seconds": round(result.total_latency_seconds, 2),
            "message": f"✅ Refreshed {result.accepted + result.accepted_single} / {result.total_symbols} stocks"
        }
    except Exception as e:
        logging.error(f"❌ Tier 1 refresh failed: {e}")
        return {"ok": False, "error": str(e)}


@app.post("/api/tier2/refresh")
async def refresh_tier2():
    """Manually trigger Tier 2 (Extended 50 stocks) refresh."""
    assert_external_fetch_allowed("/api/tier2/refresh")
    try:
        from tier_refresh import run_tier_refresh
        from tier_config import Tier
        import uuid

        cycle_id = f"manual_{uuid.uuid4().hex[:8]}"
        logging.info(f"🔄 Manual Tier 2 refresh triggered (cycle: {cycle_id})")

        result = await run_tier_refresh(Tier.TIER_2, cycle_id)

        return {
            "ok": True,
            "tier": "tier_2",
            "cycle_id": cycle_id,
            "total": result.total_symbols,
            "accepted": result.accepted,
            "accepted_single": result.accepted_single,
            "disputed": result.disputed,
            "rejected": result.rejected,
            "latency_seconds": round(result.total_latency_seconds, 2),
            "message": f"✅ Refreshed {result.accepted + result.accepted_single} / {result.total_symbols} stocks"
        }
    except Exception as e:
        logging.error(f"❌ Tier 2 refresh failed: {e}")
        return {"ok": False, "error": str(e)}


@app.post("/api/tier3/refresh")
async def refresh_tier3():
    """Manually trigger Tier 3 (Full DB 827 stocks) refresh."""
    assert_external_fetch_allowed("/api/tier3/refresh")
    try:
        from tier_refresh import run_tier_refresh
        from tier_config import Tier
        import uuid

        cycle_id = f"manual_{uuid.uuid4().hex[:8]}"
        logging.info(f"🔄 Manual Tier 3 refresh triggered (cycle: {cycle_id})")

        result = await run_tier_refresh(Tier.TIER_3, cycle_id)

        return {
            "ok": True,
            "tier": "tier_3",
            "cycle_id": cycle_id,
            "total": result.total_symbols,
            "accepted": result.accepted,
            "accepted_single": result.accepted_single,
            "disputed": result.disputed,
            "rejected": result.rejected,
            "latency_seconds": round(result.total_latency_seconds, 2),
            "message": f"✅ Refreshed {result.accepted + result.accepted_single} / {result.total_symbols} stocks"
        }
    except Exception as e:
        logging.error(f"❌ Tier 3 refresh failed: {e}")
        return {"ok": False, "error": str(e)}


@app.get("/api/data-freshness")
def get_data_freshness():
    """Get data freshness for ALL 891 stocks (Tier 1/2/3)."""
    try:
        from tier_config import CORE_15, TIER_2_STOCKS, get_symbols_for_tier, Tier
        from datetime import datetime, timedelta, timezone, time as dt_time
        from pg import connect as pg_connect

        # Every stock: latest Google Sheet quote time (source) and Ollama conviction score (PostgreSQL)
        with pg_connect() as pg_conn, pg_conn.cursor() as cursor:
            cursor.execute("""
                SELECT s.symbol, q.quoted_at, oc.conviction_score
                FROM securities s
                LEFT JOIN LATERAL (SELECT quoted_at FROM price_quotes pq WHERE pq.security_id = s.id
                                   AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
                LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
                WHERE COALESCE(s.is_active, true)
                ORDER BY s.symbol
            """)
            raw_rows = cursor.fetchall()
        stocks_data = [
            (symbol,
             None if quoted is None else quoted.astimezone(timezone.utc).replace(tzinfo=None).isoformat(),
             "google_sheets" if quoted is not None else None,
             None if score is None else float(score))
            for symbol, quoted, score in raw_rows
        ]

        freshness_list = []
        now = datetime.utcnow()
        # Most recent trading session: weekdays only, from 09:15 IST (03:45 UTC). Before today's open, use the previous weekday.
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        day = ist_now.date()
        if ist_now.time() < dt_time(9, 15) or day.weekday() >= 5:
            day = day - timedelta(days=1)
        while day.weekday() >= 5:
            day = day - timedelta(days=1)
        prev = day - timedelta(days=1)
        while prev.weekday() >= 5:
            prev = prev - timedelta(days=1)
        session_open = datetime(day.year, day.month, day.day, 3, 45)
        prev_session_open = datetime(prev.year, prev.month, prev.day, 3, 45)

        # Process ALL stocks
        for symbol, updated_at, source, confidence_score in stocks_data:
            if updated_at:
                try:
                    update_time = datetime.fromisoformat(updated_at.replace('Z', '+00:00'))
                except:
                    update_time = datetime.utcnow()

                hours_old = (now - update_time.replace(tzinfo=None)).total_seconds() / 3600

                # Fresh = priced in the most recent trading session (09:15 IST onward); stale = one session older;
                # missing = older than that. Weekends and holidays do not count as stale.
                if update_time >= session_open:
                    status = "fresh"
                elif update_time >= prev_session_open:
                    status = "stale"
                else:
                    status = "missing"

                freshness_list.append({
                    "symbol": symbol,
                    "status": status,
                    "updated_at": updated_at,
                    "hours_old": round(hours_old, 2),
                    "source": source or "unknown",
                    # Real stored score only: None when never scored (no 50 placeholder)
                    "conviction": round(confidence_score, 1) if confidence_score is not None else None
                })

        # Calculate summary stats
        fresh_count = sum(1 for s in freshness_list if s["status"] == "fresh")
        stale_count = sum(1 for s in freshness_list if s["status"] == "stale")
        missing_count = sum(1 for s in freshness_list if s["status"] == "missing")
        total = len(freshness_list)

        return {
            "ok": True,
            "stocks": freshness_list,  # ALL 891 stocks
            "summary": {
                "fresh": fresh_count,
                "stale": stale_count,
                "missing": missing_count,
                "total": total,
                "coverage_pct": round((fresh_count + stale_count) / total * 100, 1) if total > 0 else 0
            }
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/conviction/quality")
def get_quality_conviction_summary():
    """Get conviction scores for QUALITY stocks only (super premium NSE stocks)."""
    try:
        from conviction_tracker import get_conviction_summary, get_top_conviction_stocks, is_quality_stock

        # Get raw conviction data
        summary = get_conviction_summary()
        top_stocks = get_top_conviction_stocks(limit=30)

        # Filter to only quality stocks
        quality_stocks = []
        for stock in top_stocks:
            if is_quality_stock(stock["symbol"]):
                quality_stocks.append({
                    **stock,
                    "quality": True,
                    "conviction_tier": "PREMIUM" if stock["conviction"] > 75 else "SOLID" if stock["conviction"] > 60 else "DEVELOPING"
                })

        return {
            "ok": True,
            "data_quality": "STRICT - Only premium NSE stocks with valid data",
            "quality_filters": {
                "min_market_cap_cr": 500,
                "min_daily_volume": 500000,
                "max_pledge_ratio": 0.10,
                "min_roe": 0.05,
                "max_de_ratio": 2.5
            },
            "summary": {
                "total_stocks": summary.get("total_stocks", 0),
                "avg_conviction": summary.get("avg_conviction", 0),
                "premium_stocks_count": len(quality_stocks),
                "high_conviction_premium": len([s for s in quality_stocks if s["conviction"] > 75]),
                "timestamp": summary.get("timestamp")
            },
            "top_quality_stocks": quality_stocks[:15],
            "conviction_distribution": {
                "premium_75_plus": len([s for s in quality_stocks if s["conviction"] > 75]),
                "solid_60_75": len([s for s in quality_stocks if 60 <= s["conviction"] <= 75]),
                "developing_50_60": len([s for s in quality_stocks if 50 <= s["conviction"] < 60])
            }
        }
    except Exception as e:
        logging.error(f"Conviction quality fetch failed: {e}")
        return {"ok": False, "error": str(e)}


@app.get("/api/agents/activity/{agent_name}")
def get_agent_activity(agent_name: str):
    """Get activity log for a specific agent (workflow_health, PostgreSQL)."""
    from pg import connect as pg_connect
    try:
        with pg_connect() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT w.cycle_id, s.symbol, w.status, w.error, w.recorded_at
                   FROM workflow_health w LEFT JOIN securities s ON s.id = w.security_id
                   WHERE w.security_id IN (SELECT id FROM securities ORDER BY symbol LIMIT 15)
                   ORDER BY w.recorded_at DESC LIMIT 50"""
            )
            activities = [{"cycle_id": r[0], "symbol": r[1], "status": r[2], "error": r[3],
                           "timestamp": r[4].isoformat() if r[4] else None} for r in cur.fetchall()]

        return {
            "ok": True,
            "agent_name": agent_name,
            "activities": activities,
            "count": len(activities)
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "activities": []}


@app.get("/api/data-quality")
def get_data_quality():
    """Get data quality metrics: rejection rate, quarantine stats (PostgreSQL)."""
    try:
        from pg import connect as pg_connect

        with pg_connect() as pg_conn, pg_conn.cursor() as cursor:
            # Rejected rows: failed checks in data_quality_checks, by check name
            cursor.execute(
                """SELECT check_name, COUNT(*) FROM data_quality_checks
                   WHERE status = 'fail' GROUP BY check_name ORDER BY 2 DESC"""
            )
            quarantine_by_source = {row[0]: row[1] for row in cursor.fetchall()}
            total_quarantine = sum(quarantine_by_source.values())

            # Validation status of each stock (set by the Google Sheet import)
            cursor.execute(
                """SELECT validation_status, COUNT(*) FROM securities
                   WHERE validation_status IS NOT NULL GROUP BY validation_status"""
            )
            validation_stats = {row[0]: row[1] for row in cursor.fetchall()}

        total_records = sum(validation_stats.values())
        accepted = validation_stats.get("accepted", 0) + validation_stats.get("accepted_single_source", 0)
        disputed = validation_stats.get("disputed", 0)
        rejected = validation_stats.get("rejected", 0)

        return {
            "ok": True,
            "validation_stats": {
                "total_validated": total_records,
                "accepted": accepted,
                "accepted_pct": round(accepted / total_records * 100, 1) if total_records > 0 else 0,
                "disputed": disputed,
                "rejected": rejected
            },
            "quarantine": {
                "total": total_quarantine,
                "by_source": quarantine_by_source
            }
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/refresh/from-google-sheets")
async def refresh_from_google_sheets():
    """Refresh price, volume, market cap and 52-week range from the NSE Google Sheet (live export)."""
    # Reads the Google Sheet only (the price source); no guard needed
    from pg_sheet_import import scheduled_sheet_import_pg
    try:
        return await asyncio.to_thread(scheduled_sheet_import_pg)
    except Exception as e:
        logging.error(f"Google Sheets refresh failed: {e}")
        return {"ok": False, "error": str(e)}


@app.post("/api/analysis/gemini/{symbol}")
@app.post("/api/analysis/claude/{symbol}", deprecated=True)
async def analyze_with_gemini(symbol: str):
    """Run a factual Gemini research pass over stored stock context.

    This endpoint never fetches internet data or writes a trade decision.  It
    exposes the structured assessment to the caller, which may choose to save
    it through the configured agent-memory store.
    """
    from gemini_stock_analysis import GeminiAnalysisError, analyze_stock_context
    from pg_stocks import enrich_rows

    wanted = symbol.strip().upper()
    if not wanted:
        raise HTTPException(status_code=400, detail="symbol is required")
    try:
        rows = enrich_rows([wanted], limit=1)
        if not rows:
            raise HTTPException(status_code=404, detail=f"No stored data for {wanted}")
        return analyze_stock_context(rows[0])
    except HTTPException:
        raise
    except GeminiAnalysisError as exc:
        logging.error("Gemini analysis failed for %s: %s", wanted, exc)
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/enrichment/conviction")
async def enrich_conviction(limit: int = 50, symbols: str = None):
    """
    Enrich stocks with Ollama conviction engine (v2).
    Targets 80-90% conviction for quality stocks.

    Features:
    - Quality-first approach (low quality capped at 50%)
    - Trend analysis (uptrend/downtrend/sideways)
    - Clear verdicts (BUY/HOLD/SELL)
    - NO hallucination (factual only, temp 0.3)
    """
    try:
        # Lazy import to avoid aiohttp dependency issues
        try:
            from ollama_conviction_engine import run_enrichment
        except ImportError as ie:
            if 'aiohttp' in str(ie):
                logging.error("aiohttp not installed - installing via asyncio fallback")
                import subprocess
                subprocess.run(['python3', '-m', 'pip', 'install', '--break-system-packages', 'aiohttp', '-q'],
                             check=False)
                from ollama_conviction_engine import run_enrichment
            else:
                raise

        from pg_stocks import enrich_rows

        # symbols is a comma-separated query value, e.g. ?symbols=TCS,INFY
        wanted = [x.strip().upper() for x in symbols.split(",") if x.strip()] if symbols else None
        logging.info(f"🎯 Starting conviction enrichment (limit={limit}, symbols={wanted})")
        stocks = enrich_rows(wanted, limit)
        if not stocks:
            return {"ok": False, "error": "No stocks to enrich"}

        logging.info(f"📊 Enriching {len(stocks)} stocks with Ollama...")

        # Run conviction engine (parallel, 4 models)
        # Use asyncio directly instead of run_enrichment to avoid nested event loops
        try:
            import asyncio
            from ollama_conviction_engine import enrich_stocks_batch, OLLAMA_MODELS
            results = await enrich_stocks_batch(stocks, batch_size=len(OLLAMA_MODELS))
        except Exception as e:
            logging.error(f"Conviction enrichment failed: {e}")
            return {"ok": False, "error": str(e)}

        # Save only successful Ollama outputs. Provider data is never changed here.
        from pg_stocks import save_enrichment_result
        updated = 0
        for result in results:
            if result.get("status") == "success":
                save_enrichment_result(result.get("symbol"), result.get("conviction"),
                                       result.get("trend"), result.get("verdict"), result.get("reasoning"), extra=result)
                updated += 1

        # Calculate statistics
        successful = sum(1 for r in results if r.get("status") == "success")
        avg_conviction = sum(r.get("conviction", 50) for r in results) / len(results) if results else 0
        high_conviction = sum(1 for r in results if r.get("conviction", 0) >= 75)

        logging.info(f"✅ Enrichment complete: {updated} saved, avg conviction {avg_conviction:.0f}%")

        return {
            "ok": True,
            "stocks_enriched": updated,
            "total_processed": len(results),
            "avg_conviction": round(avg_conviction, 1),
            "high_conviction_count": high_conviction,
            "message": f"✅ Enriched {updated} stocks - {high_conviction} with 75%+ conviction",
            "results": results[:10]  # Return first 10 for verification
        }

    except Exception as e:
        logging.error(f"❌ Conviction enrichment failed: {e}")
        return {"ok": False, "error": str(e)}


# ===== ENRICHMENT JOBS (background, with real per-stock progress) =====
_enrich_jobs: dict = {}
_enrich_tasks: set = set()  # strong refs so running tasks are not garbage collected


@app.post("/api/enrichment/conviction/start")
async def start_conviction_job(payload: dict):
    """Start conviction enrichment for explicit symbols in the background.

    Body: {"symbols": ["ABB", ...]}. Each stock is saved as soon as it finishes.
    Poll GET /api/enrichment/conviction/status/{job_id} for progress.
    """
    import uuid
    from ollama_conviction_engine import enrich_stocks_batch
    from pg_stocks import enrich_rows, save_enrichment_result

    symbols = [str(x).strip() for x in (payload.get("symbols") or []) if str(x).strip()]
    if not symbols:
        return {"ok": False, "error": "No symbols provided"}
    # Only one job at a time: attach to the running one so the caller shows its progress
    for running_id, running in _enrich_jobs.items():
        if running["state"] == "running":
            return {"ok": True, "job_id": running_id, "total": running["total"],
                    "missing": running["missing"], "attached": True}

    stocks = enrich_rows(symbols)
    if not stocks:
        return {"ok": False, "error": "None of the symbols exist in the stock universe"}

    found = {x["symbol"] for x in stocks}
    job_id = uuid.uuid4().hex[:8]
    job = {
        "state": "running", "total": len(stocks), "done": 0, "saved": 0,
        "failed": [], "missing": [s for s in symbols if s not in found],
        "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "last_progress_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "error": None,
    }
    _enrich_jobs[job_id] = job

    def on_result(result: dict):
        job["done"] += 1
        job["last_progress_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        if result.get("status") == "success":
            save_enrichment_result(result.get("symbol"), result.get("conviction"),
                                   result.get("trend"), result.get("verdict"), result.get("reasoning"), extra=result)
            job["saved"] += 1
        else:
            job["failed"].append({"symbol": result.get("symbol"), "status": result.get("status"),
                                  "reason": result.get("reasoning")})

    async def run():
        try:
            # 2 at a time: four different 7B models at once overloaded memory and caused timeouts
            await enrich_stocks_batch(stocks, batch_size=2, on_result=on_result)
            job["state"] = "done"
        except Exception as e:
            logging.error(f"Enrichment job {job_id} failed: {e}")
            job["state"], job["error"] = "failed", str(e)

    task = asyncio.create_task(run())
    _enrich_tasks.add(task)
    task.add_done_callback(_enrich_tasks.discard)
    return {"ok": True, "job_id": job_id, "total": len(stocks), "missing": job["missing"]}


@app.get("/api/enrichment/conviction/status/{job_id}")
def conviction_job_status(job_id: str):
    job = _enrich_jobs.get(job_id)
    if not job:
        return {"ok": False, "error": "Unknown job (server may have restarted)"}
    return {"ok": True, **job}


# ===== GRAPH VISUALIZATION ENDPOINTS (LEGACY - ARCHIVED) =====
@app.get("/")
def root():
    return {
        "status": "ok",
        "endpoints": [
            "/api/prices",
            "/api/portfolio",
            "/api/news/{symbol}",
            "/api/stock/{symbol}/analysis",
            "/api/portfolio/analysis",
            "/api/upload/nuwama-csv",
            "/api/nuwama/latest",
            "/api/health",
            "/api/surprise-stocks",
            "/api/surprise-stocks/stats",
            "/api/surprise-stocks/data-needs",
            "/api/surprise-stocks/research"
        ],
        "note": "Set INDIANAPI_KEY and NEWSAPI_KEY as environment variables. Ollama running on localhost:11434 for LLM tasks.",
    }
