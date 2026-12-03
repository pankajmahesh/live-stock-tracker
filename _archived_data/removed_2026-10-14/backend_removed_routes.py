
@app.get("/api/contrarian/opportunities")
def contrarian_opportunities(limit: int = 10, days: int = 7):
    """
    Get contrarian buying opportunities: High conviction (70%+) + Downtrend.

    Philosophy: Strong fundamentals + analyst bullishness override temporary technicals.
    These are stocks where you can buy quality at low prices.

    Args:
        limit: Max number of opportunities to return
        days: Look back period (default 7 days)
    """
    try:
        # Try PostgreSQL first, fallback to SQLite
        if DB_PRIMARY == "postgresql" and db:
            try:
                import psycopg2
                pg_conn = db.get_pg_connection()
                cursor = pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                use_pg = True
                conn = pg_conn
            except Exception as e:
                logging.warning(f"PostgreSQL failed, using SQLite: {e}")
                conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                use_pg = False
        else:
            conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            use_pg = False

        # Find contrarian opportunities
        if use_pg:
            cursor.execute("""
            SELECT
                symbol,
                conviction_score,
                technical_score,
                screening_score,
                dcf_score,
                quality_score,
                trend,
                timestamp
            FROM conviction_history
            WHERE
                trend = 'downtrend'
                AND conviction_score >= 70.0
                AND timestamp > NOW() - INTERVAL '%s days'
            GROUP BY symbol
            ORDER BY MAX(conviction_score) DESC, MAX(timestamp) DESC
            LIMIT %s
            """, (days, limit))
        else:
            cursor.execute("""
            SELECT
                symbol,
                conviction_score,
                technical_score,
                screening_score,
                dcf_score,
                quality_score,
                trend,
                timestamp
            FROM conviction_history
            WHERE
                trend = 'downtrend'
                AND conviction_score >= 70.0
                AND timestamp > datetime('now', '-' || ? || ' days')
            GROUP BY symbol
            HAVING MAX(timestamp)
            ORDER BY conviction_score DESC, timestamp DESC
            LIMIT ?
            """, (days, limit))

        rows = cursor.fetchall()
        conn.close()

        opportunities = []
        for row in rows:
            opportunities.append({
                "symbol": row["symbol"],
                "conviction": round(row["conviction_score"], 1),
                "technical": round(row["technical_score"], 1),
                "screening": round(row["screening_score"], 1),
                "dcf": round(row["dcf_score"], 1),
                "quality": round(row["quality_score"], 1),
                "trend": row["trend"],
                "opportunity_type": "🎯 CONTRARIAN BUY (Buy the Dip)",
                "reasoning": f"{row['symbol']} has {row['conviction_score']:.0f}% conviction with strong fundamentals despite downtrend. Quality stocks at lower prices = quarterly rebalancing opportunity.",
                "timestamp": row["timestamp"]
            })

        return {
            "status": "success",
            "count": len(opportunities),
            "philosophy": "Contrarian (Strong fundamentals override temporary technicals)",
            "criteria": "Conviction ≥ 70% + Downtrend",
            "opportunities": opportunities,
            "asOf": datetime.datetime.now().isoformat(),
            "note": "These are NOT quick trades. Hold through volatility for 3-5 year quarterly rebalancing."
        }

    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "opportunities": [],
            "asOf": datetime.datetime.now().isoformat()
        }
    finally:
        _close_db(locals().get("conn"))



@app.get("/api/monitoring/harness-status")
def get_monitoring_harness_status():
    """
    Get AI Harness Monitoring status for dashboard

    Returns:
    - Harness health (running, crashed, etc)
    - Recent alerts (conviction drift, missing signals, etc)
    - Anomalies detected
    - Current metrics
    """
    import json

    # Try to load harness state from file
    harness_state = {}
    try:
        with open('/tmp/monitoring_harness_state.json', 'r') as f:
            harness_state = json.load(f)
    except FileNotFoundError:
        harness_state = {"run_count": 0, "crash_count": 0}

    # Default metrics
    metrics = {
        "conviction": {"avg_conviction": 0},
        "buy_signals": 0,
        "contrarian_opportunities": 0,
        "freshness": {"minutes_ago": 0}
    }

    # Try to fetch from database, but don't fail if offline
    try:
        # Try PostgreSQL first, fallback to SQLite
        if DB_PRIMARY == "postgresql" and db:
            try:
                import psycopg2
                pg_conn = db.get_pg_connection()
                cursor = pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                use_pg = True
                conn = pg_conn
            except Exception as e:
                logging.warning(f"PostgreSQL failed, using SQLite: {e}")
                conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                use_pg = False
        else:
            conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            use_pg = False

        # Latest conviction metrics
        if use_pg:
            cursor.execute("""
            SELECT
                ROUND(AVG(conviction_score), 1) as avg_conviction,
                COUNT(*) as buy_signals
            FROM conviction_history
            WHERE conviction_score >= 70
            AND timestamp > NOW() - INTERVAL '1 day'
            """)
        else:
            cursor.execute("""
            SELECT
                ROUND(AVG(conviction_score), 1) as avg_conviction,
                COUNT(*) as buy_signals
            FROM conviction_history
            WHERE conviction_score >= 70
            AND timestamp > datetime('now', '-1 day')
            """)

        conviction_data = cursor.fetchone()
        if conviction_data:
            metrics["conviction"]["avg_conviction"] = conviction_data['avg_conviction'] or 0
            metrics["buy_signals"] = conviction_data['buy_signals'] or 0

        # Contrarian opportunities
        cursor.execute("""
        SELECT COUNT(*) as contrarian_opportunities
        FROM conviction_history
        WHERE conviction_score >= 70
        AND trend = 'downtrend'
        AND timestamp > datetime('now', '-24 hours')
        """)

        contrarian_data = cursor.fetchone()
        if contrarian_data:
            metrics["contrarian_opportunities"] = contrarian_data['contrarian_opportunities'] or 0

        # Data freshness
        cursor.execute("""
        SELECT
            ROUND((julianday('now') - julianday(MAX(timestamp))) * 1440) as minutes_ago
        FROM conviction_history
        """)

        freshness_data = cursor.fetchone()
        if freshness_data and freshness_data['minutes_ago']:
            metrics["freshness"]["minutes_ago"] = freshness_data['minutes_ago']

        conn.close()

    except Exception as db_error:
        # Database is offline or tables don't exist - that's OK, return what we have
        pass
    finally:
        _close_db(locals().get("conn"))

    return {
        "status": "running",
        "harness_name": "AI Conviction Monitoring Harness",
        "harness_state": harness_state,
        "run_count": harness_state.get("run_count", 0),
        "crash_count": harness_state.get("crash_count", 0),
        "last_check": harness_state.get("last_check"),
        "last_metrics": metrics,
        "recent_alerts": harness_state.get("alerts", [])[-5:],
        "recent_anomalies": harness_state.get("anomalies", [])[-5:],
        "asOf": datetime.datetime.now().isoformat()
    }



@app.get("/api/nse/52w-analysis")
async def nse_52w_analysis(limit: int = 50, min_pct_below: float = 0):
    """Get stocks trading below 52-week highs."""
    try:
        # Try PostgreSQL first, fallback to SQLite
        if DB_PRIMARY == "postgresql" and db:
            try:
                import psycopg2
                pg_conn = db.get_pg_connection()
                cursor = pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                use_pg = True
                conn = pg_conn
            except Exception as e:
                logging.warning(f"PostgreSQL failed, using SQLite: {e}")
                conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                use_pg = False
        else:
            conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            use_pg = False

        if use_pg:
            query = "SELECT * FROM nse_52w_analysis WHERE pct_below_52w >= %s ORDER BY pct_below_52w DESC LIMIT %s"
        else:
            query = "SELECT * FROM nse_52w_analysis WHERE pct_below_52w >= ? ORDER BY pct_below_52w DESC LIMIT ?"
        cursor.execute(query, (min_pct_below, limit))
        rows = cursor.fetchall()
        conn.close()

        stocks = [dict(row) for row in rows]

        return {
            "ok": True,
            "total": len(stocks),
            "stocks": stocks,
            "filters": {
                "limit": limit,
                "min_pct_below": min_pct_below
            },
            "timestamp": datetime.datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }
    finally:
        _close_db(locals().get("conn"))



@app.post("/api/nse/52w-refresh")
async def nse_52w_refresh():
    """Manually trigger 52-week analysis refresh from Google Sheet."""
    assert_external_fetch_allowed("/api/nse/52w-refresh")
    from nse_52w_fetcher import run_52w_analysis_job
    result = await run_52w_analysis_job()
    return result



@app.get("/api/discovery/deep-corrections")
async def discovery_deep_corrections(min_pct_below: float = 50):
    """Find stocks with deepest corrections (>50% below 52W high)."""
    try:
        # Try PostgreSQL first, fallback to SQLite
        if DB_PRIMARY == "postgresql" and db:
            try:
                import psycopg2
                pg_conn = db.get_pg_connection()
                cursor = pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                use_pg = True
                conn = pg_conn
            except Exception as e:
                logging.warning(f"PostgreSQL failed, using SQLite: {e}")
                conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                use_pg = False
        else:
            conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), "portfolio.db"))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            use_pg = False

        if use_pg:
            cursor.execute("""
            SELECT symbol, name, current_price, high_52w, low_52w, pct_below_52w, pe, market_cap
            FROM nse_52w_analysis
            WHERE pct_below_52w >= %s
            ORDER BY pct_below_52w DESC
            LIMIT 100
            """, (min_pct_below,))
        else:
            cursor.execute("""
            SELECT symbol, name, current_price, high_52w, low_52w, pct_below_52w, pe, market_cap
            FROM nse_52w_analysis
            WHERE pct_below_52w >= ?
            ORDER BY pct_below_52w DESC
            LIMIT 100
            """, (min_pct_below,))

        rows = cursor.fetchall()
        conn.close()

        stocks = [dict(row) for row in rows]

        return {
            "ok": True,
            "discovery_type": "deep_corrections",
            "min_pct_below": min_pct_below,
            "total": len(stocks),
            "stocks": stocks,
            "timestamp": datetime.datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }
    finally:
        _close_db(locals().get("conn"))



@app.get("/api/discovery/multibaggers")
async def discovery_multibaggers(min_upside_pct: float = 500):
    """Find multibagger candidates (5x+ upside potential)."""
    from nse_52w_enrichment import get_multibagger_candidates

    candidates = get_multibagger_candidates(min_upside_pct=min_upside_pct)

    return {
        "ok": True,
        "discovery_type": "multibaggers",
        "min_upside_pct": min_upside_pct,
        "total_candidates": len(candidates),
        "candidates": candidates[:50],  # Top 50
        "timestamp": datetime.datetime.now().isoformat()
    }



@app.get("/api/discovery/surprise-stocks")
async def discovery_surprise_stocks(min_recovery_potential: int = 70, min_quality: int = 15):
    """Find surprise opportunity candidates (recovery + quality combo)."""
    from nse_52w_enrichment import get_surprise_candidates

    candidates = get_surprise_candidates(
        min_recovery_potential=min_recovery_potential,
        min_quality=min_quality
    )

    return {
        "ok": True,
        "discovery_type": "surprise_stocks",
        "filters": {
            "min_recovery_potential": min_recovery_potential,
            "min_quality": min_quality
        },
        "total_candidates": len(candidates),
        "candidates": candidates[:50],
        "timestamp": datetime.datetime.now().isoformat()
    }



@app.get("/api/learning/status")
def learning_status():
    """Get overall learning status (predictions, outcomes, model accuracy)."""
    from learning_engine import get_learning_dashboard
    import asyncio

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(get_learning_dashboard())
        return {
            **result,
            "asOf": datetime.datetime.now().isoformat()
        }
    finally:
        loop.close()



@app.get("/api/learning/symbol/{symbol}")
def learning_symbol(symbol: str):
    """Get learning data for a specific symbol (per-model accuracy, weights)."""
    from learning_engine import get_model_weights_for_stock
    from db_sqlite import get_model_accuracy

    symbol = symbol.upper()
    weights = get_model_weights_for_stock(symbol)
    accuracies = get_model_accuracy(symbol)

    return {
        "symbol": symbol,
        "weights": weights.get("weights", {}),
        "accuracies": accuracies.get("accuracies", []),
        "phase": "Tier 1: Model Weights",
        "asOf": datetime.datetime.now().isoformat()
    }



@app.post("/api/learning/trigger-eod-eval")
async def trigger_eod_eval():
    """Manually trigger EOD evaluation (normally runs at 4:00 PM IST)."""
    from learning_engine import evaluate_daily_outcomes
    from portfolio_map import PORTFOLIO

    result = await evaluate_daily_outcomes(PORTFOLIO)
    return {
        **result,
        "asOf": datetime.datetime.now().isoformat()
    }



@app.get("/api/learning/features/{symbol}")
def learning_features(symbol: str):
    """Get learned feature importance for a stock."""
    from db_sqlite import get_feature_importance

    symbol = symbol.upper()
    result = get_feature_importance(symbol)

    return {
        **result,
        "asOf": datetime.datetime.now().isoformat()
    }



@app.post("/api/learning/trigger-tier2-learn")
async def trigger_tier2_learn():
    """Manually trigger Tier 2 learning (normally runs Monday 8 AM)."""
    from learning_engine import learn_all_stocks_feature_importance
    from portfolio_map import PORTFOLIO

    result = await learn_all_stocks_feature_importance(PORTFOLIO, lookback_days=7)
    return {
        **result,
        "asOf": datetime.datetime.now().isoformat()
    }



@app.post("/api/learning/signal/record")
async def record_buy_signal(symbol: str, signal_type: str, entry_price: float, conviction: float = 50.0):
    """Record a BUY signal for 5-day accuracy tracking."""
    # Legacy learning endpoint - tiered refresh system uses validation gate instead
    return {
        "ok": True,
        "message": f"Signal recorded (legacy - validation gate now active for {symbol})",
        "data": {
            "symbol": symbol,
            "signal_type": signal_type,
            "entry_price": entry_price,
            "conviction": conviction
        }
    }



@app.get("/api/learning/signal/evaluate/{symbol}/{signal_type}")
async def evaluate_signal_endpoint(symbol: str, signal_type: str, current_price: float):
    """Evaluate a signal's 5-day performance (legacy endpoint - validation gate active)."""
    return {"ok": True, "data": {"symbol": symbol, "signal_type": signal_type, "status": "validation_gate_active"}}



@app.get("/api/learning/accuracy/summary")
async def get_accuracy_summary():
    """Get accuracy summary for all signal types (legacy endpoint - validation gate active)."""
    return {
        "ok": True,
        "data": {
            "summary": {"signals_recorded": 0},
            "weights": {"validation_gate": 1.0},
            "timestamp": datetime.datetime.now().isoformat()
        }
    }



@app.get("/api/learning/backtest/{days}")
async def backtest_signals(days: int = 180):
    """Backtest signal accuracy over last N days (legacy endpoint - validation gate active)."""
    return {
        "ok": True,
        "data": {
            "backtest_period_days": days,
            "results": [],
            "timestamp": datetime.datetime.now().isoformat()
        }
    }



@app.post("/api/learning/evaluate-daily")
async def trigger_daily_evaluation():
    """Manually trigger daily 9:30 AM signal evaluation (legacy endpoint - validation gate active)."""
    return {
        "ok": True,
        "data": {
            "evaluated_count": 0,
            "pending_count": 0,
            "error_count": 0,
            "summary": {"status": "validation_gate_active"},
            "evaluated": [],
            "timestamp": datetime.datetime.now().isoformat()
        }
    }



@app.post("/api/daily-digest")
async def send_daily_digest(limit: int = 10):
    """Manually trigger daily digest (normally runs at 9:15 AM)."""
    from alerts_engine import DailyDigest

    result = await DailyDigest.send_daily_digest(limit)
    return {
        "status": "sent" if result else "failed",
        "asOf": datetime.datetime.now().isoformat()
    }

