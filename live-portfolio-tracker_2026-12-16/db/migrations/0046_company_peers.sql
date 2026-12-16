-- Peer comparison table from each Screener company page (the subject company is included as a row).
CREATE TABLE IF NOT EXISTS company_peers (
    security_id       BIGINT NOT NULL,      -- company the page belongs to
    peer_rank         INTEGER NOT NULL,
    peer_name         TEXT NOT NULL,
    peer_screener_id  TEXT,
    cmp               NUMERIC(14,2),
    mcap_cr           NUMERIC(16,2),
    ind_pe            NUMERIC(10,2),
    pe                NUMERIC(10,2),
    roe_pct           NUMERIC(10,2),
    peg               NUMERIC(10,2),
    profit_growth_pct NUMERIC(10,2),
    eps_12m           NUMERIC(12,2),
    eps_var_3y_pct    NUMERIC(10,2),
    profit_var_3y_pct NUMERIC(10,2),
    source_as_of      DATE NOT NULL,
    PRIMARY KEY (security_id, peer_rank)
);
