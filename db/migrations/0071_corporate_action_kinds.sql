-- Adds data_error: a one-day spike that reverses the next day (bad row, not a corporate action).
-- split_like now covers splits (factor 1/n) and consolidations (factor m, prices before the date multiplied by m).
ALTER TABLE corporate_actions DROP CONSTRAINT IF EXISTS corporate_actions_kind_check;
ALTER TABLE corporate_actions ADD CONSTRAINT corporate_actions_kind_check
    CHECK (kind IN ('split_like', 'unexplained', 'data_error'));
