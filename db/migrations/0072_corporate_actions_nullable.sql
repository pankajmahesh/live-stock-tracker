-- A bad print has no previous close or ratio of its own, so those columns can be NULL for data_error rows.
ALTER TABLE corporate_actions ALTER COLUMN prev_close DROP NOT NULL, ALTER COLUMN ratio DROP NOT NULL;
