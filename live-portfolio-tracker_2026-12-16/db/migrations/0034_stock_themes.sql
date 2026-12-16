-- Theme tags per stock (a stock can have several). Source: db/theme_map.py, reviewed by hand.
CREATE TABLE IF NOT EXISTS stock_themes (
    security_id BIGINT NOT NULL REFERENCES securities(id),
    theme       TEXT NOT NULL,
    needs_review BOOLEAN NOT NULL DEFAULT false,
    PRIMARY KEY (security_id, theme)
);
