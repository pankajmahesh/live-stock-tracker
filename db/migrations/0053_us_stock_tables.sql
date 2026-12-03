-- US stocks: raw captured pages (TradingView, Yahoo fallback) and parsed fundamentals, one row per ticker per day and source.
CREATE TABLE IF NOT EXISTS us_pages_raw (
    ticker        TEXT NOT NULL,
    as_of_date    DATE NOT NULL,
    source        TEXT NOT NULL,            -- 'tradingview' or 'yahoo'
    url           TEXT,
    page_html     TEXT,
    fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, as_of_date, source)
);

CREATE TABLE IF NOT EXISTS us_fundamentals (
    ticker              TEXT NOT NULL,
    as_of_date          DATE NOT NULL,
    company             TEXT,
    sector              TEXT,
    exchange            TEXT,
    price               NUMERIC,
    market_cap_usd      NUMERIC,
    pe_ttm              NUMERIC,
    eps_ttm             NUMERIC,
    dividend_yield_pct  NUMERIC,
    source              TEXT NOT NULL,      -- 'tradingview' or 'yahoo'
    fetched_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, as_of_date)
);
