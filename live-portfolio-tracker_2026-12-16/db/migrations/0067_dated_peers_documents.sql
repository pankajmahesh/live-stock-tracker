-- Peer and document rows are now kept per Screener capture date (source_as_of), not overwritten.
-- Before: one set per stock, so every rebuild replaced the last. After: one set per stock per date.
ALTER TABLE company_peers DROP CONSTRAINT IF EXISTS company_peers_pkey;
ALTER TABLE company_peers ADD PRIMARY KEY (security_id, peer_rank, source_as_of);
ALTER TABLE company_documents DROP CONSTRAINT IF EXISTS company_documents_pkey;
ALTER TABLE company_documents ADD PRIMARY KEY (security_id, url, source_as_of);
CREATE INDEX IF NOT EXISTS idx_company_peers_security_date ON company_peers (security_id, source_as_of DESC);
