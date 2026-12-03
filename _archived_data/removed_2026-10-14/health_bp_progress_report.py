@health_bp.get("/agents/progress-report")
def agents_progress_report():
    """Get comprehensive agent progress report with all statistics."""
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Total conviction records (Agent 5 research executions)
        cursor.execute("SELECT COUNT(*) as total FROM conviction_history")
        total_records = cursor.fetchone()["total"]

        # Agent research model performance
        cursor.execute("""
            SELECT
              'Screening' as model,
              COUNT(*) as executions,
              ROUND(AVG(screening_score), 1) as avg_score,
              ROUND(MIN(screening_score), 1) as min_score,
              ROUND(MAX(screening_score), 1) as max_score
            FROM conviction_history
            UNION ALL
            SELECT
              'DCF',
              COUNT(*),
              ROUND(AVG(dcf_score), 1),
              ROUND(MIN(dcf_score), 1),
              ROUND(MAX(dcf_score), 1)
            FROM conviction_history
            UNION ALL
            SELECT
              'Quality',
              COUNT(*),
              ROUND(AVG(quality_score), 1),
              ROUND(MIN(quality_score), 1),
              ROUND(MAX(quality_score), 1)
            FROM conviction_history
            UNION ALL
            SELECT
              'Technical',
              COUNT(*),
              ROUND(AVG(technical_score), 1),
              ROUND(MIN(technical_score), 1),
              ROUND(MAX(technical_score), 1)
            FROM conviction_history
        """)
        research_models = [dict(row) for row in cursor.fetchall()]

        # Alert statistics
        cursor.execute("""
            SELECT
              alert_type,
              COUNT(*) as count,
              MAX(timestamp) as last_alert
            FROM alerts
            GROUP BY alert_type
        """)
        alerts_by_type = [dict(row) for row in cursor.fetchall()]

        # Conviction distribution
        cursor.execute("""
            SELECT
              CASE
                WHEN conviction_score >= 70 THEN 'BUY (≥70%)'
                WHEN conviction_score >= 40 THEN 'HOLD (40-70%)'
                ELSE 'SELL (<40%)'
              END as signal,
              COUNT(*) as count,
              ROUND(AVG(conviction_score), 1) as avg_conviction
            FROM conviction_history
            GROUP BY signal
            ORDER BY avg_conviction DESC
        """)
        conviction_distribution = [dict(row) for row in cursor.fetchall()]

        # Top performing stocks from focused 15-stock watchlist (latest conviction)
        cursor.execute("""
            SELECT
              sm.symbol,
              ROUND(ch.conviction_score, 1) as avg_conviction,
              COUNT(DISTINCT DATE(ch2.timestamp)) as cycles,
              ROUND(MAX(ch2.conviction_score), 1) as peak,
              ROUND(MIN(ch2.conviction_score), 1) as low
            FROM stocks_master sm
            INNER JOIN (
              SELECT symbol, conviction_score, timestamp,
                     ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY timestamp DESC) as rn
              FROM conviction_history
            ) ch ON sm.symbol = ch.symbol AND ch.rn = 1
            LEFT JOIN conviction_history ch2 ON sm.symbol = ch2.symbol
            WHERE sm.symbol IN ('NAUKRI','BAJFINANCE','ICICIBANK','HAL','BEL','CHOLAFIN','IEX','WAAREEENER','POLICYBZR','IONEXCHANG','LT','MCX','LALPATHLAB','DATAPATTNS','NETWEB')
            GROUP BY sm.symbol
            ORDER BY ch.conviction_score DESC
            LIMIT 15
        """)
        top_stocks = [dict(row) for row in cursor.fetchall()]

        # Recent execution timeline
        cursor.execute("""
            SELECT
              DATE(timestamp) as date,
              COUNT(DISTINCT symbol) as stocks_analyzed,
              ROUND(AVG(conviction_score), 1) as avg_conviction,
              COUNT(*) as total_executions
            FROM conviction_history
            GROUP BY DATE(timestamp)
            ORDER BY date DESC
            LIMIT 7
        """)
        execution_timeline = [dict(row) for row in cursor.fetchall()]

        conn.close()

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
                "alerts": {
                    "by_type": alerts_by_type,
                    "distribution": conviction_distribution
                },
                "top_stocks": top_stocks,
                "execution_timeline": execution_timeline,
            }
        }

    except Exception as e:
        logger.error(f"Progress report failed: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }
