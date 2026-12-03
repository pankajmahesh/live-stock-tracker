        # Job 5: Phase 1 Daily Metrics (Sep 22-29)
        # Tracks data collection progress and accuracy
        def log_phase1_metrics():
            try:
                from phase1_coordinator import Phase1Coordinator
                import asyncio

                # Use PostgreSQL as primary, fallback to SQLite
                coordinator = Phase1Coordinator(DB_FILE, portfolio)
                asyncio.run(coordinator.log_daily_metrics())
            except Exception as e:
                logger.warning(f"Phase 1 metrics logging skipped: {e}")

        scheduler.add_job(
            func=log_phase1_metrics,
            trigger="cron",
            hour=16,
            minute=0,
            day_of_week="mon-fri",
            timezone=IST,
            id="phase1_daily_metrics",
            name="Phase 1: Daily Metrics (4 PM IST)",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )



def scheduled_telegram_alerts():
    """Send BUY signal alerts to Telegram every 2 hours during market hours."""
    try:
        from telegram_alerts import TelegramAlerts
        
        alerts = TelegramAlerts()
        count = alerts.send_buy_signals(DB_FILE)
        
        if count > 0:
            logger.info(f"📤 Sent {count} BUY signal alerts to Telegram")
        else:
            logger.debug("No new BUY signals to send")
        
        return {"status": "success", "alerts_sent": count}
    except Exception as e:
        logger.error(f"Telegram alerts failed: {e}")
        return {"status": "error", "error": str(e)}
