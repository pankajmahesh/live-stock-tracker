"""Every 30 seconds in market hours: one fetch of the live Google Sheet, loaded into PostgreSQL (prices, 52-week ranges, market cap, P/E, EPS)."""
import logging
import os
import sys
import time

from pg import connect
from sheet_refresh import fetch_live_sheet

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "db"))
import import_sheet  # noqa: E402

logger = logging.getLogger(__name__)

# Yahoo fallback limits. Without them, one failed sheet fetch sends every stock to Yahoo every 30 seconds,
# which opens yfinance cache files until the backend is restarted (see logs/healthcheck.log).
FALLBACK_EVERY_SECONDS = 300
FALLBACK_MAX_TICKERS = 60
_last_fallback_at = 0.0


def _release_yf_cache() -> None:
    """Close this thread's yfinance cache connection, so the file handle is released after each download."""
    try:
        from yfinance.cache import _TzDBManager
        _TzDBManager.close_db()
    except Exception:
        pass


def scheduled_sheet_import_pg() -> dict:
    """Never raises: a failed run is logged and the next run tries again."""
    try:
        csv_text = fetch_live_sheet()
        with connect() as conn:
            counts = import_sheet.run(conn, csv_text)
            # Price of record = latest Google Sheet quote (the dashboard reads stock_final)
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE stock_final f
                    SET price = q.price, built_at = now(),
                        field_sources = jsonb_set(f.field_sources, '{price}',
                            jsonb_build_object('source', 'google_sheet', 'quoted_at', q.quoted_at::text), true)
                    FROM (SELECT DISTINCT ON (security_id) security_id, price, quoted_at
                          FROM price_quotes WHERE source = 'google_sheet'
                          ORDER BY security_id, quoted_at DESC) q
                    WHERE q.security_id = f.security_id
                """)
                counts["final_prices_updated"] = cur.rowcount
                # Day change for the quotes just written: the sheet has no previous close, so use the last close before today
                cur.execute("""
                    UPDATE price_quotes q
                    SET day_change_pct = ROUND(((q.price / pc.close_price - 1) * 100)::numeric, 4)
                    FROM (SELECT DISTINCT ON (security_id) security_id, close_price
                          FROM prices_daily
                          WHERE trade_date < (now() AT TIME ZONE 'Asia/Kolkata')::date AND close_price > 0
                          ORDER BY security_id, trade_date DESC) pc
                    WHERE q.source = 'google_sheet' AND q.day_change_pct IS NULL
                      AND q.quoted_at > now() - interval '5 minutes' AND q.security_id = pc.security_id
                """)
                counts["day_change_set"] = cur.rowcount
                # Stocks with no sheet quote in the last 10 minutes: latest Yahoo Finance 1-minute price
                counts["yahoo_fallback"] = yahoo_fallback(cur)
            conn.commit()
        logger.info(f"Sheet import (PostgreSQL): {counts}")
        return {"status": "ok", **counts}
    except Exception as e:
        logger.error(f"Sheet import failed: {e}")
        return {"status": "error", "error": str(e)}


def yahoo_fallback(cur) -> int:
    """Latest Yahoo Finance price for stocks the sheet does not cover (no fresh sheet quote).

    At most FALLBACK_MAX_TICKERS stocks, and at most once per FALLBACK_EVERY_SECONDS.
    """
    global _last_fallback_at
    if time.time() - _last_fallback_at < FALLBACK_EVERY_SECONDS:
        return 0
    cur.execute("""
        SELECT s.id, s.symbol, COALESCE(s.yahoo_ticker, s.symbol || '.NS')
        FROM securities s
        WHERE NOT EXISTS (SELECT 1 FROM price_quotes q WHERE q.security_id = s.id
                          AND q.source = 'google_sheet' AND q.quoted_at > now() - interval '10 minutes')
    """)
    targets = cur.fetchall()[:FALLBACK_MAX_TICKERS]
    if not targets:
        return 0
    _last_fallback_at = time.time()
    import yfinance as yf
    tickers = [t[2] for t in targets]
    try:
        data = yf.download(tickers, period="1d", interval="1m", progress=False, auto_adjust=False,
                           group_by="ticker", threads=True)
    except Exception as e:
        logger.error(f"Yahoo fallback failed: {e}")
        return 0
    finally:
        _release_yf_cache()
    updated = 0
    for sid, symbol, ticker in targets:
        try:
            closes = data[ticker]["Close"].dropna() if len(tickers) > 1 else data["Close"].dropna()
        except Exception:
            continue
        if closes.empty:
            continue
        price = float(closes.iloc[-1])
        cur.execute("""INSERT INTO price_quotes (security_id, quoted_at, price, source)
                       VALUES (%s, now(), %s, 'yahoo_live') ON CONFLICT DO NOTHING""", (sid, price))
        cur.execute("""UPDATE stock_final SET price = %s, built_at = now(),
                           field_sources = jsonb_set(field_sources, '{price}',
                               jsonb_build_object('source', 'yahoo_live'), true)
                       WHERE security_id = %s""", (price, sid))
        updated += 1
    return updated
