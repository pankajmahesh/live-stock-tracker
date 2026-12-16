-- Model-written summaries of company announcements. Labelled as LLM text; not a validated signal.
CREATE TABLE IF NOT EXISTS event_summaries (
    security_id   BIGINT NOT NULL,
    event_time    TIMESTAMPTZ NOT NULL,
    title         TEXT NOT NULL,
    summary       TEXT,
    llm_category  TEXT,
    direction     TEXT,
    model         TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, event_time, title)
);
