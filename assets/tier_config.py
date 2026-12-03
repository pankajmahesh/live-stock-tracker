"""Tiered stock refresh configuration. Single source of truth for tier membership."""
from typing import List, Dict, Set
from enum import Enum

class Tier(Enum):
    """Data refresh tier levels."""
    TIER_1 = "tier_1"  # Core 15, every 10 minutes
    TIER_2 = "tier_2"  # Extended 50, every 30 minutes
    TIER_3 = "tier_3"  # Full DB (~826), daily


# Core 15 stocks - single source of truth (from self_healing_system.py)
CORE_15 = [
    "TATAMOTORS", "MARUTI", "RELIANCE", "WIPRO", "HCLTECH",
    "HEROMOTOCO", "AXISBANK", "NESTLEIND", "ICICIBANK", "ASIANPAINT",
    "BAJFINANCE", "BHARTIARTL", "TCS", "SBIN", "INFY"
]

# Tier 2: Extended 50 stocks (top performers excluding Core 15)
TIER_2_STOCKS = [
    "CHOLAFIN", "HAL", "BAJAJ-AUTO", "PERSISTENT", "EICHERMOT", "MAZDOCK", "WAAREEENER", "M&M",
    "HDFCAMC", "ZYDUSWELL", "ZYDUSLIFE", "ZIMLAB", "ZFCVINDIA", "ZENTEC", "ZENSARTECH", "ZEEL",
    "ZAGGLE", "YATHARTH", "WSTCSTPAPR", "WINDMACHIN", "WINDLAS", "WHIRLPOOL", "WHEELS", "WEWORK",
    "WESTLIFE", "WELENT", "WELCORP", "WEL", "WEBELSOLAR", "WABAG", "WAAREERTL", "VTL",
    "VSTIND", "VSSL", "VRLLOG", "VMSTMT", "VMM", "VMART", "VISAKAIND", "VINEETLAB",
    "VINCOFE", "VIMTALABS", "VIKRAN", "VIKRAMSOLR", "VIJAYA", "VIDYAWIRES", "VGUARD", "VETO",
    "VESUVIUS", "VERANDA"
]

# Tier configuration: refresh frequency (minutes), max data age (hours), target success rate
TIER_CONFIG: Dict[Tier, Dict] = {
    Tier.TIER_1: {
        "name": "Core 15",
        "refresh_interval_minutes": 10,
        "max_data_age_hours": 2,
        "success_rate_target": 0.995,
        "batch_size": 5,
    },
    Tier.TIER_2: {
        "name": "Extended 50",
        "refresh_interval_minutes": 30,
        "max_data_age_hours": 6,
        "success_rate_target": 0.95,
        "batch_size": 10,
    },
    Tier.TIER_3: {
        "name": "Full Database",
        "refresh_interval_minutes": 1440,  # Daily
        "max_data_age_hours": 24,
        "success_rate_target": 0.90,
        "batch_size": 50,
    },
}

# Data source priority chain for Tier 1
TIER_1_DATA_SOURCES = [
    "google_finance",  # Primary: Google Finance scraper
    "yfinance",        # Secondary: yfinance batch
    "google_sheets",   # Cross-check: Google Sheets NSE
]

# Data source priority chain for Tier 2
TIER_2_DATA_SOURCES = [
    "yfinance",        # Primary: batch fetch 5 stocks/request
    "screener_in",     # Secondary: batch fundamentals
]

# Data source priority chain for Tier 3
TIER_3_DATA_SOURCES = [
    "yfinance",        # Primary: batch fetch
    "screener_in",     # Secondary: fundamentals
]

# Rate limit config per source (requests per minute)
RATE_LIMITS = {
    "google_finance": 60,  # Conservative for web scraping
    "yfinance": 5,         # Free tier limit
    "screener_in": 50,     # Authenticated
    "google_sheets": 100,  # Batch cached
}


def get_tier_for_symbol(symbol: str) -> Tier:
    """Return the tier membership for a stock symbol."""
    if symbol in CORE_15:
        return Tier.TIER_1
    if symbol in TIER_2_STOCKS:
        return Tier.TIER_2
    return Tier.TIER_3


def get_symbols_for_tier(tier: Tier) -> List[str]:
    """Return all symbols for a given tier."""
    if tier == Tier.TIER_1:
        return CORE_15
    if tier == Tier.TIER_2:
        return TIER_2_STOCKS
    if tier == Tier.TIER_3:
        # Dynamically derive Tier 3: all stocks not in Tier 1 or 2
        from pg import connect
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT symbol FROM securities")
            all_symbols = set(r[0] for r in cur.fetchall())
        tier1_set = set(CORE_15)
        tier2_set = set(TIER_2_STOCKS)
        tier3_symbols = sorted(list(all_symbols - tier1_set - tier2_set))
        return tier3_symbols
    return []
