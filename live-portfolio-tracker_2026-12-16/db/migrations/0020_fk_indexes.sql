-- 0020_fk_indexes.sql
-- Index every foreign-key column that lacks one (faster joins, deletes and refreshes).
CREATE INDEX IF NOT EXISTS idx_agent_results_security_id ON agent_results (security_id);
CREATE INDEX IF NOT EXISTS idx_annual_financials_raw_payload_id ON annual_financials (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_continuous_thinking_security_id ON continuous_thinking (security_id);
CREATE INDEX IF NOT EXISTS idx_conviction_runs_quality_score_id ON conviction_runs (quality_score_id);
CREATE INDEX IF NOT EXISTS idx_data_quality_checks_security_id ON data_quality_checks (security_id);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_security_id ON data_quarantine (security_id);
CREATE INDEX IF NOT EXISTS idx_debate_results_conviction_run_id ON debate_results (conviction_run_id);
CREATE INDEX IF NOT EXISTS idx_earnings_events_raw_payload_id ON earnings_events (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_enrichment_job_items_conviction_run_id ON enrichment_job_items (conviction_run_id);
CREATE INDEX IF NOT EXISTS idx_enrichment_job_items_security_id ON enrichment_job_items (security_id);
CREATE INDEX IF NOT EXISTS idx_fundamental_source_snapshots_raw_payload_id ON fundamental_source_snapshots (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_model_accuracy_security_id ON model_accuracy (security_id);
CREATE INDEX IF NOT EXISTS idx_pledge_disclosures_raw_payload_id ON pledge_disclosures (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_predictions_conviction_run_id ON predictions (conviction_run_id);
CREATE INDEX IF NOT EXISTS idx_quality_scores_fundamental_snapshot_id ON quality_scores (fundamental_snapshot_id);
CREATE INDEX IF NOT EXISTS idx_raw_payloads_ingest_run_id ON raw_payloads (ingest_run_id);
CREATE INDEX IF NOT EXISTS idx_screener_company_summary_raw_payload_id ON screener_company_summary (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_screener_fundamentals_yearly_raw_payload_id ON screener_fundamentals_yearly (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_screener_metrics_raw_payload_id ON screener_metrics (raw_payload_id);
CREATE INDEX IF NOT EXISTS idx_sector_valuations_security_id ON sector_valuations (security_id);
CREATE INDEX IF NOT EXISTS idx_surprise_candidates_security_id ON surprise_candidates (security_id);
CREATE INDEX IF NOT EXISTS idx_synthetic_insider_signals_security_id ON synthetic_insider_signals (security_id);
CREATE INDEX IF NOT EXISTS idx_universe_members_security_id ON universe_members (security_id);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_security_id ON workflow_runs (security_id);
