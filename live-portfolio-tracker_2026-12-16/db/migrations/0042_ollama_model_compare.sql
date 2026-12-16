-- Side-by-side test of a candidate Ollama model against the live conviction scores.
-- Nothing here feeds the live ranking; ollama_conviction is not written by the comparison.
CREATE TABLE IF NOT EXISTS ollama_model_compare (
    symbol            TEXT NOT NULL,
    model             TEXT NOT NULL,
    run_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    conviction        NUMERIC(6,2),
    trend             TEXT,
    verdict           TEXT,
    status            TEXT,
    live_conviction   NUMERIC(6,2),
    PRIMARY KEY (symbol, model, run_at)
);
