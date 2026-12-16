-- Top 15 picks per candidate model (and the live Top 15 as baseline), with forward returns.
CREATE TABLE IF NOT EXISTS model_picks (
    source        TEXT NOT NULL,            -- model name, or 'live'
    pick_date     DATE NOT NULL,
    rank          INTEGER NOT NULL,
    symbol        TEXT NOT NULL,
    conviction    NUMERIC(6,2),
    price_at_pick NUMERIC(14,4),
    ret_3m        NUMERIC(10,4),
    ret_6m        NUMERIC(10,4),
    ret_12m       NUMERIC(10,4),
    bench_3m      NUMERIC(10,4),
    bench_6m      NUMERIC(10,4),
    bench_12m     NUMERIC(10,4),
    PRIMARY KEY (source, pick_date, rank)
);
