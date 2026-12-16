-- Two-model agreement: each stock is scored by both models; the stored score is their mean and records whether they agree
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS conviction_a NUMERIC(6,2);
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS conviction_b NUMERIC(6,2);
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS model_a TEXT;
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS model_b TEXT;
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS agreement_gap NUMERIC(6,2);
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS confident BOOLEAN;
