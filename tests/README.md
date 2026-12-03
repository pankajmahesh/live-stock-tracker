# Test Suite: Live Portfolio Tracker

Comprehensive testing for Agent Workflow + Learning System (Tier 1 & 2).

## Test Structure

```
tests/
├── conftest.py                    # Pytest fixtures & configuration
├── test_db_sqlite.py             # Unit tests - Database layer
├── test_learning_engine.py       # Unit tests - Learning logic
├── test_api_endpoints.py         # Integration tests - API endpoints
├── test_agent_integration.py     # Integration tests - Agent workflow (1→2→3→4)
├── test_learning_system.py       # Integration tests - Learning system (Tier 1 & 2)
└── README.md                      # This file
```

## Running Tests

### Prerequisites
```bash
pip install pytest pytest-asyncio fastapi uvicorn
cd /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker
```

### Run All Tests
```bash
pytest tests/ -v
```

### Run Specific Test File
```bash
pytest tests/test_db_sqlite.py -v
pytest tests/test_agent_integration.py -v
```

### Run Specific Test Class
```bash
pytest tests/test_agent_integration.py::TestAgent1PriceFetcher -v
```

### Run Specific Test
```bash
pytest tests/test_api_endpoints.py::TestLearningAPIs::test_learning_status_endpoint -v
```

### Run with Coverage
```bash
pip install pytest-cov
pytest tests/ --cov=assets --cov-report=html
```

## Test Coverage

### Database Layer (test_db_sqlite.py)
- ✅ Schema creation (all 5 learning tables)
- ✅ Prediction recording (Tier 1 data)
- ✅ Outcome recording (EOD evaluation)
- ✅ Model accuracy tracking (Tier 1 learning core)
- ✅ Signal recording (Tier 2 data)
- ✅ Feature importance storage (Tier 2 output)

**Coverage:** `record_prediction()`, `record_outcome()`, `update_model_accuracy()`, `record_feature_signals()`, `save_feature_importance()`

### Learning Engine (test_learning_engine.py)
- ✅ Model weight calculation (Tier 1)
- ✅ Daily evaluation logic (EOD job)
- ✅ Learning dashboard metrics
- ✅ Pearson correlation analysis (Tier 2)
- ✅ Feature importance learning (Tier 2)
- ✅ Batch learning for all stocks

**Coverage:** `evaluate_daily_outcomes()`, `get_model_weights_for_stock()`, `get_learning_dashboard()`, `learn_feature_importance()`, `learn_all_stocks_feature_importance()`

### API Endpoints (test_api_endpoints.py)
- ✅ `/api/learning/status` — GET learning metrics
- ✅ `/api/learning/symbol/{symbol}` — GET symbol-specific learning
- ✅ `/api/learning/features/{symbol}` — GET feature importance
- ✅ `/api/learning/trigger-eod-eval` — POST manual EOD eval
- ✅ `/api/learning/trigger-tier2-learn` — POST manual Tier 2 learning
- ✅ `/api/agents/run/{symbol}` — GET agent workflow trigger
- ✅ Error handling (404, invalid inputs)

**Coverage:** All learning + agent endpoints

### Agent Workflow (test_agent_integration.py)
- ✅ Agent 1 (PriceFetcher) — real NSE prices
- ✅ Agent 2 (NewsAggregator) — news ranking via Ollama
- ✅ Agent 3 (AnalysisEngine) — trading analysis + conviction
- ✅ Agent 4 (DataPersistence) — database storage
- ✅ Full workflow (Agent 1→2→3→4)
- ✅ Multiple stocks (HCLTECH, TCS, INFY, WIPRO)
- ✅ Ollama model availability
- ✅ Error handling + retry logic

**Coverage:** Real NSE data, live news fetching, Ollama responses

### Learning System Integration (test_learning_system.py)
- ✅ Tier 1 flow: prediction → outcome → accuracy → weights
- ✅ Tier 2 flow: signals → correlation → feature importance
- ✅ Multiple stocks feature learning
- ✅ Learning dashboard progress
- ✅ Cross-system integration (agents → learning)
- ✅ Data integrity (predictions/outcomes/signals consistency)

**Coverage:** Full Tier 1 & 2 learning loops

## Test Data

### Real Stock Symbols
- HCLTECH (HCL Technologies)
- TCS (Tata Consultancy Services)
- INFY (Infosys)
- WIPRO (Wipro)

### Real Data Sources
- **Prices:** yfinance (live NSE prices)
- **News:** Newsapi/news aggregators (real articles)
- **Models:** Ollama (qwen2.5:7b, mistral, llama, etc.)

### Mock Data (where applicable)
- Prediction data: conviction scores, directions
- Outcome data: price movements, accuracy
- Feature signals: news sentiment, counts, intensities

## Expected Test Results

### Happy Path (All Systems Operational)
```
tests/test_db_sqlite.py ........................ PASSED
tests/test_learning_engine.py ................. PASSED
tests/test_api_endpoints.py ................... PASSED
tests/test_agent_integration.py ............... PASSED
tests/test_learning_system.py ................. PASSED

====== 50+ passed in ~30-60s ======
```

### With Missing Ollama
```
tests/test_agent_integration.py::TestOllamaIntegration .. SKIPPED
(Other tests pass)
```

### With No FastAPI
```
tests/test_api_endpoints.py ... SKIPPED
(Other tests pass)
```

## Debugging Failed Tests

### If Agent tests fail:
```bash
# Check Ollama is running
ollama list

# Check NSE connectivity
python3 -c "import yfinance; print(yfinance.Ticker('HCLTECH.NS').info)"

# Check backend is running
curl http://localhost:8000/api/learning/status
```

### If Database tests fail:
```bash
# Check database exists and has schema
sqlite3 assets/portfolio.db ".tables"

# Check learning tables
sqlite3 assets/portfolio.db "SELECT name FROM sqlite_master WHERE type='table';"
```

### If API tests fail:
```bash
# Start backend
cd assets && uvicorn backend:app --reload --port 8000

# Test endpoints manually
curl http://localhost:8000/api/learning/status
```

## Continuous Monitoring

### Post-Deployment Tests
Run these tests daily to verify system health:
```bash
pytest tests/test_learning_system.py -v  # Tier 1 & 2 working?
pytest tests/test_api_endpoints.py -v    # APIs responsive?
```

### Performance Benchmarks (TODO)
- Agent workflow latency (<30s per symbol)
- EOD evaluation time (<5min for 35 stocks)
- Tier 2 learning time (<10min)
- API response time (<500ms)

## Notes

- Tests use real data (yfinance, news APIs) — may have rate limits
- Ollama must be running for full integration tests
- Backend must be accessible at localhost:8000 for API tests
- Signal recording tests require 5+ days of data for meaningful correlation analysis
- Feature importance tests may show low accuracy with <480 predictions (5 days × 35 stocks × 4 cycles)

## Related Files

- `AGENTS_RUNNING.md` — System status & deployment checklist
- `PHASE_1_LEARNING_COMPLETE.md` — Phase 1 testing guide
- `PHASE_2_FEATURE_IMPORTANCE.md` — Phase 2 learning spec
- `DEPLOYMENT_PLAN.md` — Timeline + go/no-go checkpoints
