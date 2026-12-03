-- 0014_strict_rule_all.sql
-- Strict rule flag for every security, computed from stored data (the tab flag only covers tab 500 / tab 130 rows).
-- Each criterion value is kept in detail, so every flag can be traced.
CREATE TABLE strict_rule_all (
    security_id      BIGINT PRIMARY KEY REFERENCES securities(id),
    checked_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    strict_rule      BOOLEAN,            -- TRUE all pass, FALSE any fails, NULL no failure but data missing
    failed_criteria  TEXT[] NOT NULL DEFAULT '{}',
    unknown_criteria TEXT[] NOT NULL DEFAULT '{}',
    detail           JSONB NOT NULL DEFAULT '{}'::jsonb
);
