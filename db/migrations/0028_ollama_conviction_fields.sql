-- Ollama enrichment: trend and verdict saved with the conviction score
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS trend TEXT;
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS recommendation TEXT;
