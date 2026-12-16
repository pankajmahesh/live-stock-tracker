-- 0016_manual_inputs.sql
-- Values entered by hand from a named external source. Each keeps its source, its as-of text and a note,
-- so a reviewer can see exactly where it came from. Used only where the main sources have no value.
CREATE TABLE manual_inputs (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    field_name   TEXT NOT NULL CHECK (field_name IN ('roe')),
    value        NUMERIC(8,4) NOT NULL,      -- decimal fraction (0.2167 = 21.67%)
    source       TEXT NOT NULL,
    as_of_text   TEXT,                       -- the date as stated by the source ('undated' if none)
    note         TEXT,
    entered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (security_id, field_name, source)
);
