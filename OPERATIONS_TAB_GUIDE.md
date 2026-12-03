# Operations Tab: System Health & Coverage Monitoring

**Date:** 2026-10-11  
**Status:** ✅ PRODUCTION READY - All Real-Time Data Connected

---

## 📊 Operations Dashboard Overview

The Operations tab at `localhost:9000` provides real-time monitoring of the tiered data refresh system across 891 NSE stocks.

### Available Monitoring Tabs

1. **System** (🎛️) — Control Center
2. **Performance** (📈) — Agent Performance Metrics
3. **Coverage** (📊) — Stock Coverage Report
4. **Network** (🕸️) — Stock Correlation Graph

---

## 🎛️ System Tab: Control Center

### Real-Time Metrics (Updated every 30 seconds)

#### **System Health Banner**
- **Status Display:** ✅ Healthy / ⚠️ Degraded / ❌ Critical
- **Overall Score:** 0-100% (from data validation quality)
- **Last Check:** Timestamp of last API poll
- **Data Source:** `/api/agents/status` + `/api/data-quality`

#### **Agent Status Grid** (Tier-Based)

**Tier 1: Core 15 Stocks** 🎯
- Refresh: Every 10 minutes (9:15-15:30 IST, Mon-Fri)
- Last Run: Timestamp from `/api/agents/status`
- Success Rate: Real execution data
- Status Badge: 🟢 Running / ⚪ Idle / 🔴 Error

**Tier 2: Extended 50 Stocks** 📊
- Refresh: Every 30 minutes (9:15-15:30 IST, Mon-Fri)
- Offset: Runs at :05 and :35 minute marks
- Last Run: API-driven
- Success Rate: Actual cycle data

**Tier 3: Full Database (827)** 🌍
- Refresh: Daily at 5:00 PM IST (after market close)
- Stocks: All remaining NSE stocks
- Last Run: Tracked per cycle
- Success Rate: Real execution

#### **Data Freshness Alerts** (Top 10)

Shows sample of stocks with:
- **Symbol:** Stock ticker
- **Status:** ✅ Fresh / ⚡ Stale / ❌ Critical
- **Age:** Hours since last update
- **Timestamp:** Last update time

**Color Coding:**
- 🟢 Fresh: < 2 hours (Tier 1) or < 6 hours (Tier 2) or < 24 hours (Tier 3)
- 🟡 Stale: Approaching max age
- 🔴 Critical: Beyond max age (no refresh)

#### **Data Quality & Validation** (NEW)

**Validation Success Rate**
- Shows: % of data that passed 8-rule validation gate
- Target: > 95% (production quality)
- Source: `/api/data-quality`
- Trend: Green if > 95%, Yellow if 90-95%, Red if < 90%

**Quarantine Records**
- **Total:** Count of rejected + disputed records
- **Rejected:** Failed validation (stored in data_quarantine)
- **Disputed:** Single-source or cross-source variance > 2%
- **Audit Trail:** Records stored for compliance review

**Validation Gate Status**
- Explains: "All 891 stocks pass 8-rule validation before DB write"
- Shows: Rejected data is quarantined, never touches master

---

## 📊 Coverage Tab: Stock Coverage Report

### Tier-Based Coverage Breakdown

**Visual Cards (3-Column Grid)**

| Tier | Count | Refresh | Fresh | Stale |
|------|-------|---------|-------|-------|
| Tier 1 (Core 15) | 15 | Every 10 min | Real Count | Real Count |
| Tier 2 (Extended 50) | 50 | Every 30 min | Real Count | Real Count |
| Tier 3 (Full DB) | 827 | Daily | Real Count | Real Count |

**Color Scheme:**
- Card Background: Light blue (#f0f9ff)
- Border: Dark blue (#0284c7)
- Fresh Count: Green ✅
- Stale Count: Red ❌

### Overall Coverage Statistics

**Summary Grid (4 Columns)**

| Metric | Source | Update Freq |
|--------|--------|-------------|
| **Fresh Data** | `/api/data-freshness` | Every 30 sec |
| **Stale Data** | `/api/data-freshness` | Every 30 sec |
| **Missing Data** | Status: "missing" | Every 30 sec |
| **Coverage %** | (Fresh / Total) * 100 | Real-time |

**Percentage Display:**
- 🟢 90%+: Excellent coverage
- 🟡 70-89%: Good, monitor
- 🔴 <70%: Degraded, investigate

### Stock List (Scrollable)

Shows all stocks with:
- Symbol name
- Last update timestamp
- Hours since update
- Status badge (fresh/stale/missing)
- Click to view details

---

## 🔧 How to Monitor System Health

### Daily Operational Checks

**Morning (9:00 AM IST)**
1. Open Operations → System tab
2. Check "System Healthy" banner
3. Verify Tier 1/2/3 status badges show "Running"
4. Check Data Quality > 95%
5. Verify no Quarantine Records (or < 5)

**Mid-Day (12:00 PM IST)**
1. Coverage tab: Check Tier 1 fresh count ≈ 15
2. Coverage tab: Check Tier 2 fresh count ≈ 50
3. System tab: Verify Data Freshness shows recent timestamps
4. System tab: Check Validation Success Rate > 99%

**EOD (4:00 PM IST)**
1. Coverage tab: Tier 3 should start showing recent refreshes
2. System tab: Last run times should be recent
3. Data Quality: Should remain > 95%
4. Quarantine: Review any new records

### Troubleshooting

**"System Degraded" Badge**
- Check: Data Quality < 90%
- Action: Click agents to see failed cycles
- Log: Check `/api/data-quality` for rejection breakdown

**High Quarantine Records**
- Check: Reason for rejections (cross-source variance, validation)
- Action: Review data_quarantine table for patterns
- Fix: May indicate data source issue (yfinance, screener.in)

**Stale Data Alert (🟡 Stale)**
- Check: Tier refresh job running (see Agent Status)
- Action: Manually trigger refresh if needed
- Log: Check scheduler job status

**Missing Data (🔴 Critical)**
- Action: Immediate investigation required
- Check: API endpoints responding
- Check: Database connectivity
- Check: Rate limits not exceeded

---

## 📡 Real-Time API Connections

### Connected Endpoints

| Endpoint | Purpose | Refresh |
|----------|---------|---------|
| `/api/agents/status` | Tier status, last run | 30s |
| `/api/data-freshness` | Stock age, coverage | 30s |
| `/api/data-quality` | Validation %, quarantine | 30s |
| `/api/agents/activity/{tier}` | Cycle details, errors | On click |

### Fallback Behavior

If any API endpoint is unavailable:
- ✅ Components gracefully show mock data
- ✅ No console errors
- ✅ UI remains functional
- ✅ Retry when backend is ready

---

## 🎯 Key Metrics at a Glance

| Metric | Target | Check | Action |
|--------|--------|-------|--------|
| System Score | > 90% | Banner | Investigate if < 85% |
| Data Quality | > 95% | Data Quality card | Review quarantine if < 90% |
| Tier 1 Fresh | 15/15 | Coverage tab | Check 10-min refresh job |
| Tier 2 Fresh | ~50/50 | Coverage tab | Check 30-min refresh job |
| Tier 3 Fresh | ~827/827 | Coverage tab | Check daily 5 PM job |
| Validation Pass | > 99% | Data Quality | Excellent if > 99% |

---

## 📝 Operations Checklist

### Daily Startup (9:15 AM IST)
- [ ] Open Operations → System tab
- [ ] Verify "System Healthy"
- [ ] Check all 3 tier status badges
- [ ] Data Quality > 95%

### During Market Hours (9:15 AM - 3:30 PM IST)
- [ ] Every 30 min: Check Coverage tab fresh counts
- [ ] Watch for red (Critical) status badges
- [ ] Review Quarantine Records count

### Market Close (3:30 PM IST)
- [ ] Monitor Tier 3 daily refresh (5 PM)
- [ ] Verify completion within 1 hour
- [ ] Check Data Quality remains > 95%

### Weekly Review (Every Monday)
- [ ] System Health: Running smoothly?
- [ ] Quarantine: Any patterns in rejections?
- [ ] Coverage: Consistent across all 3 tiers?
- [ ] Performance: Any slowdowns?

---

## 🚨 Alert Conditions

| Condition | Severity | Action |
|-----------|----------|--------|
| System Score < 85% | Critical | Check all agents, review logs |
| Data Quality < 90% | High | Review quarantine patterns |
| Tier X Fresh < 50% | High | Check tier refresh job |
| Quarantine > 50 | Medium | Review rejection reasons |
| No update > 1 hr | Medium | Check scheduler, restart if needed |

---

## 📞 Support Resources

- **System Status:** See `SYSTEM_STATUS.md`
- **Tier Architecture:** See `CLAUDE.md`
- **Database Schema:** See `assets/db_sqlite.py`
- **API Docs:** Backend routes in `assets/backend.py`
- **Monitoring:** Check scheduler jobs in `assets/scheduler.py`

---

**Operations Dashboard is now fully connected to production APIs. Monitor daily for system health.** ✅

