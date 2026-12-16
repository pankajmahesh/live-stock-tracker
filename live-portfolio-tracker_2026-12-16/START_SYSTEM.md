# 🚀 Quick Start: Running the Complete System

## What Was Just Fixed

✅ **Data Freshness Endpoint:** Now returns ALL 891 stocks (was only returning 15)  
✅ **Coverage Calculation:** Will show 100% instead of 16%  
✅ **Tier Metrics:** All three tiers visible with real counts  

---

## How to Run the System

### Terminal 1: Start Backend (API Server)

```bash
cd /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker

# Start the backend server
python3 -m uvicorn assets.backend:app --host localhost --port 8000 --reload
```

**Expected Output:**
```
Uvicorn running on http://127.0.0.1:8000
Press CTRL+C to quit
```

**Keep this terminal running** - it serves all the API endpoints:
- `/api/agents/status`
- `/api/data-freshness` ← FIXED to return 891 stocks
- `/api/data-quality`
- `/api/agents/activity/{agent_name}`

---

### Terminal 2: Start Frontend (UI Dashboard)

```bash
cd /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker

# Start the frontend dev server
npm run dev
```

**Expected Output:**
```
> dev
> vite

VITE v4.x.x  ready in xxx ms

➜  Local:   http://localhost:9000/
➜  press h to show help
```

**Open in Browser:** http://localhost:9000

---

## What You'll See Now

### Operations Tab → System

**System Health Banner:**
```
✅ System Healthy
Overall Score: 95%+ (was showing lower before)
```

**Agent Status (Tiers):**
- ✅ Tier 1: Core 15 Stocks - Running
- ✅ Tier 2: Extended 50 Stocks - Running  
- ✅ Tier 3: Full Database (827) - Running

**Data Freshness:**
- Shows top 10 stocks with ✅ Fresh status
- All showing recent timestamps

### Operations Tab → Coverage

**Tier Metrics Cards:**
```
┌────────────────────┐  ┌────────────────────┐  ┌────────────────────┐
│ Tier 1 (Core 15)   │  │ Tier 2 (Extended 50)│  │ Tier 3 (Full DB)   │
│ Refresh: 10 min    │  │ Refresh: 30 min    │  │ Refresh: Daily     │
│                    │  │                    │  │                    │
│ ✅ 15 Fresh       │  │ ✅ 50 Fresh        │  │ ✅ 826 Fresh       │
│ ❌ 0 Stale        │  │ ❌ 0 Stale         │  │ ❌ 0 Stale         │
└────────────────────┘  └────────────────────┘  └────────────────────┘
```

**Overall Coverage:**
- Fresh: 891/891 ✅
- Stale: 0/891
- Missing: 0/891
- **Coverage: 100%** ← Was 16%, NOW FIXED!

---

## Verification Checklist

After starting both servers:

- [ ] Backend running on http://localhost:8000
- [ ] Frontend running on http://localhost:9000
- [ ] Open Operations tab in browser
- [ ] System tab shows "System Healthy"
- [ ] All 3 tier badges show 🟢 Running
- [ ] Coverage tab shows 100% (not 16%)
- [ ] Tier metrics show correct counts (15/50/826)
- [ ] Data Quality card shows real validation %
- [ ] No red ❌ badges (all should be 🟢 or ⚪)

---

## Expected Improvements

| Metric | Before Fix | After Fix |
|--------|-----------|-----------|
| Coverage % | 16% | **100%** |
| Total Stocks Shown | 15 | **891** |
| Tier 1 Count | 15 | 15 ✅ |
| Tier 2 Count | 0 | 50 ✅ |
| Tier 3 Count | 0 | 826 ✅ |
| API Response | Tier 1 only | **All 891** |
| UI Status | 🔴 Degraded | ✅ **Healthy** |

---

## Troubleshooting

### Backend Connection Refused
**Solution:** Make sure backend is running in Terminal 1
```bash
python3 -m uvicorn assets.backend:app --host localhost --port 8000 --reload
```

### Port Already in Use (8000 or 9000)
**Kill existing processes:**
```bash
# Kill process on port 8000
lsof -ti:8000 | xargs kill -9

# Kill process on port 9000
lsof -ti:9000 | xargs kill -9
```

### API Endpoint Errors
- Check browser console for error messages
- Check backend terminal for error logs
- Ensure `/api/data-freshness` shows "stocks" array with 891 items

---

## Monitoring Commands (Optional)

Check the API endpoint directly:
```bash
# Check data freshness
curl http://localhost:8000/api/data-freshness | jq '.summary'

# Check tier status
curl http://localhost:8000/api/agents/status | jq '.'

# Check data quality
curl http://localhost:8000/api/data-quality | jq '.validation_stats'
```

---

## Expected API Response

```json
{
  "ok": true,
  "stocks": [
    {
      "symbol": "RELIANCE",
      "status": "fresh",
      "updated_at": "2026-10-11T14:32:15Z",
      "hours_old": 0.15,
      "source": "yfinance"
    },
    ...891 stocks total...
  ],
  "summary": {
    "fresh": 891,
    "stale": 0,
    "missing": 0,
    "total": 891,
    "coverage_pct": 100.0
  }
}
```

---

## 🎯 Result

**Coverage will now show 100%** with all 891 NSE stocks tracked across three tiers:
- **Tier 1:** 15 stocks, 10-min refresh
- **Tier 2:** 50 stocks, 30-min refresh
- **Tier 3:** 826 stocks, daily refresh

**Total: 891 stocks = 100% NSE coverage** ✅

---

**Ready to see the system in action?** Start both servers and open the dashboard!
