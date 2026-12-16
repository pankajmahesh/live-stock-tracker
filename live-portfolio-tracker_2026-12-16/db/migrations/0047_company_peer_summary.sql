-- One row per company: how it compares with its Screener peer group (rebuilt from company_peers).
CREATE TABLE IF NOT EXISTS company_peer_summary (
    security_id          BIGINT PRIMARY KEY,
    peer_count           INTEGER,         -- peers excluding the company itself
    peer_median_pe       NUMERIC(10,2),
    pe                   NUMERIC(10,2),
    pe_vs_peer_median_pct NUMERIC(10,2),  -- negative = cheaper than the peer median
    pe_rank              INTEGER,         -- 1 = lowest P/E in the group
    roe_pct              NUMERIC(10,2),
    roe_rank             INTEGER,         -- 1 = highest ROE in the group
    mcap_cr              NUMERIC(16,2),
    mcap_rank            INTEGER,         -- 1 = largest market cap in the group
    group_size           INTEGER,         -- company plus peers
    refreshed_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
