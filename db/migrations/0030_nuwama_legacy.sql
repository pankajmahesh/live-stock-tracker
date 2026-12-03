-- Nuwama legacy list: managed by hand from the app (add / delete). Stocks come from securities only.
CREATE TABLE IF NOT EXISTS nuwama_legacy (
    security_id BIGINT PRIMARY KEY REFERENCES securities(id),
    added_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
