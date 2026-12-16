-- Whole logged-in Screener.in company page per stock and day, stored once so it can be parsed without Chrome
CREATE TABLE IF NOT EXISTS screener_pages (
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    as_of_date   DATE NOT NULL,
    url          TEXT NOT NULL,
    page_html    TEXT NOT NULL,
    fetched_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
