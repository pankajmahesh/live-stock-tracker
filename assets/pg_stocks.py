"""Stock master data from PostgreSQL, in the same shape the dashboard already reads.

Price, day change and 52-week range: latest Google Sheet quote (stock_final).
Confidence: the Ollama conviction score (ollama_conviction) when one exists.
"""
from pg import connect

_SQL = """
    SELECT s.symbol, s.company_name, f.price, f.day_change_pct, r.high_52w, r.low_52w,
           f.market_cap_cr, f.volume, f.sector, f.built_at,
           oc.conviction_score, oc.updated_at, oc.insight
    FROM securities s
    JOIN stock_final f ON f.security_id = s.id
    LEFT JOIN price_ranges_52w r ON r.security_id = s.id
    LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
"""


def _row(r) -> dict:
    (symbol, name, price, day_change, high, low, mcap, volume, sector, built_at, conviction, conv_at, insight) = r
    f = lambda v: None if v is None else float(v)
    return {
        "symbol": symbol,
        "name": name,
        "company_name": name,
        "current_price": f(price),
        "day_change": f(day_change),
        "high52w": f(high),
        "low52w": f(low),
        "trend": None,
        "volatility": None,
        "confidence_score": f(conviction),
        "recommendation": None,
        "latest_insight": insight,
        "ollama_model": None,
        "market_cap_cr": f(mcap),
        "volume": None if volume is None else int(volume),
        "sector": sector,
        "updated_at": (conv_at or built_at).isoformat() if (conv_at or built_at) else None,
        "source": "postgres",
    }


def get_stocks_master(symbol: str = None) -> dict:
    """All stocks ({ok, stocks}) or one stock (dict). Same contract as the former SQLite helper."""
    try:
        with connect() as conn, conn.cursor() as cur:
            if symbol:
                cur.execute(_SQL + " WHERE s.symbol = %s", (symbol,))
                row = cur.fetchone()
                return _row(row) if row else {"ok": False, "error": "Stock not found"}
            cur.execute(_SQL + " ORDER BY COALESCE(oc.updated_at, f.built_at) DESC")
            return {"ok": True, "stocks": [_row(r) for r in cur.fetchall()]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def enrich_rows(symbols: list = None, limit: int = 50) -> list:
    """Stocks for Ollama enrichment: the given symbols, or the lowest existing scores first (PostgreSQL)."""
    from pg import connect as _connect
    sql = """
        SELECT s.symbol, q.price, f.day_change_pct, r.high_52w, r.low_52w, f.volume, f.market_cap_cr
        FROM securities s
        JOIN stock_final f ON f.security_id = s.id
        LEFT JOIN LATERAL (SELECT price FROM price_quotes pq WHERE pq.security_id = s.id
                           AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
        LEFT JOIN price_ranges_52w r ON r.security_id = s.id
        LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
    """
    cols = ["symbol", "current_price", "day_change", "high52w", "low52w", "volume", "market_cap_cr"]
    with _connect() as conn, conn.cursor() as cur:
        if symbols:
            cur.execute(sql + " WHERE s.symbol = ANY(%s) ORDER BY s.symbol", (symbols,))
        else:
            cur.execute(sql + " WHERE q.price IS NOT NULL ORDER BY COALESCE(oc.conviction_score, 0) ASC LIMIT %s", (limit,))
        rows = [{c: (float(v) if isinstance(v, __import__("decimal").Decimal) else v) for c, v in zip(cols, r)}
                for r in cur.fetchall()]
        funds = fundamentals_for([row["symbol"] for row in rows], cur)
        techs = technicals_for([row["symbol"] for row in rows], cur)
    for row in rows:
        row["fundamentals"] = funds.get(row["symbol"], {})
        row["technicals"] = techs.get(row["symbol"])
    return rows


def technicals_for(symbols: list, cur) -> dict:
    """Latest indicator row per symbol from indicators_daily (computed by db/compute_indicators.py)."""
    cur.execute("""
        SELECT DISTINCT ON (s.symbol) s.symbol, i.trade_date, i.rsi, i.macd_line, i.macd_signal,
               i.bb_upper, i.bb_lower, i.sma20, i.sma50, i.ema12
        FROM securities s
        JOIN indicators_daily i ON i.security_id = s.id
        WHERE s.symbol = ANY(%s)
        ORDER BY s.symbol, i.trade_date DESC
    """, (symbols,))
    cols = ["trade_date", "rsi", "macd_line", "macd_signal", "bb_upper", "bb_lower", "sma20", "sma50", "ema12"]
    return {r[0]: {c: (None if v is None else float(v)) if c != "trade_date" else v.isoformat()
                   for c, v in zip(cols, r[1:])}
            for r in cur.fetchall()}


def fundamentals_for(symbols: list, cur) -> dict:
    """Stored Screener fundamentals and the v2 quality score, per symbol (latest values)."""
    cur.execute("""
        SELECT s.symbol, q.score, COALESCE(t.roe_pct, c.roe_3y_pct) AS roe_pct,
               COALESCE(t.roce_pct, fy.roce_pct) AS roce_pct, t.roic_pct, t.stock_pe, t.industry_pe,
               t.price_to_book, t.promoter_pct, f.debt_to_equity, c.profit_cagr_3y_pct, c.sales_cagr_3y_pct
        FROM securities s
        LEFT JOIN stock_final f ON f.security_id = s.id
        LEFT JOIN LATERAL (SELECT score FROM quality_scores x WHERE x.security_id = s.id
                           AND x.model_version = 'quality_rules_v2' AND x.status = 'scored'
                           ORDER BY x.computed_at DESC LIMIT 1) q ON true
        LEFT JOIN LATERAL (SELECT * FROM screener_top_ratios x WHERE x.security_id = s.id
                           ORDER BY x.as_of_date DESC LIMIT 1) t ON true
        LEFT JOIN LATERAL (SELECT profit_cagr_3y_pct, sales_cagr_3y_pct, roe_3y_pct FROM screener_company_summary x
                           WHERE x.security_id = s.id ORDER BY x.as_of_date DESC LIMIT 1) c ON true
        LEFT JOIN LATERAL (SELECT roce_pct FROM screener_fundamentals_yearly x
                           WHERE x.security_id = s.id ORDER BY x.fiscal_year_end DESC LIMIT 1) fy ON true
        WHERE s.symbol = ANY(%s)
    """, (symbols,))
    cols = [d.name for d in cur.description]
    out = {}
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        sym = d.pop("symbol")
        out[sym] = {k: (float(v) if v is not None and not isinstance(v, str) else v) for k, v in d.items()}
        out[sym]["quality_score"] = out[sym].pop("score")
        out[sym]["profit_cagr_3y"] = out[sym].pop("profit_cagr_3y_pct")
        out[sym]["sales_cagr_3y"] = out[sym].pop("sales_cagr_3y_pct")
    return out


def save_enrichment_result(symbol: str, conviction, trend, verdict, insight=None, extra: dict = None) -> None:
    """Save one enrichment result to ollama_conviction (PostgreSQL). extra: per-model scores and agreement."""
    from pg import connect as _connect
    e = extra or {}
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            INSERT INTO ollama_conviction (security_id, conviction_score, previous_score, quality_passed,
                                           trend, recommendation, insight, conviction_a, conviction_b,
                                           model_a, model_b, agreement_gap, confident, updated_at)
            SELECT s.id, %s, NULL, false, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()
            FROM securities s WHERE s.symbol = %s
            ON CONFLICT (security_id) DO UPDATE SET
                previous_score = ollama_conviction.conviction_score,
                conviction_score = EXCLUDED.conviction_score,
                trend = EXCLUDED.trend, recommendation = EXCLUDED.recommendation,
                insight = COALESCE(EXCLUDED.insight, ollama_conviction.insight),
                conviction_a = EXCLUDED.conviction_a, conviction_b = EXCLUDED.conviction_b,
                model_a = EXCLUDED.model_a, model_b = EXCLUDED.model_b,
                agreement_gap = EXCLUDED.agreement_gap, confident = EXCLUDED.confident, updated_at = now()
        """, (conviction, trend, verdict, insight, e.get("conviction_a"), e.get("conviction_b"),
              e.get("model_a"), e.get("model_b"), e.get("agreement_gap"), e.get("confident"), symbol))
        conn.commit()
    from mysql_mirror import mirror_tables
    mirror_tables(["ollama_conviction"])
