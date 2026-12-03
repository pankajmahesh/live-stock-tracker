"""SQLite database for price history (no Docker required)."""
import sqlite3
import os
import json
from datetime import datetime, timedelta
import yfinance as yf

DB_PATH = os.path.join(os.path.dirname(__file__), "portfolio.db")


def get_db_connection():
    """Get SQLite connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database schema."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stocks (
            id INTEGER PRIMARY KEY,
            symbol TEXT UNIQUE,
            name TEXT,
            yahoo_ticker TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY,
            stock_id INTEGER,
            date TEXT,
            open REAL, high REAL, low REAL, close REAL, volume INTEGER,
            FOREIGN KEY (stock_id) REFERENCES stocks(id),
            UNIQUE(stock_id, date)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS indicators (
            id INTEGER PRIMARY KEY,
            stock_id INTEGER,
            date TEXT,
            rsi REAL, macd_line REAL, macd_signal REAL,
            bb_upper REAL, bb_middle REAL, bb_lower REAL,
            sma20 REAL, sma50 REAL, ema12 REAL,
            FOREIGN KEY (stock_id) REFERENCES stocks(id),
            UNIQUE(stock_id, date)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workflow_health (
            id INTEGER PRIMARY KEY,
            cycle_id TEXT,
            symbol TEXT,
            status TEXT,
            error TEXT,
            consecutive_failures INTEGER DEFAULT 0,
            timestamp TEXT,
            UNIQUE(cycle_id, symbol)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stocks_master (
            id INTEGER PRIMARY KEY,
            symbol TEXT UNIQUE,
            company_name TEXT,
            current_price REAL,
            day_change REAL,
            high52w REAL,
            low52w REAL,
            trend TEXT,
            volatility REAL,
            latest_insight TEXT,
            ollama_model TEXT,
            recommendation TEXT,
            confidence_score REAL,
            agent_results_json TEXT,
            updated_at TEXT,
            source TEXT,
            validation_status TEXT,
            validated_at TEXT
        )
    """)

    # Data quarantine table for rejected/disputed records
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS data_quarantine (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            payload TEXT,
            source TEXT,
            reason TEXT,
            fetched_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Earnings data table for quarterly results
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS earnings_data (
            id INTEGER PRIMARY KEY,
            symbol TEXT UNIQUE,
            revenue REAL,
            profit REAL,
            quarter_end TEXT,
            earnings_per_share REAL,
            margin REAL,
            source TEXT,
            fetched_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agent_results (
            id INTEGER PRIMARY KEY,
            cycle_id TEXT,
            symbol TEXT,
            agent_id INTEGER,
            agent_name TEXT,
            result_json TEXT,
            status TEXT,
            timestamp TEXT,
            UNIQUE(cycle_id, symbol, agent_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_news (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            cycle_id TEXT,
            title TEXT,
            source TEXT,
            relevance_score REAL,
            ranked_by TEXT,
            article_date TEXT,
            timestamp TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stock_analysis (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            cycle_id TEXT,
            trend TEXT,
            volatility REAL,
            ollama_insight TEXT,
            ollama_model TEXT,
            recommendation TEXT,
            timestamp TEXT,
            UNIQUE(symbol, cycle_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conviction_history (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            conviction_score REAL,
            technical_score REAL,
            screening_score REAL,
            dcf_score REAL,
            quality_score REAL,
            trend TEXT,
            timestamp TEXT,
            UNIQUE(symbol, timestamp)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            alert_type TEXT,
            conviction_score REAL,
            threshold REAL,
            message TEXT,
            telegram_sent INTEGER DEFAULT 0,
            timestamp TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS entry_targets (
            id INTEGER PRIMARY KEY,
            symbol TEXT,
            entry_price REAL,
            target_price REAL,
            stop_loss REAL,
            conviction_score REAL,
            volatility REAL,
            timestamp TEXT,
            UNIQUE(symbol, timestamp)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS surprise_candidates (
            id INTEGER PRIMARY KEY,
            symbol TEXT UNIQUE,
            name TEXT,
            cmp REAL,
            volume INTEGER,
            surprise_score REAL,
            fundamentals_score REAL,
            growth_score REAL,
            diversification_score REAL,
            momentum_score REAL,
            market_cap_cr REAL,
            pe_ratio REAL,
            roe_pct REAL,
            de_ratio REAL,
            research_insights TEXT,
            bull_case TEXT,
            bear_case TEXT,
            entry_target REAL,
            exit_target REAL,
            stop_loss REAL,
            research_status TEXT,
            timestamp TEXT
        )
    """)

    # === TIER 1 LEARNING TABLES ===
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agent_predictions (
            id INTEGER PRIMARY KEY,
            cycle_id TEXT NOT NULL,
            symbol TEXT NOT NULL,
            news_sentiment REAL,
            top_news_count INTEGER,
            news_model TEXT,
            predicted_direction TEXT,
            conviction_score REAL,
            analysis_insight TEXT,
            analysis_model TEXT,
            price_at_prediction REAL,
            timestamp TEXT,
            FOREIGN KEY (symbol) REFERENCES stocks_master(symbol),
            UNIQUE(cycle_id, symbol)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agent_outcomes (
            id INTEGER PRIMARY KEY,
            prediction_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            price_at_close REAL,
            price_change_pct REAL,
            direction_correct BOOLEAN,
            conviction_score REAL,
            accuracy_pct REAL,
            magnitude_error_pct REAL,
            evaluation_timestamp TEXT,
            FOREIGN KEY (prediction_id) REFERENCES agent_predictions(id),
            FOREIGN KEY (symbol) REFERENCES stocks_master(symbol)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS model_accuracy_log (
            id INTEGER PRIMARY KEY,
            model_name TEXT NOT NULL,
            symbol TEXT NOT NULL,
            total_predictions INTEGER DEFAULT 0,
            directional_correct INTEGER DEFAULT 0,
            directional_accuracy REAL,
            last_updated TEXT,
            FOREIGN KEY (symbol) REFERENCES stocks_master(symbol),
            UNIQUE(model_name, symbol)
        )
    """)

    # === TIER 2 LEARNING TABLES ===
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feature_signals (
            id INTEGER PRIMARY KEY,
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,

            news_sentiment REAL,
            news_count INTEGER,
            news_intensity REAL,

            earnings_announced BOOLEAN DEFAULT 0,
            earnings_surprise REAL,
            insider_net_buying REAL,
            analyst_buy_pct REAL,

            price_change_pct REAL,
            direction_correct BOOLEAN,

            -- Validation Gate Phase 1: Ownership Check
            ownership_pledge_ratio REAL,
            ownership_risk_level TEXT,
            ownership_adjustment REAL,

            -- Validation Gate Phase 2: Forensics Check
            forensics_account_age INTEGER,
            forensics_red_flags TEXT,
            forensics_adjustment REAL,

            -- Validation Gate Phase 3: Geo Risk Check
            geo_sector TEXT,
            geo_policy_sensitive BOOLEAN,
            geo_macro_exposure TEXT,
            geo_adjustment REAL,

            -- Validation Gate Phase 4: Credibility Check
            credibility_analyst_accuracy REAL,
            credibility_peer_momentum TEXT,
            credibility_score REAL,
            credibility_adjustment REAL,

            -- Final validation result
            validation_flags TEXT,
            final_conviction_validated REAL,
            validation_timestamp TEXT,

            timestamp TEXT,
            FOREIGN KEY (symbol) REFERENCES stocks_master(symbol),
            UNIQUE(symbol, date)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feature_importance_log (
            id INTEGER PRIMARY KEY,
            symbol TEXT NOT NULL,

            news_importance_score REAL,
            earnings_importance_score REAL,
            insider_importance_score REAL,
            analyst_importance_score REAL,
            macro_importance_score REAL,

            evaluation_period_start TEXT,
            evaluation_period_end TEXT,
            sample_count INTEGER,
            accuracy_on_features REAL,

            last_updated TEXT,
            FOREIGN KEY (symbol) REFERENCES stocks_master(symbol),
            UNIQUE(symbol, evaluation_period_end)
        )
    """)

    # Lookups by time/status on the health log were full scans (13k+ rows and growing)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_workflow_health_ts ON workflow_health(timestamp)")

    conn.commit()
    # WAL lets the scheduler write while API requests read; the setting persists in the file
    conn.execute("PRAGMA journal_mode=WAL")
    conn.close()


def migrate_add_validation_columns():
    """Add validation columns to stocks_master if they don't exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Check if columns exist
        cursor.execute("PRAGMA table_info(stocks_master)")
        columns = [row[1] for row in cursor.fetchall()]

        if "source" not in columns:
            cursor.execute("ALTER TABLE stocks_master ADD COLUMN source TEXT")
        if "validation_status" not in columns:
            cursor.execute("ALTER TABLE stocks_master ADD COLUMN validation_status TEXT")
        if "validated_at" not in columns:
            cursor.execute("ALTER TABLE stocks_master ADD COLUMN validated_at TEXT")

        conn.commit()
    except Exception as e:
        print(f"Migration warning (may be already applied): {e}")
    finally:
        conn.close()


# Run migration on import
try:
    migrate_add_validation_columns()
except Exception:
    pass


def get_stock_id(symbol: str) -> int:
    """Get stock ID by symbol."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM stocks WHERE symbol = ?", (symbol,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else None


def add_stock(symbol: str, name: str, yahoo_ticker: str):
    """Add stock to database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT OR IGNORE INTO stocks (symbol, name, yahoo_ticker) VALUES (?, ?, ?)",
            (symbol, name, yahoo_ticker)
        )
        conn.commit()
    except Exception as e:
        print(f"Error adding stock {symbol}: {e}")
    finally:
        conn.close()


def store_price_history(symbol: str, yahoo_ticker: str, period: str = "6mo"):
    """Fetch from yfinance and store in SQLite."""
    try:
        stock_id = get_stock_id(symbol)
        if not stock_id:
            return {"ok": False, "error": f"Stock {symbol} not found"}

        # Fetch data from yfinance
        df = yf.download(yahoo_ticker, period=period, progress=False)
        if df.empty:
            return {"ok": False, "error": "No data from yfinance"}

        # Flatten MultiIndex if present
        if isinstance(df.columns, df.columns.__class__):
            if hasattr(df.columns, 'droplevel'):
                df.columns = df.columns.droplevel(1)

        conn = get_db_connection()
        cursor = conn.cursor()
        inserted = 0

        for date, row in df.iterrows():
            try:
                cursor.execute(
                    """INSERT OR IGNORE INTO price_history
                       (stock_id, date, open, high, low, close, volume)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        stock_id,
                        str(date.date()),
                        float(row['Open']),
                        float(row['High']),
                        float(row['Low']),
                        float(row['Close']),
                        int(row['Volume'])
                    )
                )
                inserted += 1
            except Exception as e:
                print(f"Error inserting {date}: {e}")
                continue

        conn.commit()
        conn.close()

        return {"ok": True, "inserted": inserted, "symbol": symbol}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_price_history(symbol: str, days: int = 180) -> dict:
    """Get price history from SQLite."""
    try:
        stock_id = get_stock_id(symbol)
        if not stock_id:
            return {"ok": False, "error": f"Stock {symbol} not found"}

        since_date = (datetime.now() - timedelta(days=days)).date()

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """SELECT date, close FROM price_history
               WHERE stock_id = ? AND date >= ?
               ORDER BY date ASC""",
            (stock_id, str(since_date))
        )

        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return {"ok": False, "error": "No price history"}

        dates = [row['date'] for row in rows]
        closes = [float(row['close']) for row in rows]

        return {
            "ok": True,
            "dates": dates,
            "closes": closes,
            "prices": closes,
            "count": len(rows)
        }

    except Exception as e:
        return {"ok": False, "error": str(e)}


def record_workflow_run(cycle_id: str, symbol: str, status: str, error: str = None) -> dict:
    """Record agent workflow run result; compute & persist consecutive-failure streak."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        consecutive_failures = 0
        if status == "error":
            cursor.execute(
                "SELECT consecutive_failures FROM workflow_health WHERE symbol = ? ORDER BY timestamp DESC LIMIT 1",
                (symbol,)
            )
            row = cursor.fetchone()
            consecutive_failures = (row['consecutive_failures'] if row else 0) + 1
        else:
            consecutive_failures = 0

        cursor.execute(
            """INSERT OR REPLACE INTO workflow_health
               (cycle_id, symbol, status, error, consecutive_failures, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (cycle_id, symbol, status, error, consecutive_failures, datetime.now().isoformat())
        )

        conn.commit()
        conn.close()

        return {"ok": True, "symbol": symbol, "consecutive_failures": consecutive_failures}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def store_live_price_cache(symbol: str, price: float, day_change: float, high52w: float, low52w: float) -> dict:
    """Cache live price data for fallback when yfinance is down."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT OR REPLACE INTO workflow_health
               (cycle_id, symbol, status, error, consecutive_failures, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (f"price_cache_{symbol}", symbol, "cached", f"price={price}", 0, datetime.now().isoformat())
        )

        # Store in a simple key-value format in the error field for now
        cursor.execute(
            """INSERT OR REPLACE INTO workflow_health
               (cycle_id, symbol, status, error, timestamp)
               VALUES (?, ?, ?, ?, ?)""",
            (f"price_cache", f"{symbol}_live", "cache",
             f"price={price}|change={day_change}|high52w={high52w}|low52w={low52w}",
             datetime.now().isoformat())
        )

        conn.commit()
        conn.close()
        return {"ok": True}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_cached_price(symbol: str) -> dict:
    """Retrieve last cached price for fallback."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT error, timestamp FROM workflow_health
               WHERE cycle_id = ? AND symbol = ?
               ORDER BY timestamp DESC LIMIT 1""",
            (f"price_cache", f"{symbol}_live")
        )
        row = cursor.fetchone()
        conn.close()

        if not row:
            return {"ok": False, "error": "No cached price"}

        cache_data = row['error']
        parts = {p.split('=')[0]: p.split('=')[1] for p in cache_data.split('|') if '=' in p}

        return {
            "ok": True,
            "price": float(parts.get('price', 0)),
            "dayChange": float(parts.get('change', 0)),
            "high52w": float(parts.get('high52w', 0)),
            "low52w": float(parts.get('low52w', 0)),
            "timestamp": row['timestamp'],
            "source": "cache"
        }

    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_agent_result(cycle_id: str, symbol: str, agent_id: int, agent_name: str, result: dict, status: str) -> dict:
    """Save individual agent result to database."""
    try:
        import json
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT OR REPLACE INTO agent_results
               (cycle_id, symbol, agent_id, agent_name, result_json, status, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (cycle_id, symbol, agent_id, agent_name, json.dumps(result), status, datetime.now().isoformat())
        )

        conn.commit()
        conn.close()
        return {"ok": True}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_stock_news(cycle_id: str, symbol: str, articles: list) -> dict:
    """Save news articles ranked by Agent2."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        for article in articles[:10]:  # Save top 10
            cursor.execute(
                """INSERT INTO stock_news
                   (symbol, cycle_id, title, source, relevance_score, ranked_by, article_date, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (symbol, cycle_id, article.get('title', ''), article.get('source', ''),
                 article.get('relevance_score', 0), article.get('ranked_by', ''),
                 article.get('date', ''), datetime.now().isoformat())
            )

        conn.commit()
        conn.close()
        return {"ok": True, "saved": len(articles)}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_stock_analysis(cycle_id: str, symbol: str, analysis: dict) -> dict:
    """Save Agent3 analysis results."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT OR REPLACE INTO stock_analysis
               (symbol, cycle_id, trend, volatility, ollama_insight, ollama_model, recommendation, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (symbol, cycle_id, analysis.get('trend', ''), analysis.get('volatility', 0),
             analysis.get('ollama_insight', ''), analysis.get('ollama_model', ''),
             analysis.get('recommendation', ''), datetime.now().isoformat())
        )

        conn.commit()
        conn.close()
        return {"ok": True}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def update_stocks_master(
    symbol: str,
    current_price: float = None,
    day_change: float = None,
    high_52w: float = None,
    low_52w: float = None,
    source: str = None,
    validation_status: str = None,
    price_data: dict = None,
    analysis: dict = None,
    confidence: float = None,
) -> dict:
    """Update master stock record with latest price, analysis, and validation status.

    Can be called in two ways:
    1. New: update_stocks_master(symbol="RELIANCE", current_price=2500, source="google_finance", validation_status="accepted")
    2. Legacy: update_stocks_master(symbol="RELIANCE", price_data={...}, analysis={...}, confidence=0.9)
    """
    try:
        import json
        conn = get_db_connection()
        cursor = conn.cursor()

        # Handle legacy and new call styles
        if price_data is not None and analysis is not None:
            # Legacy style
            all_data = {**price_data, **analysis}
            cursor.execute(
                """INSERT OR REPLACE INTO stocks_master
                   (symbol, company_name, current_price, day_change, high52w, low52w,
                    trend, volatility, latest_insight, ollama_model, recommendation,
                    confidence_score, agent_results_json, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (symbol, symbol, price_data.get('price', 0), price_data.get('dayChange', 0),
                 price_data.get('high52w', 0), price_data.get('low52w', 0),
                 analysis.get('trend', ''), analysis.get('volatility', 0),
                 analysis.get('ollama_insight', ''), analysis.get('ollama_model', ''),
                 analysis.get('recommendation', ''), confidence,
                 json.dumps(all_data), datetime.now().isoformat())
            )
        else:
            # New style: fetch existing row to preserve fields
            cursor.execute(
                "SELECT company_name, trend, volatility, latest_insight, ollama_model, recommendation, confidence_score FROM stocks_master WHERE symbol = ?",
                (symbol,)
            )
            existing = cursor.fetchone()

            company_name = symbol
            trend = ""
            volatility = 0.0
            latest_insight = ""
            ollama_model = ""
            recommendation = ""
            conf_score = 0.0

            if existing:
                company_name, trend, volatility, latest_insight, ollama_model, recommendation, conf_score = existing

            cursor.execute(
                """INSERT OR REPLACE INTO stocks_master
                   (symbol, company_name, current_price, day_change, high52w, low52w,
                    trend, volatility, latest_insight, ollama_model, recommendation,
                    confidence_score, updated_at, source, validation_status, validated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (symbol, company_name, current_price, day_change, high_52w, low_52w,
                 trend, volatility, latest_insight, ollama_model, recommendation,
                 conf_score, datetime.now().isoformat(), source, validation_status, datetime.now().isoformat())
            )

        conn.commit()
        conn.close()
        return {"ok": True}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def insert_data_quarantine(symbol: str, payload: dict, source: str, reason: str) -> dict:
    """Insert a rejected/disputed record into quarantine."""
    try:
        import json
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT INTO data_quarantine (symbol, payload, source, reason, fetched_at)
               VALUES (?, ?, ?, ?, ?)""",
            (symbol, json.dumps(payload), source, reason, datetime.now().isoformat())
        )

        conn.commit()
        conn.close()
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_all_symbols() -> list:
    """Get all known stock symbols from stocks_master."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT symbol FROM stocks_master ORDER BY symbol")
        symbols = [row[0] for row in cursor.fetchall()]

        conn.close()
        return symbols
    except Exception:
        return []


def get_top_conviction_stocks(limit: int = 15) -> dict:
    """Get top conviction stocks from FOCUSED 15-STOCK WATCHLIST only.

    Filters to user's selected 15 stocks, ordered by highest conviction.
    Updated for Phase 4: focused portfolio analysis.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # FOCUSED WATCHLIST: Only these 15 stocks (user-selected, hardcoded filter)
        focused_list = ['NAUKRI', 'BAJFINANCE', 'ICICIBANK', 'HAL', 'BEL', 'CHOLAFIN', 'IEX', 'WAAREEENER', 'POLICYBZR', 'IONEXCHANG', 'LT', 'MCX', 'LALPATHLAB', 'DATAPATTNS', 'NETWEB']
        placeholders = ','.join('?' * len(focused_list))

        query = f"""SELECT
                 sm.symbol, sm.company_name, sm.current_price, sm.day_change,
                 sm.high52w, sm.low52w, sm.trend, sm.volatility,
                 ch.conviction_score, ch.technical_score, ch.screening_score,
                 ch.dcf_score, ch.quality_score, sm.ollama_model, sm.updated_at
               FROM stocks_master sm
               INNER JOIN (
                 SELECT symbol, conviction_score, technical_score, screening_score,
                        dcf_score, quality_score, timestamp,
                        ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY timestamp DESC) as rn
                 FROM conviction_history
               ) ch ON sm.symbol = ch.symbol AND ch.rn = 1
               WHERE sm.symbol IN ({placeholders})
               ORDER BY ch.conviction_score DESC
               LIMIT ?"""

        cursor.execute(query, focused_list + [limit])
        rows = cursor.fetchall()
        conn.close()

        print(f"DEBUG: get_top_conviction_stocks() returned {len(rows)} stocks")
        if rows:
            print(f"DEBUG: First stock: {rows[0][0]}, conviction: {rows[0][8]}")

        return {
            "ok": True,
            "stocks": [dict(row) for row in rows],
            "count": len(rows),
            "source": "conviction_history",
            "note": "Focused 15-stock watchlist ranked by conviction (P1 improved models)"
        }

    except Exception as e:
        print(f"ERROR in get_top_conviction_stocks: {e}")
        return {"ok": False, "error": str(e), "stocks": []}


def get_nuwama_holdings() -> dict:
    """Get Nuwama legacy holdings with fresh conviction scores."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT
                 sm.symbol, sm.company_name, sm.current_price, sm.day_change,
                 sm.high52w, sm.low52w, sm.trend, sm.volatility,
                 ch.conviction_score, ch.technical_score, ch.screening_score,
                 ch.dcf_score, ch.quality_score, sm.ollama_model, sm.updated_at
               FROM stocks_master sm
               INNER JOIN (
                 SELECT symbol, conviction_score, technical_score, screening_score,
                        dcf_score, quality_score, timestamp,
                        ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY timestamp DESC) as rn
                 FROM conviction_history
               ) ch ON sm.symbol = ch.symbol AND ch.rn = 1
               WHERE sm.symbol IN (
                   'BSE', 'EICHERMOT', 'SBIN', 'KEI', 'MAZDOCK', 'TITAN', 'M&M',
                   'PERSISTENT', 'RELIANCE', 'CDSL', 'ABB', 'CUMMINSIND', 'APOLLOHOSP',
                   'HCLTECH', 'HDFCAMC', 'BRITANNIA', 'BAJAJ-AUTO'
               )
               ORDER BY ch.conviction_score DESC"""
        )
        rows = cursor.fetchall()
        conn.close()

        return {
            "ok": True,
            "holdings": [dict(row) for row in rows],
            "count": len(rows),
            "source": "db_cache"
        }

    except Exception as e:
        return {"ok": False, "error": str(e), "holdings": [], "source": "none"}


def get_stocks_master(symbol: str = None) -> dict:
    """Retrieve stock master data."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if symbol:
            cursor.execute("SELECT * FROM stocks_master WHERE symbol = ?", (symbol,))
            row = cursor.fetchone()
            conn.close()
            return dict(row) if row else {"ok": False, "error": "Stock not found"}
        else:
            cursor.execute("SELECT * FROM stocks_master ORDER BY updated_at DESC")
            rows = cursor.fetchall()
            conn.close()
            return {"ok": True, "stocks": [dict(row) for row in rows]}

    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_workflow_health_summary() -> dict:
    """Get summary of latest workflow cycle and any symbols on failure streaks."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT cycle_id, COUNT(*) as total,
                      SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success,
                      SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) as failed
               FROM workflow_health
               GROUP BY cycle_id
               ORDER BY timestamp DESC
               LIMIT 1"""
        )
        cycle_summary = cursor.fetchone()

        cursor.execute(
            """SELECT symbol, status, consecutive_failures, error, timestamp
               FROM workflow_health
               WHERE consecutive_failures >= 2
               ORDER BY consecutive_failures DESC, timestamp DESC"""
        )
        failure_streaks = [dict(row) for row in cursor.fetchall()]

        conn.close()

        cycle_data = dict(cycle_summary) if cycle_summary else {}

        return {
            "ok": True,
            "latest_cycle": cycle_data,
            "symbols_on_failure_streak": failure_streaks
        }

    except Exception as e:
        return {"ok": False, "error": str(e)}


# ========== PHASE 3: Long-term Monitoring & Alerts ==========

def save_conviction_history(symbol: str, conviction: float, technical: float,
                           screening: float, dcf: float, quality: float, trend: str):
    """Track conviction score history for monitoring."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT OR REPLACE INTO conviction_history
            (symbol, conviction_score, technical_score, screening_score, dcf_score, quality_score, trend, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (symbol, conviction, technical, screening, dcf, quality, trend, timestamp))

        conn.commit()
        conn.close()
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def create_alert(symbol: str, alert_type: str, conviction: float, threshold: float, message: str):
    """Log an alert when conviction crosses threshold."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT INTO alerts (symbol, alert_type, conviction_score, threshold, message, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (symbol, alert_type, conviction, threshold, message, timestamp))

        conn.commit()
        conn.close()
        return {"ok": True, "alert_id": cursor.lastrowid}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def calculate_entry_targets(symbol: str, entry_price: float, conviction: float, volatility: float):
    """Calculate entry, target, and stop-loss based on conviction."""
    try:
        # Target = Price + (Volatility % × Conviction %)
        # Stop = Price - (Volatility % × 0.5)
        volatility_pct = volatility / 100 if volatility else 0.02  # Default 2%

        target_price = entry_price + (entry_price * volatility_pct * (conviction / 100))
        stop_loss = entry_price - (entry_price * volatility_pct * 0.5)

        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT OR REPLACE INTO entry_targets
            (symbol, entry_price, target_price, stop_loss, conviction_score, volatility, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (symbol, entry_price, target_price, stop_loss, conviction, volatility, timestamp))

        conn.commit()
        conn.close()

        return {
            "ok": True,
            "entry": entry_price,
            "target": target_price,
            "stop_loss": stop_loss,
            "profit_potential": ((target_price - entry_price) / entry_price) * 100
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_conviction_trend(symbol: str, days: int = 7) -> dict:
    """Get conviction trend over last N days."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        cursor.execute("""
            SELECT conviction_score, technical_score, screening_score, dcf_score, quality_score, trend, timestamp
            FROM conviction_history
            WHERE symbol = ? AND timestamp > ?
            ORDER BY timestamp ASC
        """, (symbol, cutoff))

        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()

        if not rows:
            return {"ok": False, "error": "No history"}

        # Calculate trend (up if latest > oldest)
        conviction_change = rows[-1]['conviction_score'] - rows[0]['conviction_score']
        trend_direction = "📈 Up" if conviction_change > 0 else "📉 Down"

        return {
            "ok": True,
            "symbol": symbol,
            "history": rows,
            "current_conviction": rows[-1]['conviction_score'],
            "change": conviction_change,
            "trend": trend_direction
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_recent_alerts(symbol: str = None, limit: int = 10) -> dict:
    """Get recent alerts."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if symbol:
            cursor.execute("""
                SELECT * FROM alerts
                WHERE symbol = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (symbol, limit))
        else:
            cursor.execute("""
                SELECT * FROM alerts
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

        alerts = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return {"ok": True, "alerts": alerts}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_entry_targets(symbol: str) -> dict:
    """Get latest entry/target/stop-loss for a symbol."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT entry_price, target_price, stop_loss, conviction_score, timestamp
            FROM entry_targets
            WHERE symbol = ?
            ORDER BY timestamp DESC
            LIMIT 1
        """, (symbol,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return {"ok": False, "error": "No targets"}

        return {"ok": True, "target": dict(row)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ========== TIER 1 LEARNING ==========

def record_prediction(cycle_id: str, symbol: str, predicted_direction: str,
                     conviction_score: float, analysis_insight: str, analysis_model: str,
                     news_sentiment: float = None, top_news_count: int = None, news_model: str = None,
                     price_at_prediction: float = None) -> dict:
    """Record prediction made by Agent2/3 for later outcome evaluation."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT OR REPLACE INTO agent_predictions
            (cycle_id, symbol, news_sentiment, top_news_count, news_model,
             predicted_direction, conviction_score, analysis_insight, analysis_model,
             price_at_prediction, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (cycle_id, symbol, news_sentiment, top_news_count, news_model,
              predicted_direction, conviction_score, analysis_insight, analysis_model,
              price_at_prediction, timestamp))

        conn.commit()
        prediction_id = cursor.lastrowid
        conn.close()

        return {"ok": True, "prediction_id": prediction_id}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def record_outcome(prediction_id: int, symbol: str, price_at_close: float,
                   price_at_prediction: float, conviction_score: float) -> dict:
    """Record EOD outcome for a prediction."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        evaluation_timestamp = datetime.now().isoformat()

        # Calculate metrics
        price_change_pct = ((price_at_close - price_at_prediction) / price_at_prediction) * 100 if price_at_prediction else 0
        direction_correct = (price_change_pct > 0)  # Simplified: assume BUY prediction
        accuracy_pct = abs(100 - abs(price_change_pct)) if price_change_pct else 0  # Placeholder

        cursor.execute("""
            INSERT INTO agent_outcomes
            (prediction_id, symbol, price_at_close, price_change_pct, direction_correct,
             conviction_score, accuracy_pct, magnitude_error_pct, evaluation_timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (prediction_id, symbol, price_at_close, price_change_pct, direction_correct,
              conviction_score, accuracy_pct, abs(price_change_pct) - conviction_score, evaluation_timestamp))

        conn.commit()
        conn.close()

        return {"ok": True, "direction_correct": direction_correct, "price_change_pct": price_change_pct}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_model_accuracy(symbol: str, model_name: str = None) -> dict:
    """Get model accuracy for a stock (or all models for that stock)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if model_name:
            cursor.execute("""
                SELECT model_name, symbol, total_predictions, directional_correct, directional_accuracy, last_updated
                FROM model_accuracy_log
                WHERE symbol = ? AND model_name = ?
            """, (symbol, model_name))
            row = cursor.fetchone()
            conn.close()
            return {"ok": True, "accuracy": dict(row) if row else None}
        else:
            cursor.execute("""
                SELECT model_name, symbol, total_predictions, directional_correct, directional_accuracy, last_updated
                FROM model_accuracy_log
                WHERE symbol = ?
                ORDER BY directional_accuracy DESC
            """, (symbol,))
            rows = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return {"ok": True, "accuracies": rows}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def update_model_accuracy(symbol: str, model_name: str, direction_correct: bool) -> dict:
    """Update model accuracy after outcome evaluation (Tier 1 learning)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        # Get current stats
        cursor.execute("""
            SELECT total_predictions, directional_correct, directional_accuracy
            FROM model_accuracy_log
            WHERE symbol = ? AND model_name = ?
        """, (symbol, model_name))
        row = cursor.fetchone()

        if row:
            total = row[0] + 1
            correct = row[1] + (1 if direction_correct else 0)
            accuracy = (correct / total) * 100
        else:
            total = 1
            correct = 1 if direction_correct else 0
            accuracy = correct * 100

        # Upsert
        cursor.execute("""
            INSERT OR REPLACE INTO model_accuracy_log
            (model_name, symbol, total_predictions, directional_correct, directional_accuracy, last_updated)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (model_name, symbol, total, correct, accuracy, timestamp))

        conn.commit()
        conn.close()

        return {"ok": True, "accuracy": accuracy, "total": total, "correct": correct}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_learning_status() -> dict:
    """Get overall learning status (how many predictions, outcomes, etc)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) as count FROM agent_predictions")
        pred_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) as count FROM agent_outcomes")
        outcome_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(DISTINCT symbol) as count FROM model_accuracy_log")
        symbols_tracking = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) as count FROM model_accuracy_log WHERE directional_accuracy >= 60
        """)
        accurate_models = cursor.fetchone()[0]

        conn.close()

        return {
            "ok": True,
            "total_predictions": pred_count,
            "total_outcomes": outcome_count,
            "symbols_tracking": symbols_tracking,
            "accurate_models": accurate_models,
            "learning_phase": "Tier 1: Model Weights"
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ========== TIER 2 LEARNING ==========

def record_feature_signals(symbol: str, date: str, news_sentiment: float = None,
                          news_count: int = None, news_intensity: float = None,
                          earnings_announced: bool = False, earnings_surprise: float = None,
                          insider_net_buying: float = None, analyst_buy_pct: float = None,
                          price_change_pct: float = None, direction_correct: bool = None,
                          eps_current: float = None, eps_forecast: float = None,
                          revenue_growth_yoy: float = None) -> dict:
    """Record feature signals for Tier 2 learning (correlations)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT OR REPLACE INTO feature_signals
            (symbol, date, news_sentiment, news_count, news_intensity,
             earnings_announced, earnings_surprise, insider_net_buying, analyst_buy_pct,
             price_change_pct, direction_correct, eps_current, eps_forecast, revenue_growth_yoy, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (symbol, date, news_sentiment, news_count, news_intensity,
              earnings_announced, earnings_surprise, insider_net_buying, analyst_buy_pct,
              price_change_pct, direction_correct, eps_current, eps_forecast, revenue_growth_yoy, timestamp))

        conn.commit()
        conn.close()

        return {"ok": True, "symbol": symbol, "date": date}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_validation_results(symbol: str, date: str, validation_flags: list = None,
                           # Phase 1: Ownership
                           ownership_pledge_ratio: float = None, ownership_risk_level: str = None,
                           ownership_adjustment: float = None,
                           # Phase 2: Forensics
                           forensics_account_age: int = None, forensics_red_flags: list = None,
                           forensics_adjustment: float = None,
                           # Phase 3: Geo Risk
                           geo_sector: str = None, geo_policy_sensitive: bool = None,
                           geo_macro_exposure: str = None, geo_adjustment: float = None,
                           # Phase 4: Credibility
                           credibility_analyst_accuracy: float = None,
                           credibility_peer_momentum: str = None, credibility_score: float = None,
                           credibility_adjustment: float = None,
                           # Final result
                           final_conviction: float = None) -> dict:
    """Save all 4 validation gate phases to feature_signals."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()
        flags_json = json.dumps(validation_flags) if validation_flags else None
        forensics_flags_json = json.dumps(forensics_red_flags) if forensics_red_flags else None

        cursor.execute("""
            INSERT OR REPLACE INTO feature_signals (
                symbol, date,
                ownership_pledge_ratio, ownership_risk_level, ownership_adjustment,
                forensics_account_age, forensics_red_flags, forensics_adjustment,
                geo_sector, geo_policy_sensitive, geo_macro_exposure, geo_adjustment,
                credibility_analyst_accuracy, credibility_peer_momentum, credibility_score, credibility_adjustment,
                validation_flags, final_conviction_validated, validation_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (symbol, date,
              ownership_pledge_ratio, ownership_risk_level, ownership_adjustment,
              forensics_account_age, forensics_flags_json, forensics_adjustment,
              geo_sector, geo_policy_sensitive, geo_macro_exposure, geo_adjustment,
              credibility_analyst_accuracy, credibility_peer_momentum, credibility_score, credibility_adjustment,
              flags_json, final_conviction, timestamp))

        conn.commit()
        conn.close()

        return {"ok": True, "symbol": symbol, "date": date, "flags": validation_flags, "phases": 4}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_feature_importance(symbol: str, limit: int = 4) -> dict:
    """Get learned feature importance for a stock (last N weeks)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                news_importance_score, earnings_importance_score, insider_importance_score,
                analyst_importance_score, macro_importance_score,
                evaluation_period_end, sample_count, accuracy_on_features
            FROM feature_importance_log
            WHERE symbol = ?
            ORDER BY evaluation_period_end DESC
            LIMIT ?
        """, (symbol, limit))

        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()

        if not rows:
            return {"ok": False, "error": "No feature importance data yet"}

        # Return latest week's importance
        latest = rows[0]
        return {
            "ok": True,
            "symbol": symbol,
            "importance": {
                "news": latest['news_importance_score'],
                "earnings": latest['earnings_importance_score'],
                "insider": latest['insider_importance_score'],
                "analyst": latest['analyst_importance_score'],
                "macro": latest['macro_importance_score']
            },
            "evaluation_period": f"ends {latest['evaluation_period_end']}",
            "sample_count": latest['sample_count'],
            "history": rows
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_feature_importance(symbol: str, news_importance: float, earnings_importance: float,
                           insider_importance: float, analyst_importance: float,
                           macro_importance: float, evaluation_period_start: str,
                           evaluation_period_end: str, sample_count: int,
                           accuracy_on_features: float = None) -> dict:
    """Save learned feature importance (Tier 2 learning result)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        cursor.execute("""
            INSERT OR REPLACE INTO feature_importance_log
            (symbol, news_importance_score, earnings_importance_score, insider_importance_score,
             analyst_importance_score, macro_importance_score,
             evaluation_period_start, evaluation_period_end, sample_count, accuracy_on_features, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (symbol, news_importance, earnings_importance, insider_importance,
              analyst_importance, macro_importance,
              evaluation_period_start, evaluation_period_end, sample_count, accuracy_on_features, timestamp))

        conn.commit()
        conn.close()

        return {
            "ok": True,
            "symbol": symbol,
            "importance": {
                "news": news_importance,
                "earnings": earnings_importance,
                "insider": insider_importance,
                "analyst": analyst_importance,
                "macro": macro_importance
            }
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}
