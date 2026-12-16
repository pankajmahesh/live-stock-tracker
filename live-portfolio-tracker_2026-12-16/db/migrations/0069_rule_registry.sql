-- Registry of every rule and its pass/fail criteria. Each criteria text is written before the result it judges.
-- Editing a criteria text after results exist is not allowed: create a new rule_id instead.
CREATE TABLE IF NOT EXISTS rule_registry (
    rule_id        TEXT PRIMARY KEY,
    description    TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('forward_test', 'backtest_only', 'retired', 'validated', 'not_validated')),
    recorded_on    DATE NOT NULL,        -- date the criteria were written
    decision_due   DATE,                 -- when pass/fail is decided (NULL if no decision is scheduled)
    pass_criteria  TEXT NOT NULL,
    fail_action    TEXT NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO rule_registry (rule_id, description, status, recorded_on, decision_due, pass_criteria, fail_action) VALUES
('value_roe_v1', 'Value rule: P/B low plus ROE high, monthly forward calls (db/forward_log.py). Frozen 2026-10-15.',
 'forward_test', '2026-12-14', '2027-12-31',
 'Decided on 31 Dec 2027. PASS only if (a) the mean BUY-call excess return vs the run median is above 0 at 12 months, '
 '(b) it is above 0 at 6 months, and (c) it is above 0 in at least 3 of the 4 runs that have 12-month data. '
 'Jan 2027 (3-month) is a report only: one 3-month window cannot validate or reject the rule.',
 'Status becomes not_validated and the rule is retired. A new idea needs a new rule_id and its own criteria written first.'),
('value_pb_v2', 'Value rule: P/B alone, monthly forward calls (db/forward_log.py). Frozen 2026-10-20.',
 'forward_test', '2026-12-14', '2027-12-31',
 'Same test as value_roe_v1: decided on 31 Dec 2027. PASS only if the mean BUY-call excess return vs the run median is above 0 at 12 months, '
 'above 0 at 6 months, and above 0 in at least 3 of the 4 runs with 12-month data. Jan 2027 is a report only.',
 'Status becomes not_validated and the rule is retired. A new idea needs a new rule_id and its own criteria written first.'),
('approved_screen_bullish_v1', 'Bullish Top 15: fundamentals gates plus bullish technical read, ranked by momentum (db/bullish_top15_rule.py). '
 'Back-test only; not in the forward log.',
 'backtest_only', '2026-12-14', NULL,
 'Not validated. The back-test (48 scored months, split-adjusted) shows +0.08% a month, t 0.14, which is not significant. '
 'It can only be validated by a forward record under a new rule_id, with the same test as value_roe_v1 and a decision date 12 months after its first run. '
 'Starting that forward record needs approval.',
 'Stays not_validated. No changes to its selection logic on the back-test result.'),
('conviction_ollama_v1', 'Ollama conviction score (ollama_conviction). Historical test showed no predictive power (CLAUDE.md, Oct 2026).',
 'retired', '2026-12-14', NULL,
 'Retired: historical test failed. Not used for any call.',
 'Stays retired unless a new rule_id with its own test is written.')
ON CONFLICT (rule_id) DO NOTHING;
