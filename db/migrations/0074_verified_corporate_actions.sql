-- Corporate actions checked against an exchange or company source. The detector never overwrites these rows.
--   verified_split: adjusted in back-tests with factor (as split_like).
--   verified_move:  a real price move with no corporate action; kept raw and not treated as a bad print.
ALTER TABLE corporate_actions ADD COLUMN IF NOT EXISTS source TEXT;
ALTER TABLE corporate_actions DROP CONSTRAINT IF EXISTS corporate_actions_kind_check;
ALTER TABLE corporate_actions ADD CONSTRAINT corporate_actions_kind_check
    CHECK (kind IN ('split_like', 'unexplained', 'data_error', 'verified_split', 'verified_move'));
INSERT INTO corporate_actions (security_id, ex_date, prev_close, close_price, ratio, kind, factor, source)
SELECT s.id, DATE '2026-12-10', 692.0, 152.0, 0.219653, 'verified_split', 0.2,
       'Face value split 1:5 (Rs 5 to Rs 1), record and ex-date 10 Dec 2026. Source: IPO Guru, Trendlyne, Multibagg (approval status unclear in one source)'
FROM securities s WHERE s.symbol = 'KAPSTON'
ON CONFLICT (security_id, ex_date) DO UPDATE SET kind = EXCLUDED.kind, factor = EXCLUDED.factor, source = EXCLUDED.source;
INSERT INTO corporate_actions (security_id, ex_date, prev_close, close_price, ratio, kind, factor, source)
SELECT s.id, DATE '2020-03-26', 301.20, 437.00, 1.450233, 'verified_move', NULL,
       'Real market move: shares rose about 45% to Rs 437 on the market-wide rally. Source: Business Standard, Business Today'
FROM securities s WHERE s.symbol = 'INDUSINDBK'
ON CONFLICT (security_id, ex_date) DO UPDATE SET kind = EXCLUDED.kind, factor = EXCLUDED.factor, source = EXCLUDED.source;
