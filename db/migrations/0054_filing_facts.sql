-- Facts extracted from company filings by the local model. A fact is stored only with the quote it came from;
-- 'verified' is true when the quote appears in the filing text and the value appears in the quote.
CREATE TABLE IF NOT EXISTS filing_facts (
    id            BIGSERIAL PRIMARY KEY,
    symbol        TEXT NOT NULL,
    filing        TEXT NOT NULL,            -- file name of the extracted text
    fact_type     TEXT NOT NULL,            -- us_share, export_share, customer_concentration, tariff_comment
    value         TEXT,
    period        TEXT,
    quote         TEXT,
    char_offset   INTEGER,                  -- position of the quote in the extracted text (page numbers are not in the text)
    verified      BOOLEAN NOT NULL,
    reason        TEXT,                     -- why a fact failed verification, empty when verified
    model         TEXT NOT NULL,
    extracted_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS filing_facts_symbol_idx ON filing_facts (symbol, fact_type);
