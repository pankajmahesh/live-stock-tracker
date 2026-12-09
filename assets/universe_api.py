"""Stock Universe: paged, filterable, sortable list of every stock for the Stock Universe tab.

Sources (latest row per stock):
  quality   quality_scores, model quality_rules_v2 (status scored)
  pb, roe, roce, debt_to_equity, promoter, peg, P/E   screener_top_ratios
  opm, npm  stock_final (operating_margin, profit_margin, stored as ratios: 0.15 = 15%)
  price     stock_final
  segment   company_profile (business_segment, derived from the Screener About text)
  conviction, verdict nemotron-3-super (ollama_model_compare, status success). Verdict is BUY, HOLD or SELL.

undervalued = PEG is above 0 and below 1.0 (PEG is only computed when earnings are positive).
Checklist filters (Quality): ROCE and ROE above 15%, debt to equity below 0.5, OPM above 15% and NPM above 10%,
promoter holding above 50%, P/E in the chosen range. EV/EBITDA is not stored, so it cannot be filtered yet.
Every row is a candidate, not a validated signal (see the forward test in db/forward_log.py).
"""
import datetime

from fastapi import APIRouter, Query

universe_bp = APIRouter(prefix="/api", tags=["universe"])

# Sort key -> column in the base query (whitelist; never taken from user input)
SORTS = {
    "quality": "quality", "symbol": "symbol", "price": "price", "pb": "pb",
    "roe": "roe", "peg": "peg", "pe": "pe", "conviction": "conviction", "verdict": "verdict",
    "roce": "roce", "de": "de", "promoter": "promoter", "opm": "opm", "npm": "npm", "segment": "segment",
}
# Numeric range filters: query param prefix -> column
RANGES = {"quality": "quality", "price": "price", "pb": "pb", "roe": "roe", "peg": "peg", "pe": "pe",
          "roce": "roce", "de": "de", "promoter": "promoter", "opm": "opm", "npm": "npm"}

BASE_SQL = """
WITH q AS (
    SELECT DISTINCT ON (security_id) security_id, score
    FROM quality_scores
    WHERE model_version = 'quality_rules_v2' AND status = 'scored'
    ORDER BY security_id, computed_at DESC
),
t AS (
    SELECT DISTINCT ON (security_id) security_id, price_to_book, roe_pct, roce_pct, debt_to_equity,
           promoter_pct, peg_ratio, stock_pe
    FROM screener_top_ratios
    ORDER BY security_id, as_of_date DESC
),
c AS (
    SELECT DISTINCT ON (security_id) security_id, roe_3y_pct
    FROM screener_company_summary
    ORDER BY security_id, as_of_date DESC
),
fy AS (
    SELECT DISTINCT ON (security_id) security_id, roce_pct
    FROM screener_fundamentals_yearly
    ORDER BY security_id, fiscal_year_end DESC
),
n AS (
    SELECT DISTINCT ON (symbol) symbol, conviction, verdict
    FROM ollama_model_compare
    WHERE model = 'nemotron-3-super' AND status = 'success'
    ORDER BY symbol, run_at DESC
),
base AS (
    SELECT s.id, s.symbol, s.company_name AS company, s.sector,
           COALESCE(f.price, lq.price) AS price, q.score AS quality, t.price_to_book AS pb,
           COALESCE(t.roe_pct, c.roe_3y_pct) AS roe,
           COALESCE(t.roce_pct, fy.roce_pct) AS roce, t.debt_to_equity AS de, t.promoter_pct AS promoter,
           f.operating_margin AS opm, f.profit_margin AS npm,
           cp.business_segment AS segment,
           t.stock_pe AS pe, t.peg_ratio AS peg,
           (t.peg_ratio > 0 AND t.peg_ratio < 1) AS undervalued,
           n.conviction, n.verdict
    FROM securities s
    LEFT JOIN stock_final f ON f.security_id = s.id
    LEFT JOIN LATERAL (SELECT price FROM price_quotes x
                       WHERE x.security_id = s.id AND x.source = 'google_sheet'
                       ORDER BY x.quoted_at DESC LIMIT 1) lq ON true
    LEFT JOIN q ON q.security_id = s.id
    LEFT JOIN t ON t.security_id = s.id
    LEFT JOIN c ON c.security_id = s.id
    LEFT JOIN fy ON fy.security_id = s.id
    LEFT JOIN n ON n.symbol = s.symbol
    LEFT JOIN company_profile cp ON cp.security_id = s.id
    WHERE COALESCE(s.is_active, true)
)
"""


SIGMA_K = 2.5  # trailing daily standard deviations a move must exceed, on top of the percent threshold


# Per-stock move since the last close before today, with trailing volatility. Shared by the endpoints below.
MOVES_CTE = """
WITH today AS (SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date AS d),
live AS (
    SELECT s.id AS security_id, s.symbol, s.company_name AS company, lq.price, lq.quoted_at
    FROM securities s
    JOIN LATERAL (SELECT price, quoted_at FROM price_quotes q
                  WHERE q.security_id = s.id AND q.source = 'google_sheet' AND q.quoted_at > now() - interval '3 days'
                  ORDER BY q.quoted_at DESC LIMIT 1) lq ON true
    WHERE COALESCE(s.is_active, true)
),
moves AS (
    SELECT l.*, pc.close_price AS prev_close, pc.trade_date AS prev_close_date,
           (l.price / pc.close_price - 1) * 100 AS move, vol.sd
    FROM live l
    JOIN LATERAL (SELECT close_price, trade_date FROM prices_daily p, today
                  WHERE p.security_id = l.security_id AND p.trade_date < today.d AND p.close_price > 0
                  ORDER BY p.trade_date DESC LIMIT 1) pc ON true
    LEFT JOIN LATERAL (
        SELECT stddev_pop(r) AS sd FROM (
            SELECT (c / LAG(c) OVER (ORDER BY d) - 1) * 100 AS r
            FROM (SELECT p.trade_date AS d, p.close_price AS c FROM prices_daily p, today
                  WHERE p.security_id = l.security_id AND p.trade_date < today.d AND p.close_price > 0
                  ORDER BY p.trade_date DESC LIMIT 61) x
        ) y WHERE ABS(r) < 50
    ) vol ON true
)
"""


@universe_bp.get("/price-moves")
def price_moves(threshold: float = Query(5.0, ge=0.1, le=50)):
    """Stocks whose latest sheet price is at least `threshold` percent away from the last close before today.

    Alert only: this does not change any score or rank. prev_close_date shows which close the move is measured from,
    so a missing close (for example 30 Oct 2026) makes the move span more than one session.
    """
    from pg import connect

    # A move is flagged when it is at least `threshold` percent AND at least SIGMA_K trailing daily standard deviations.
    # Calibrated on 2016 to 2026 closes: 2.5 sigma is exceeded on about 3.3% of stock-days (fatter tails than normal).
    sql = MOVES_CTE + """
SELECT symbol, company, price, prev_close, prev_close_date, quoted_at,
       ROUND(move::numeric, 2) AS move_pct,
       ROUND(sd::numeric, 2) AS sigma_pct
FROM moves
WHERE ABS(move) >= GREATEST(%s, %s * COALESCE(sd, 0))
ORDER BY ABS(move) / NULLIF(sd, 0) DESC NULLS LAST, ABS(move) DESC, symbol
"""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, [threshold, SIGMA_K])
        cols = [d.name for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    for r in rows:
        for k in ("price", "prev_close", "move_pct", "sigma_pct"):
            if r[k] is not None:
                r[k] = float(r[k])
        r["prev_close_date"] = r["prev_close_date"].isoformat()
        r["quoted_at"] = r["quoted_at"].isoformat()
    return {
        "status": "ok",
        "threshold": threshold,
        "count": len(rows),
        "rows": rows,
        "asOf": datetime.datetime.now().isoformat(),
    }


# Market-cap buckets in crore rupees. Absolute thresholds, so a stock keeps its bucket day to day.
CAP_LARGE_CR = 20000
CAP_MID_CR = 5000


@universe_bp.get("/price-breadth")
def price_breadth():
    """Up and down counts and median move for each market-cap bucket, using the same basis as /price-moves."""
    from pg import connect

    sql = MOVES_CTE + """
SELECT CASE WHEN sf.market_cap_cr >= %s THEN 'large'
            WHEN sf.market_cap_cr >= %s THEN 'mid'
            ELSE 'small' END AS bucket,
       COUNT(*) AS stocks,
       COUNT(*) FILTER (WHERE m.move > 0) AS up,
       COUNT(*) FILTER (WHERE m.move < 0) AS down,
       ROUND(percentile_cont(0.5) WITHIN GROUP (ORDER BY m.move)::numeric, 2) AS median_move,
       ROUND(AVG(m.move)::numeric, 2) AS avg_move
FROM moves m
JOIN stock_final sf ON sf.security_id = m.security_id
GROUP BY 1
ORDER BY 1
"""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, [CAP_LARGE_CR, CAP_MID_CR])
        cols = [d.name for d in cur.description]
        buckets = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.execute(MOVES_CTE + "SELECT prev_close_date FROM moves GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1")
        basis = cur.fetchone()
    for b in buckets:
        for k in ("median_move", "avg_move"):
            b[k] = float(b[k]) if b[k] is not None else None
    return {
        "status": "ok",
        "basis": basis[0].isoformat() if basis else None,
        "buckets": buckets,
        "asOf": datetime.datetime.now().isoformat(),
    }


@universe_bp.get("/universe")
def universe(
    offset: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=50),
    sort: str = "quality",
    dir: str = "desc",
    symbol: str = "",
    sector: str = "",
    segment: str = "",
    verdict: str = "",
    undervalued: bool = False,
    quality_min: float | None = None, quality_max: float | None = None,
    price_min: float | None = None, price_max: float | None = None,
    pb_min: float | None = None, pb_max: float | None = None,
    roe_min: float | None = None, roe_max: float | None = None,
    peg_min: float | None = None, peg_max: float | None = None,
    pe_min: float | None = None, pe_max: float | None = None,
    roce_min: float | None = None, roce_max: float | None = None,
    de_min: float | None = None, de_max: float | None = None,
    promoter_min: float | None = None, promoter_max: float | None = None,
    opm_min: float | None = None, opm_max: float | None = None,
    npm_min: float | None = None, npm_max: float | None = None,
):
    from pg import connect

    sort_col = SORTS.get(sort, "quality")
    direction = "ASC" if dir.lower() == "asc" else "DESC"

    where, params = [], []
    if symbol.strip():
        where.append("symbol ILIKE %s"); params.append(f"%{symbol.strip()}%")
    if sector.strip():
        where.append("sector ILIKE %s"); params.append(f"%{sector.strip()}%")
    if segment.strip():
        where.append("segment = %s"); params.append(segment.strip())
    if verdict.strip():
        where.append("verdict = %s"); params.append(verdict.strip().upper())
    if undervalued:
        where.append("undervalued IS TRUE")
    bounds = {
        "quality": (quality_min, quality_max), "price": (price_min, price_max),
        "pb": (pb_min, pb_max), "roe": (roe_min, roe_max),
        "peg": (peg_min, peg_max), "pe": (pe_min, pe_max),
        "roce": (roce_min, roce_max), "de": (de_min, de_max),
        "promoter": (promoter_min, promoter_max), "opm": (opm_min, opm_max), "npm": (npm_min, npm_max),
    }
    for key, (lo, hi) in bounds.items():
        col = RANGES[key]
        if lo is not None:
            where.append(f"{col} >= %s"); params.append(lo)
        if hi is not None:
            where.append(f"{col} <= %s"); params.append(hi)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    # Nulls always last, so unscored or unrated stocks do not push the top of the list down
    sql = (BASE_SQL + f"""
SELECT symbol, company, sector, segment, price, quality, pb, roe, roce, de, promoter, opm, npm,
       pe, peg, undervalued, conviction, verdict,
       COUNT(*) OVER () AS total
FROM base
{where_sql}
ORDER BY {sort_col} {direction} NULLS LAST, symbol ASC
LIMIT %s OFFSET %s
""")
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params + [limit, offset])
        cols = [d.name for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    total = rows[0]["total"] if rows else 0
    for r in rows:
        r.pop("total", None)
        for k in ("price", "quality", "pb", "roe", "roce", "de", "promoter", "opm", "npm",
                  "pe", "peg", "conviction"):
            if r.get(k) is not None:
                r[k] = float(r[k])
    return {
        "status": "ok",
        "total": total,
        "offset": offset,
        "limit": limit,
        "rows": rows,
        "asOf": datetime.datetime.now().isoformat(),
    }
