-- Keep the AI layer's tables in their own schema so the project builds and runs without it.
-- The project never reads from schema ai. The AI layer lives outside the project folder and
-- talks to the project only through the database.
CREATE SCHEMA IF NOT EXISTS ai;
ALTER TABLE IF EXISTS public.code_changes SET SCHEMA ai;
ALTER TABLE IF EXISTS public.analysis_notes SET SCHEMA ai;
