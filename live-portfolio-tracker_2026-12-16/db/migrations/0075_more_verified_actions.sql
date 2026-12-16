-- More corporate actions checked against company or exchange sources (see the source column for each).
-- verified_split: adjusted in back-tests. verified_move: real non-split event, kept raw; the stock is withheld for that month.
INSERT INTO corporate_actions (security_id, ex_date, prev_close, close_price, ratio, kind, factor, source)
SELECT s.id, v.ex, v.prev, v.close, v.ratio, v.kind, v.factor, v.src
FROM (VALUES
  ('CONCORDBIO', DATE '2026-11-04', 1221.0, 658.0, 0.538903, 'verified_split', 0.5,
   '1:1 bonus, record and ex-date 4 Nov 2026. Source: Kotak Neo, DSIJ, Pocketful, Investywise'),
  ('PASHUPATI', DATE '2026-11-16', 88.09, 33.35, 0.37859, 'verified_split', 0.4,
   '3:2 bonus, record and ex-date 13 Nov 2026. No price row on 12-13 Nov; first row after is 16 Nov. Source: IIFL, IPO Guru'),
  ('JSLL', DATE '2025-06-03', 2051.459, 445.57, 0.217197, 'verified_split', 0.2,
   'Sub-division Rs 10 to Rs 2 (1:5). Sources give record date 12 Jun 2025; the price level changes on 3 Jun in our data, so 3 Jun is used. Source: Trendlyne, IIFL, Pocketful'),
  ('INDIAGLYCO', DATE '2026-09-02', 1111.7, 236.2, 0.212467, 'verified_move', NULL,
   'Demerger into IGL Spirits and Ennature Bio Pharma: effective 1 Sep 2026, record 2 Sep 2026. Not a split; kept raw. Source: NSE filing via IndianPharmaPost, Multibagg'),
  ('TRIVENI', DATE '2026-07-22', 469.4234, 274.2867, 0.584306, 'verified_move', NULL,
   'Triveni Engineering demerger of Triveni Power Transmission, record date 22 Jul 2026. Not a split; kept raw. Source: Angel One')
) AS v(sym, ex, prev, close, ratio, kind, factor, src)
JOIN securities s ON s.symbol = v.sym
ON CONFLICT (security_id, ex_date) DO UPDATE SET kind = EXCLUDED.kind, factor = EXCLUDED.factor,
    source = EXCLUDED.source, prev_close = EXCLUDED.prev_close, close_price = EXCLUDED.close_price, ratio = EXCLUDED.ratio;
