-- Announcements and corporate events from the Screener company pages (announcements feed).
CREATE TABLE IF NOT EXISTS company_events (
    security_id   BIGINT NOT NULL,
    event_time    TIMESTAMPTZ NOT NULL,
    title         TEXT NOT NULL,
    detail        TEXT,
    link          TEXT,
    source_as_of  DATE NOT NULL,
    PRIMARY KEY (security_id, event_time, title)
);
CREATE INDEX IF NOT EXISTS idx_company_events_time ON company_events (event_time DESC);
