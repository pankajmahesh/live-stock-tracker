-- Price history for removed or delisted-candidate stocks, for backtests only (not part of the live universe)
CREATE TABLE IF NOT EXISTS backtest_prices_extra (
    symbol     TEXT NOT NULL,
    trade_date DATE NOT NULL,
    close      NUMERIC(14,4) NOT NULL,
    volume     BIGINT,
    PRIMARY KEY (symbol, trade_date)
);
