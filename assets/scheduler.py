"""
Scheduler for the 15-minute multi-agent workflow.
Runs every 15 minutes during Indian market hours (Mon–Fri, 9:15am–3:30pm IST).
Self-healing: max_instances=1 + coalesce=True prevents overlapping cycles.

PHASE 1 TASKS (Sep 22-29): Data collection, Tier 2 learning, signal validation
"""
import asyncio
import logging
import subprocess
import json
import os
from datetime import datetime
from pytz import timezone as tz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

# Absolute path so the DB is found regardless of the working directory

# Archived modules removed - tiered refresh system replaces agent manager and learning
PHASE3_LEARNING_AVAILABLE = False

logger = logging.getLogger(__name__)
scheduler = None

# IST timezone for market-hours check
IST = tz("Asia/Kolkata")

# Market hours: 9:15am–3:30pm IST, Mon–Fri
MARKET_OPEN_HOUR = 9
MARKET_OPEN_MINUTE = 15
MARKET_CLOSE_HOUR = 15
MARKET_CLOSE_MINUTE = 30


def _within_market_hours() -> bool:
    """Check if current time is within Indian market hours."""
    now = datetime.now(IST)
    is_weekday = now.weekday() < 5  # Mon=0, Fri=4
    is_within_hours = (
        (now.hour > MARKET_OPEN_HOUR or
         (now.hour == MARKET_OPEN_HOUR and now.minute >= MARKET_OPEN_MINUTE))
        and
        (now.hour < MARKET_CLOSE_HOUR or
         (now.hour == MARKET_CLOSE_HOUR and now.minute < MARKET_CLOSE_MINUTE))
    )
    return is_weekday and is_within_hours


def scheduled_cycle_sync(portfolio: dict) -> dict:
    """
    Execute one portfolio workflow cycle (sync wrapper for BackgroundScheduler).
    BackgroundScheduler runs in a thread, so we create a new event loop
    and run the async function in it.
    """
    try:
        if not _within_market_hours():
            logger.info("Skipping cycle: outside Indian market hours")
            return {"status": "skipped", "reason": "outside market hours"}

        logger.info("=" * 80)
        logger.info("Scheduled portfolio workflow cycle - archived, using tiered refresh system instead")
        return {"status": "ok", "note": "Legacy agent manager replaced by tiered refresh system"}

    except Exception as e:
        logger.exception(f"❌ Unhandled error in scheduled cycle: {e}")
        return {"status": "error", "error": str(e)}


async def scheduled_eod_evaluation_async(portfolio: dict) -> dict:
    """
    Execute EOD evaluation - archived (learning engine removed).
    """
    logger.info("🔍 EOD evaluation - legacy learning engine archived")
    return {"status": "ok", "note": "Legacy learning engine replaced by validation gate"}


def scheduled_eod_evaluation_sync(portfolio: dict) -> dict:
    """
    Sync wrapper for EOD evaluation job (runs in BackgroundScheduler thread).
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(scheduled_eod_evaluation_async(portfolio))
            return result
        finally:
            loop.close()
    except Exception as e:
        logger.exception(f"❌ EOD evaluation error: {e}")
        return {"status": "error", "error": str(e)}


async def scheduled_tier2_learning_async(portfolio: dict) -> dict:
    """Tier 2 Learning - legacy learning engine archived."""
    logger.info("🔍 Tier 2 learning - legacy learning engine archived")
    return {"ok": True, "status": "archived", "note": "Replaced by validation gate system"}


def scheduled_tier2_learning_sync(portfolio: dict) -> dict:
    """
    Sync wrapper for Tier 2 learning job (runs in BackgroundScheduler thread).
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(scheduled_tier2_learning_async(portfolio))
            return result
        finally:
            loop.close()
    except Exception as e:
        logger.exception(f"❌ Tier 2 learning error: {e}")
        return {"status": "error", "error": str(e)}


async def scheduled_phase3_learning_async() -> dict:
    """Phase 3 Learning - legacy sector learning archived."""
    logger.info("🌍 Phase 3 sector learning - legacy module archived")
    return {"ok": True, "status": "archived", "note": "Replaced by validation gate system"}


def scheduled_phase3_learning_sync() -> dict:
    """Sync wrapper for Phase 3 learning job."""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(scheduled_phase3_learning_async())
            return result
        finally:
            loop.close()
    except Exception as e:
        logger.exception(f"❌ Phase 3 learning error: {e}")
        return {"ok": False, "error": str(e)}


def scheduled_ollama_cleanup() -> dict:
    """
    Hourly Ollama memory monitor.
    Does NOT delete models - they stay on disk for manual Ollama UI access.
    Keep-alive setting (OLLAMA_KEEP_ALIVE=5m) auto-unloads from RAM.
    """
    try:
        logger.info("🔍 Monitoring Ollama memory (keep-alive handles unloading)...")

        # Just log current memory status
        result = subprocess.run(
            ["ps", "aux"],
            capture_output=True,
            text=True,
            timeout=5
        )

        for line in result.stdout.split("\n"):
            if "ollama" in line.lower() and "grep" not in line and "llama-server" in line:
                parts = line.split()
                if len(parts) >= 6:
                    cpu = float(parts[2])
                    memory_mb = float(parts[5]) / 1024
                    logger.info(f"Ollama memory: {memory_mb:.1f}MB, CPU: {cpu:.1f}%")

                    if memory_mb > 10000:  # 10GB threshold
                        logger.warning(f"⚠️ Memory high: {memory_mb:.1f}MB (keep-alive will unload)")

                    return {
                        "status": "ok",
                        "memory_mb": memory_mb,
                        "cpu_percent": cpu,
                        "note": "Keep-alive (5m) auto-unloads. Models stay on disk."
                    }

        logger.info("✅ Memory check complete (keep-alive auto-management active)")
        return {"status": "ok", "note": "Keep-alive auto-management active"}

    except Exception as e:
        logger.exception(f"❌ Ollama monitor failed: {e}")
        return {"status": "error", "error": str(e)}


def start_scheduler(portfolio: dict) -> bool:
    """
    Initialize and start the BackgroundScheduler.
    BackgroundScheduler runs jobs in a thread pool (doesn't conflict with FastAPI's event loop).
    Registers:
    1. 15-minute portfolio cycle (9:15am–3:30pm IST, Mon–Fri)
    2. EOD evaluation job (4:00 PM IST daily, Mon–Fri)
    Returns True if successful.
    """
    global scheduler

    try:
        scheduler = BackgroundScheduler(timezone=IST)

        # Job 1: 15-minute portfolio cycle (Mon–Fri, 9:00am–3:30pm IST)
        trigger_cycle = CronTrigger(
            day_of_week="mon-fri",
            hour="9-15",
            minute="0,15,30,45",
            timezone=IST
        )

        scheduler.add_job(
            func=scheduled_cycle_sync,
            args=(portfolio,),
            trigger=trigger_cycle,
            id="portfolio_agent_cycle",
            name="Portfolio Multi-Agent Workflow (15min)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job: Google Sheet import every 30 seconds (prices, volume, market cap, 52-week range)
        from pg_sheet_import import scheduled_sheet_import_pg as scheduled_sheet_import
        scheduler.add_job(
            func=scheduled_sheet_import,
            trigger=CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*", second="0,30", timezone=IST),
            id="sheet_import_job",
            name="Google Sheet import (every 30 seconds, market hours)",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            next_run_time=datetime.now(IST),
        )

# DISABLED: Using ONLY Google Sheets as data source
        # Tier 1, 2, 3 refresh jobs disabled in favor of Google Sheets

        # DISABLED: Tier 3 Refresh - Using ONLY Google Sheets as data source

        # Job 2: EOD evaluation (4:00 PM IST daily, Mon–Fri)
        # Evaluates outcomes 30 min after market close
        trigger_eod = CronTrigger(
            day_of_week="mon-fri",
            hour=16,
            minute=0,
            timezone=IST
        )

        scheduler.add_job(
            func=scheduled_eod_evaluation_sync,
            args=(portfolio,),
            trigger=trigger_eod,
            id="eod_evaluation_job",
            name="Tier 1 Learning: EOD Outcome Evaluation",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # ========== ENRICHMENT SCHEDULER ==========
        # Job 2.5: Top15 Conviction Enrichment (Daily 10:00 AM)
        # Enrich core 15 stocks with Ollama conviction engine for BUY/HOLD/SELL signals
        trigger_enrich_top15 = CronTrigger(
            day_of_week="mon-fri",
            hour=10,
            minute=0,
            timezone=IST
        )

        def scheduled_enrichment_top15():
            try:
                import requests
                logger.info("🎯 Starting Top15 Conviction Enrichment (15 stocks)...")
                response = requests.post(
                    f"{os.environ['BACKEND_INTERNAL_URL'].rstrip('/')}/api/enrichment/conviction",
                    params={'limit': 15},
                    timeout=600
                )
                result = response.json()
                if result.get('ok', False):
                    logger.info(f"✅ Top15 enrichment complete: {result.get('stocks_enriched', 0)}/15, avg {result.get('avg_conviction', 0):.0f}%")
                else:
                    logger.warning(f"⚠️ Top15 enrichment issue: {result.get('error', 'Unknown error')}")
                return result
            except Exception as e:
                logger.error(f"❌ Top15 enrichment failed: {str(e)[:100]}")
                return {"ok": False, "error": str(e)}

        scheduler.add_job(
            func=scheduled_enrichment_top15,
            trigger=trigger_enrich_top15,
            id="enrichment_top15_job",
            name="Top15 Conviction Enrichment (Daily 10:00 AM)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 2.7: Legacy36 Conviction Enrichment (3x Weekly: Mon, Wed, Fri at 10:30 AM)
        # Enrich legacy holdings with conviction scores
        trigger_enrich_legacy = CronTrigger(
            day_of_week="mon,wed,fri",
            hour=10,
            minute=30,
            timezone=IST
        )

        def scheduled_enrichment_legacy():
            try:
                import requests
                logger.info("🎯 Starting Legacy36 Conviction Enrichment (36 stocks)...")
                response = requests.post(
                    f"{os.environ['BACKEND_INTERNAL_URL'].rstrip('/')}/api/enrichment/conviction",
                    params={'limit': 36},
                    timeout=900
                )
                result = response.json()
                if result.get('ok', False):
                    logger.info(f"✅ Legacy36 enrichment complete: {result.get('stocks_enriched', 0)}/36, avg {result.get('avg_conviction', 0):.0f}%")
                else:
                    logger.warning(f"⚠️ Legacy36 enrichment issue: {result.get('error', 'Unknown error')}")
                return result
            except Exception as e:
                logger.error(f"❌ Legacy36 enrichment failed: {str(e)[:100]}")
                return {"ok": False, "error": str(e)}

        scheduler.add_job(
            func=scheduled_enrichment_legacy,
            trigger=trigger_enrich_legacy,
            id="enrichment_legacy36_job",
            name="Legacy36 Conviction Enrichment (3x Weekly)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 2.9: General Stocks Enrichment (Weekly Sunday 8:00 AM)
        # Enrich remaining stocks to build conviction baseline across all 1,032 stocks
        trigger_enrich_general = CronTrigger(
            day_of_week="sun",
            hour=8,
            minute=0,
            timezone=IST
        )

        def scheduled_enrichment_general():
            try:
                import requests
                logger.info("🎯 Starting General Stocks Enrichment (100 stocks)...")
                response = requests.post(
                    f"{os.environ['BACKEND_INTERNAL_URL'].rstrip('/')}/api/enrichment/conviction",
                    params={'limit': 100},
                    timeout=1200
                )
                result = response.json()
                if result.get('ok', False):
                    logger.info(f"✅ General enrichment complete: {result.get('stocks_enriched', 0)}/100, avg {result.get('avg_conviction', 0):.0f}%")
                else:
                    logger.warning(f"⚠️ General enrichment issue: {result.get('error', 'Unknown error')}")
                return result
            except Exception as e:
                logger.error(f"❌ General enrichment failed: {str(e)[:100]}")
                return {"ok": False, "error": str(e)}

        scheduler.add_job(
            func=scheduled_enrichment_general,
            trigger=trigger_enrich_general,
            id="enrichment_general_job",
            name="General Stocks Enrichment (Weekly Sunday)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 3: Tier 2 Learning - Feature Importance (8:00 AM Monday)
        # Runs after sufficient Tier 1 data (≥35 samples per stock)
        trigger_tier2 = CronTrigger(
            day_of_week="mon",
            hour=8,
            minute=0,
            timezone=IST
        )

        scheduler.add_job(
            func=scheduled_tier2_learning_sync,
            args=(portfolio,),
            trigger=trigger_tier2,
            id="tier2_learning_job",
            name="Tier 2 Learning: Feature Importance (Weekly)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 3.5: Tier 1 Earnings Refresh (8:30 AM daily, Mon-Fri)
        trigger_earnings = CronTrigger(
            day_of_week="mon-fri",
            hour=8,
            minute=30,
            timezone=IST
        )

        def scheduled_earnings_refresh_sync():
            try:
                import asyncio
                from agent6_earnings_fetcher_real import scheduled_earnings_refresh_tier1

                result = asyncio.run(scheduled_earnings_refresh_tier1())
                logger.info(f"Earnings refresh: {result}")
                return result
            except Exception as e:
                logger.exception(f"❌ Earnings refresh failed: {e}")
                return {"status": "error", "error": str(e)}

        scheduler.add_job(
            func=scheduled_earnings_refresh_sync,
            trigger=trigger_earnings,
            id="earnings_refresh_job",
            name="Tier 1 Earnings Refresh (Daily 8:30 AM)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 4: Ollama Memory Cleanup (hourly)
        scheduler.add_job(
            func=scheduled_ollama_cleanup,
            trigger="interval",
            hours=1,
            id="ollama_cleanup_job",
            name="Ollama Memory Cleanup (Hourly)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 6: Phase 3 Learning - Sector Patterns (daily, 8:30 AM IST)
        # Learns sector-specific weights after Day 7 of data collection
        if PHASE3_LEARNING_AVAILABLE:
            scheduler.add_job(
                func=scheduled_phase3_learning_sync,
                trigger="cron",
                hour=8,
                minute=30,
                day_of_week="mon-fri",
                timezone=IST,
                id="phase3_sector_learning",
                name="Phase 3: Sector Pattern Learning (Daily 8:30 AM)",
                replace_existing=True,
                max_instances=1,
                coalesce=True
            )

        # Job 6.5: Signal Accuracy Learning (daily, 9:30 AM IST)
        # Evaluates 5-day signal accuracy and boosts weights of high-accuracy signals
        def scheduled_signal_accuracy_learning():
            try:
                from signal_accuracy_learner import SignalAccuracyLearner
                logger.info("📊 Starting Signal Accuracy Learning (5-day evaluation)...")

                learner = SignalAccuracyLearner()

                # Fetch current prices for all pending signals
                def get_price(symbol: str) -> float:
                    try:
                        import yfinance as yf
                        ticker = yf.Ticker(f"{symbol}.NS")
                        return ticker.info.get("currentPrice") or ticker.info.get("regularMarketPrice")
                    except:
                        return None

                results = learner.run_daily_evaluation(price_fetcher_func=get_price)

                evaluated = len(results.get("evaluated", []))
                pending = len(results.get("pending", []))
                summary = results.get("summary", {})

                # Log accuracy report
                accuracy_report = []
                for signal_type, stats in summary.items():
                    accuracy_pct = stats.get("accuracy_pct", 0)
                    multiplier = stats.get("weight_multiplier", 1.0)
                    accuracy_report.append(
                        f"{signal_type}: {accuracy_pct:.1f}% ({stats['accurate_signals']}/{stats['total_signals']}) → {multiplier:.2f}x"
                    )

                logger.info(f"✅ Signal accuracy learning complete:")
                logger.info(f"   Evaluated: {evaluated} signals | Pending: {pending}")
                for line in accuracy_report:
                    logger.info(f"   {line}")

                return {"status": "ok", "evaluated": evaluated, "pending": pending, "summary": summary}
            except Exception as e:
                logger.exception(f"❌ Signal accuracy learning failed: {e}")
                return {"status": "error", "error": str(e)}

        scheduler.add_job(
            func=scheduled_signal_accuracy_learning,
            trigger="cron",
            hour=9,
            minute=30,
            day_of_week="mon-fri",
            timezone=IST,
            id="signal_accuracy_learning",
            name="Signal Accuracy Learning: 5-Day Evaluation (Daily 9:30 AM)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 7: Stock Discovery Engine (daily, 7:30 AM IST)
        # Scans NSE for quality opportunities outside current portfolio
        # Powers Surprise tab with real stock screening
        async def scheduled_discovery_async() -> dict:
            try:
                from discovery_engine import run_discovery_cycle
                logger.info("🔍 Starting Stock Discovery Engine...")
                result = await run_discovery_cycle()
                logger.info(f"✅ Discovery cycle complete: {len(result) if result else 0} opportunities found")
                return {"status": "ok", "opportunities": len(result) if result else 0}
            except ImportError:
                logger.warning("Discovery engine module not available (optional)")
                return {"status": "skipped", "reason": "module_not_available"}
            except Exception as e:
                logger.exception(f"❌ Discovery cycle failed: {e}")
                return {"status": "error", "error": str(e)}

        def scheduled_discovery_sync() -> dict:
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    result = loop.run_until_complete(scheduled_discovery_async())
                    return result
                finally:
                    loop.close()
            except Exception as e:
                logger.exception(f"❌ Discovery job error: {e}")
                return {"status": "error", "error": str(e)}

        scheduler.add_job(
            func=scheduled_discovery_sync,
            trigger="cron",
            hour=7,
            minute=30,
            day_of_week="mon-fri",
            timezone=IST,
            id="stock_discovery_job",
            name="Stock Discovery Engine (Daily 7:30 AM)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 8: Portfolio Rebalancing - legacy agent archived
        def scheduled_rebalancing_sync() -> dict:
            logger.info("🔄 Portfolio Rebalancing Agent - legacy agent archived")
            return {"status": "archived", "note": "Replaced by tiered refresh system"}

        scheduler.add_job(
            func=scheduled_rebalancing_sync,
            trigger="cron",
            hour=15,
            minute=0,
            day_of_week="mon-fri",
            timezone=IST,
            id="portfolio_rebalancing_job",
            name="Portfolio Rebalancing: Multi-factor Optimization (Daily 3:00 PM)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        # Job 9: Google Sheets Refresh (Continuous - every 5 minutes)
        # Primary data source for all stock prices and information
        # ⚠️ DISABLED: Google Sheets refresh job
        # This job was running every 5 minutes and overwriting prices with 0 values
        # if Google Sheet columns were empty. Use /api/refresh/from-google-sheets
        # endpoint manually instead when needed. The endpoint has been fixed to
        # preserve existing prices when sheet data is missing.
        # See: backend.py line 2153 for the corrected endpoint logic

        scheduler.start()
        logger.info("✅ BackgroundScheduler started:")
        logger.info("   ENRICHMENT JOBS (NEW):")
        logger.info("   ⏰ Top15: Daily 10:00 AM (15 stocks, 5-10 min)")
        logger.info("   ⏰ Legacy36: Mon/Wed/Fri 10:30 AM (36 stocks, 10-15 min)")
        logger.info("   ⏰ General100: Sunday 8:00 AM (100 stocks, 20-30 min)")
        logger.info("   ")
        logger.info("   OTHER JOBS:")
        logger.info("   ⚠️  Google Sheets refresh disabled (was corrupting prices)")
        logger.info("   (Use /api/refresh/from-google-sheets endpoint manually)")
        logger.info("   Job 1: 15-min portfolio cycles (9:15am-3:30pm IST, Mon-Fri)")
        logger.info("   Job 2: EOD evaluation at 4:00 PM IST (Mon-Fri)")
        logger.info("   Job 3: Tier 2 learning (feature importance) Monday 8:00 AM")
        logger.info("   Job 4: Ollama memory cleanup (hourly)")
        logger.info("   Job 5: Phase 1 metrics tracking (daily 4 PM IST) [Sep 22-29]")
        if PHASE3_LEARNING_AVAILABLE:
            logger.info("   Job 6: Phase 3 learning (sector patterns) daily 8:30 AM [Sep 24+]")
        logger.info("   Job 7: Stock discovery engine (opportunity scanning) daily 7:30 AM [Sep 28+]")
        logger.info("   Job 8: Portfolio Rebalancing (multi-factor optimization) daily 3:00 PM IST")
        return True

    except Exception as e:
        logger.exception(f"❌ Failed to start scheduler: {e}")
        return False


def stop_scheduler() -> bool:
    """Gracefully shut down the scheduler."""
    global scheduler

    try:
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=True)
            logger.info("✅ Scheduler shut down successfully")
        return True
    except Exception as e:
        logger.exception(f"❌ Error stopping scheduler: {e}")
        return False


def get_scheduler():
    """Get the current scheduler instance."""
    return scheduler


