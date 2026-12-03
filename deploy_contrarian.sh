#!/bin/bash

###############################################################################
# Contrarian Philosophy - Automated Local Deployment
#
# Deploys Steps 1-3 of contrarian philosophy to local environment
# Handles: Database migration, API setup, test data insertion
#
# Usage:
#   bash deploy_contrarian.sh
#
# Prerequisites:
#   - PostgreSQL running on localhost:5432
#   - Python 3.8+ with psycopg2 installed
###############################################################################

set -e  # Exit on error

echo "════════════════════════════════════════════════════════════════"
echo "🚀 CONTRARIAN PHILOSOPHY - LOCAL DEPLOYMENT"
echo "════════════════════════════════════════════════════════════════"
echo ""

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check prerequisites
echo -e "${BLUE}[1/6]${NC} Checking prerequisites..."

# Check PostgreSQL
if ! psql -U postgres -d live_portfolio -c "SELECT 1" >/dev/null 2>&1; then
    echo -e "${RED}❌ PostgreSQL not running or not accessible${NC}"
    echo "   Start PostgreSQL: brew services start postgresql"
    exit 1
fi
echo -e "${GREEN}✅ PostgreSQL OK${NC}"

# Check Python
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}❌ Python 3 not found${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Python 3 OK${NC}"

# Check psycopg2
if ! python3 -c "import psycopg2" 2>/dev/null; then
    echo -e "${RED}⚠️  psycopg2 not installed${NC}"
    echo "   Install: pip install psycopg2-binary"
    exit 1
fi
echo -e "${GREEN}✅ psycopg2 OK${NC}"

echo ""

# Step 1: Backup
echo -e "${BLUE}[2/6]${NC} Backing up conviction_history table..."

BACKUP_FILE="conviction_history_backup_$(date +%Y%m%d_%H%M%S).sql"
if ! pg_dump -h localhost -U postgres -d live_portfolio -t conviction_history > "$BACKUP_FILE" 2>/dev/null; then
    echo -e "${RED}❌ Backup failed${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Backup created: $BACKUP_FILE${NC}"

echo ""

# Step 2: Database Migration
echo -e "${BLUE}[3/6]${NC} Migrating database schema..."

python3 << 'PYTHON_EOF'
import psycopg2
import sys

try:
    conn = psycopg2.connect(
        host='localhost',
        port=5432,
        database='live_portfolio',
        user='postgres',
        password='postgres'
    )
    cursor = conn.cursor()

    # Add contrarian_entry column
    cursor.execute("""
    ALTER TABLE conviction_history
    ADD COLUMN IF NOT EXISTS contrarian_entry BOOLEAN DEFAULT FALSE;
    """)

    conn.commit()
    cursor.close()
    conn.close()
    print("✅ Database migrated successfully")
except Exception as e:
    print(f"❌ Migration failed: {e}")
    sys.exit(1)
PYTHON_EOF

if [ $? -ne 0 ]; then
    exit 1
fi

echo ""

# Step 3: Verify Schema
echo -e "${BLUE}[4/6]${NC} Verifying schema changes..."

COLUMN_EXISTS=$(psql -h localhost -U postgres -d live_portfolio -t -c \
    "SELECT COUNT(*) FROM information_schema.columns WHERE table_name='conviction_history' AND column_name='contrarian_entry';")

if [ "$COLUMN_EXISTS" -eq 1 ]; then
    echo -e "${GREEN}✅ contrarian_entry column verified${NC}"
else
    echo -e "${RED}❌ contrarian_entry column not found${NC}"
    exit 1
fi

echo ""

# Step 4: Insert Test Data
echo -e "${BLUE}[5/6]${NC} Inserting test contrarian opportunities..."

python3 << 'PYTHON_EOF'
import psycopg2
from datetime import datetime
import sys

try:
    conn = psycopg2.connect(
        host='localhost',
        port=5432,
        database='live_portfolio',
        user='postgres',
        password='postgres'
    )
    cursor = conn.cursor()

    # Test contrarian signals
    test_stocks = [
        ('BAJFINANCE', 100.0, 45.0, 85.0, 90.0, 88.0, 'downtrend'),
        ('APOLLOHOSP', 95.0, 40.0, 80.0, 85.0, 82.0, 'downtrend'),
        ('BRITANNIA', 88.0, 35.0, 75.0, 80.0, 78.0, 'downtrend'),
        ('CDSL', 92.0, 42.0, 82.0, 88.0, 85.0, 'downtrend'),
        ('CUMMINSIND', 85.0, 38.0, 78.0, 82.0, 80.0, 'downtrend'),
    ]

    inserted = 0
    for symbol, conviction, tech, screening, dcf, quality, trend in test_stocks:
        try:
            contrarian = conviction >= 70.0 and trend == 'downtrend'
            cursor.execute("""
            INSERT INTO conviction_history
            (symbol, conviction_score, technical_score, screening_score,
             dcf_score, quality_score, trend, contrarian_entry, timestamp)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (symbol, timestamp) DO UPDATE SET
                conviction_score = EXCLUDED.conviction_score,
                contrarian_entry = EXCLUDED.contrarian_entry;
            """, (symbol, conviction, tech, screening, dcf, quality, trend, contrarian))
            inserted += 1
        except Exception as e:
            print(f"Warning: Could not insert {symbol}: {e}")

    conn.commit()
    cursor.close()
    conn.close()

    print(f"✅ {inserted} test contrarian opportunities inserted")
except Exception as e:
    print(f"❌ Test data insertion failed: {e}")
    sys.exit(1)
PYTHON_EOF

if [ $? -ne 0 ]; then
    exit 1
fi

echo ""

# Step 5: Verify Test Data
echo -e "${BLUE}[6/6]${NC} Verifying test data..."

CONTRARIAN_COUNT=$(psql -h localhost -U postgres -d live_portfolio -t -c \
    "SELECT COUNT(*) FROM conviction_history WHERE conviction_score >= 70 AND trend = 'downtrend';")

echo -e "${GREEN}✅ Found $CONTRARIAN_COUNT contrarian opportunities${NC}"

echo ""
echo "════════════════════════════════════════════════════════════════"
echo -e "${GREEN}✅ DEPLOYMENT COMPLETE${NC}"
echo "════════════════════════════════════════════════════════════════"
echo ""
echo "Next steps:"
echo "  1. Start backend: cd assets && uvicorn backend:app --reload"
echo "  2. Test API: curl http://127.0.0.1:8000/api/contrarian/opportunities"
echo "  3. View logs for any errors"
echo ""
echo "Dashboard component location:"
echo "  assets/contrarian_dashboard_component.jsx"
echo ""
echo "Backtest results:"
echo "  python3 assets/contrarian_backtest.py"
echo ""

exit 0
