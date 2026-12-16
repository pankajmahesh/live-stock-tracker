-- Locked values that every Screener capture must keep. A BEFORE trigger on screener_top_ratios replaces the
-- scraped stock_pe with the locked value on every insert and update, so later captures cannot overwrite it.
CREATE TABLE IF NOT EXISTS manual_overrides (
    security_id  BIGINT NOT NULL,
    field        TEXT NOT NULL,
    value        NUMERIC(14,4) NOT NULL,
    reason       TEXT NOT NULL,
    set_on       DATE NOT NULL DEFAULT CURRENT_DATE,
    PRIMARY KEY (security_id, field)
);

INSERT INTO manual_overrides (security_id, field, value, reason)
SELECT s.id, 'stock_pe', v.val, 'P/E as given by the user on 14 Dec 2026; Screener shows a different figure'
FROM (VALUES ('NYKAA', 324.0), ('MFSL', 265.0), ('CHOICEIN', 71.4)) AS v(sym, val)
JOIN securities s ON s.symbol = v.sym
ON CONFLICT (security_id, field) DO NOTHING;

CREATE OR REPLACE FUNCTION apply_manual_pe() RETURNS trigger AS $$
BEGIN
    SELECT value INTO NEW.stock_pe FROM manual_overrides
    WHERE security_id = NEW.security_id AND field = 'stock_pe';
    RETURN NEW;   -- when there is no override, SELECT INTO leaves NEW.stock_pe unchanged
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_manual_pe ON screener_top_ratios;
CREATE TRIGGER trg_manual_pe BEFORE INSERT OR UPDATE OF stock_pe ON screener_top_ratios
    FOR EACH ROW EXECUTE FUNCTION apply_manual_pe();

-- Apply the locked values to the rows already stored (every date, so no older row keeps the Screener figure).
UPDATE screener_top_ratios r SET stock_pe = m.value
FROM manual_overrides m
WHERE m.security_id = r.security_id AND m.field = 'stock_pe';
