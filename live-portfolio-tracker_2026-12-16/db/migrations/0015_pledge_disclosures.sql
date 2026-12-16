-- 0015_pledge_disclosures.sql
-- Promoter-group pledge from NSE shareholding-pattern filings (XBRL).
-- pledged_pct = encumbered (pledged) shares as % of total shares held by the promoter and promoter group.
CREATE TABLE pledge_disclosures (
    security_id      BIGINT NOT NULL REFERENCES securities(id),
    as_of_date       DATE NOT NULL,           -- shareholding date of the filing
    pledged_pct      NUMERIC(6,2) CHECK (pledged_pct BETWEEN 0 AND 100),
    filing_url       TEXT NOT NULL,
    raw_payload_id   BIGINT REFERENCES raw_payloads(id),
    fetched_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
