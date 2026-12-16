-- Ollama conviction score per stock (written by assets/conviction_tracker.py). One current row per stock.
CREATE TABLE IF NOT EXISTS ollama_conviction (
    security_id     BIGINT PRIMARY KEY REFERENCES securities(id),
    conviction_score NUMERIC(6,2) NOT NULL,
    previous_score  NUMERIC(6,2),
    quality_passed  BOOLEAN NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
