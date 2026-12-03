-- Business description from the Screener "About" section, plus a short business segment label.
-- about_text is captured from screener_pages. business_segment is derived by a local model
-- (segment_method records how), so it can be checked and re-derived.
CREATE TABLE IF NOT EXISTS company_profile (
    security_id      BIGINT PRIMARY KEY REFERENCES securities(id),
    about_text       TEXT,
    about_as_of      DATE,
    business_segment TEXT,
    segment_method   TEXT,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
