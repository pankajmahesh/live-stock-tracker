-- One-line Ollama insight (the reasoning sentence) saved with each conviction score
ALTER TABLE ollama_conviction ADD COLUMN IF NOT EXISTS insight TEXT;
