-- Upcoming board meetings for results and dividend record dates, extracted from company_events.
CREATE TABLE IF NOT EXISTS upcoming_events (
    security_id  bigint      NOT NULL,
    event_type   text        NOT NULL CHECK (event_type IN ('results', 'dividend_record')),
    event_date   date        NOT NULL,
    source_title text,
    source_time  timestamptz,
    link         text,
    amount_text  text,
    PRIMARY KEY (security_id, event_type, event_date)
);
CREATE INDEX IF NOT EXISTS upcoming_events_date_idx ON upcoming_events (event_date);
