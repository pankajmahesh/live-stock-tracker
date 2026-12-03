-- Full text of company filings, so the extraction reads from the database (the same source the facts point back to).
CREATE TABLE IF NOT EXISTS filing_texts (
    id            BIGSERIAL PRIMARY KEY,
    symbol        TEXT NOT NULL,            -- NSE symbol, or a placeholder when the filing is for another entity
    filing        TEXT NOT NULL,            -- short name, e.g. indiaglyco_ar_2025-26
    entity        TEXT,                     -- the company the document is actually about
    doc_type      TEXT,                     -- annual_report, brsr, results, presentation, letter
    source_url    TEXT,
    pdf_path      TEXT,                     -- copy of the original PDF inside the project
    text          TEXT NOT NULL,
    text_sha256   TEXT NOT NULL,
    loaded_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (symbol, filing)
);
