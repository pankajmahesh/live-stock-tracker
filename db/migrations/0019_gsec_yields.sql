-- 0019_gsec_yields.sql
-- 10-year benchmark G-sec yield history (percent), from the NIFTY 10-year benchmark G-Sec series.
CREATE TABLE gsec_yields (
    tenor_years  INTEGER NOT NULL,
    yield_date   DATE NOT NULL,
    yield_pct    NUMERIC(8,4) NOT NULL CHECK (yield_pct > 0),
    source       TEXT NOT NULL,
    loaded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenor_years, yield_date)
);
