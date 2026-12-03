-- Dated copy of each quality score, so later returns can test the model on data it has not seen
CREATE TABLE IF NOT EXISTS quality_score_snapshots (
    model_version  TEXT NOT NULL,
    as_of_date     DATE NOT NULL,
    security_id    BIGINT NOT NULL REFERENCES securities(id),
    status         TEXT NOT NULL,
    score          NUMERIC(6,2),
    components     JSONB NOT NULL,
    PRIMARY KEY (model_version, as_of_date, security_id)
);
