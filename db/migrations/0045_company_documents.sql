-- Documents section of each Screener company page: annual reports, concalls and similar, with their filing links.
CREATE TABLE IF NOT EXISTS company_documents (
    security_id   BIGINT NOT NULL,
    doc_type      TEXT NOT NULL,       -- e.g. 'Annual reports', 'Concalls'
    title         TEXT NOT NULL,       -- e.g. 'Annual Report 2026'
    doc_year      INTEGER,
    url           TEXT NOT NULL,
    source        TEXT,                -- e.g. 'bse'
    source_as_of  DATE NOT NULL,
    PRIMARY KEY (security_id, url)
);
