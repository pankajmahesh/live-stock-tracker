# Claude Code Guidelines: Live Portfolio Tracker (current state, Oct 2026)

This file describes the system as it is now. Older notes about a SQLite database, a 3-tier learning
system, and the Sep/Oct phase dates are obsolete. Those modules are archived and removed.

## What the system is
- NSE stock screener for 893 stocks (see `securities`), with a quality score, model-based conviction
  scores, and a frozen value rule that is being forward tested.
- **Status:** no validated edge yet. The conviction score showed no predictive power in historical tests.
  The value rule showed a small, unproven tilt. Confidence comes only from the forward test (first 3-month
  results around January 2027). Do not present any BUY as a validated recommendation.

## Architecture
- **Database:** PostgreSQL 15 on port 5433, database `portfolio_tracker`. This is the only source of truth.
  Connection: `db/*.py` use `TARGET` (see `assets/pg.py` for the app).
- **Backend:** FastAPI in `assets/backend.py` (port 8000). Routes are added in `assets/value_signals_api.py`
  and `assets/agents_live_api.py`. `assets/blueprints/` is not loaded (its package import is broken, pending fix).
- **Frontend:** Vite/React on port 9000, `src/components/` (HomePage, LiveSystemStatus, EventsPanel,
  Top15View, LegacyView).
- **Prices:** Google Sheet (every 30 seconds in market hours, `assets/pg_sheet_import.py`) with Yahoo fallback.
  Daily closes go to `prices_daily` after close (`db/append_daily_close.py`, 15:45 weekdays).
- **Fundamentals:** Screener company pages captured with Chrome (`db/capture_screener_pages.py`, two workers only).
  Stored in `screener_pages`; parsed into `screener_top_ratios`, `annual_history_screener`, `company_documents`,
  `company_peers` and `company_peer_summary`.
- **Quality score:** `db/score_conviction.py` (model `quality_rules_v2`), rebuilt by `db/refresh_final.py`.
- **Conviction (live):** local Ollama models (mistral:7b, qwen2.5:7b) via `assets/ollama_conviction_engine.py`,
  stored in `ollama_conviction`.
- **Model comparison (not live):** cloud models via `db/model_compare.py` and `db/weekly_nemotron.py`, stored in
  `ollama_model_compare`. Keys are read from `~/.config/stockscreener/ollama_cloud_key`, never from code.
- **Forward test:** `db/forward_log.py` (two frozen rules, monthly snapshot: `value_roe_v1` = P/B plus ROE,
  `value_pb_v2` = P/B only, first run 20 Oct 2026) and `db/model_picks.py` (model picks).
- **Historical factor test:** `db/factor_test_history.py` (2016-2025, point in time). Cheap P/B was the only strong,
  steady factor (+29.5 points best fifth vs worst). ROE, ROCE, margin and low debt were negative, and peer-relative
  P/B did not beat plain P/B. Survivorship bias likely flatters these results.
- **Calendar:** `upcoming_events` (from announcements), built by `db/build_upcoming_events.py`, served at
  `/api/events/upcoming`, shown in `CalendarPanel`. The Screener capture script rebuilds all derived tables when it finishes.

## Scheduled jobs (cron, weekdays unless noted)
- 15:45 and 18:30 `db/append_daily_close.py`: daily closes (18:30 catches a close the 15:45 run missed; it only inserts missing rows).
- 16:30 `db/daily_pipeline.py`: rebuild final table, Ollama for top 60 plus Top 15, Top 15 snapshot.
- Monday 20:00 `db/weekly_nemotron.py`: weekly full run. Default model is local `qwen2.5:7b` (gemma4:26b was stopped for memory use; cloud nemotron is unavailable). It saves picks only if at least one stock scored. Context capped at 8192 to stay under 20 GB.
- 18:45 daily `db/forward_log.py score`; 1st of month 18:30 `db/forward_log.py snapshot`.
- 18:00 daily `caffeinate -i -t 3600` keeps the Mac awake for the 18:45 job. The Monday weekly run is also wrapped in `caffeinate -i`.
- Every 5 minutes `tools/healthcheck/healthcheck.sh` (restarts Postgres, backend, frontend if down).
- The backend runs the 30-second sheet import and its own scheduler. A backend restart resets that scheduler.

## Operating principles
- **Data-driven system, AI as the operator.** Decisions come from data: rules, scores and tests on stored history.
  AI does not make the investment call. AI (LLMs and agents) runs jobs in parallel and does the work faster.
  Scores and forward tests stay rule-based.
- **Agents do one job each.** No duplicate work between agents. Scheduled jobs are reported as jobs, not agents.
- **US and Indian stocks live in separate tables.** Indian: `securities` and the Screener tables. US: `us_fundamentals`
  and `us_pages_raw`. Never mix them.

## Rules for working here
- **Screener:** keep two workers. Three workers caused "too many requests". Capture uses Chrome's front window,
  which must be the pankaj.mahesh@gmail.com profile. Pages without a logout marker are rejected.
  To re-capture stocks already captured today: `db/capture_screener_pages.py --force --symbols A,B,C`.
- **Missing P/B:** when Screener omits "Price to book", it is calculated as current price / book value
  (done for today's pages on 19 Oct). Re-run `db/refresh_final.py` after any parse change.
- **Deletions:** use `db/remove_securities.py` (one transaction, sweeps every table with `security_id`). Then
  delete `data/screener_json/<SYM>.json` and clear orphan rows in `annual_history_screener`.
- **Forward test rules are frozen.** Change a rule only by creating a new `rule_id`. Never edit past runs.
- **Cloud quota:** check usage before large runs. Full 815-stock nemotron run is about 20% of the monthly allowance.
- **Restarting the backend** stops any Ollama job running inside it. Check the job first.
- **Do not add em dashes** in user-facing text.

## Health checks
- `curl http://localhost:8000/api/health` (backend and Ollama)
- `curl http://localhost:8000/api/agents/live` (agent status and data metrics)
- `curl http://localhost:8000/api/top15/conviction` (current Top 15)
- Counts: `SELECT COUNT(*) FROM securities` should be 893 (or the current universe size).

## Known gaps
- `igraph` is not installed, so code-review-graph uses a simpler grouping method.
- `assets/blueprints/__init__.py` imports `learning_bp`, which is archived. The blueprint package is not loaded.
- GOCLCORP and VEDL are on the value list with negative margins. KOVAI, SILVERTUC and GRAUWEIL have unexplained
  price jumps. INDIAGLYCO needs a demerger adjustment in price history.
- Peer and document tables are snapshots. They are overwritten on each load and need dated history before
  they can be used in a backtest.

## Key commands
- Forward-test status: `./venv/bin/python db/forward_log.py report`; `./venv/bin/python db/model_picks.py report`
- Rebuild peer summary: `./venv/bin/python db/build_company_peers.py && ./venv/bin/python db/build_peer_summary.py`
- Rebuild documents: `./venv/bin/python db/build_company_documents.py`
- Rebuild announcements: `./venv/bin/python db/build_company_events.py`
- Migrations: `./venv/bin/python db/migrate.py` (applies `db/migrations/*.sql` in order; latest is 0049)
