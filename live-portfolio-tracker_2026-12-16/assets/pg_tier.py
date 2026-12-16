"""Helpers the tier refresh uses, on PostgreSQL.

Prices come only from the Google Sheet (price_quotes), so update_stock_record does not write prices.
Scores (confidence) go to ollama_conviction. Rejected records go to data_quality_checks.
"""
import json
import logging

from pg import connect

logger = logging.getLogger(__name__)


def get_all_symbols() -> list:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT symbol FROM securities ORDER BY symbol")
        return [r[0] for r in cur.fetchall()]


def update_stock_record(symbol: str, current_price=None, day_change=None, high_52w=None, low_52w=None,
                        source=None, validation_status=None, price_data=None, analysis=None,
                        confidence=None) -> dict:
    """Record a tier refresh result. Prices are not written (Google Sheet is the price source)."""
    if confidence is not None:
        from pg_stocks import save_enrichment_result
        save_enrichment_result(symbol, confidence, (analysis or {}).get("trend"), (analysis or {}).get("verdict"),
                               (analysis or {}).get("reasoning"))
    logger.debug(f"{symbol}: refresh result recorded (source={source}, status={validation_status})")
    return {"ok": True, "symbol": symbol}


def insert_data_quarantine(symbol: str, payload: dict, source: str, reason: str) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
               SELECT 'tier_quarantine', 'securities', s.id, 'fail', %s::jsonb
               FROM securities s WHERE s.symbol = %s""",
            (json.dumps({"symbol": symbol, "source": source, "reason": reason, "payload": payload}, default=str), symbol))
        conn.commit()
    return {"ok": True}
