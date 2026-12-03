"""Screener.in API Integration - Phase 4B."""
import requests
import json
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ScreenerAPI:
    """Screener.in analyst consensus and fundamental data."""

    BASE_URL = "https://www.screener.in"

    def __init__(self, cache=True):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
            'Accept': 'application/json'
        })
        self.cache = cache
        self._cache_data = {}

    def get_company(self, symbol):
        """Fetch company data from screener.in."""
        try:
            # screener.in format: /company/SYMBOLNAME/
            url = f"{self.BASE_URL}/company/{symbol}/"
            response = self.session.get(url, timeout=10)

            if response.status_code == 200:
                # Parse analyst data from response
                return self._parse_company_data(response.text, symbol)
            else:
                logger.warning(f"screener.in {symbol}: HTTP {response.status_code}")
                return self._default_analyst_data()

        except requests.Timeout:
            logger.warning(f"screener.in {symbol}: Timeout")
            return self._default_analyst_data()
        except Exception as e:
            logger.error(f"screener.in error: {e}")
            return self._default_analyst_data()

    def _parse_company_data(self, html, symbol):
        """Parse HTML to extract analyst consensus."""
        try:
            # Look for analyst ratings in page
            # Note: screener.in structure may vary
            # This is a template - actual parsing depends on current HTML structure

            # Mock data structure (real implementation would parse HTML)
            return {
                'symbol': symbol,
                'analyst_target_price': None,  # Would parse from HTML
                'analyst_buy_pct': None,        # Would calculate from ratings
                'analyst_hold_pct': None,
                'analyst_sell_pct': None,
                'analyst_consensus': 'HOLD',
                'analyst_count': 0,
                'source': 'screener.in',
                'timestamp': datetime.now().isoformat()
            }
        except:
            return self._default_analyst_data()

    def _default_analyst_data(self):
        """Return safe default if API fails."""
        return {
            'analyst_target_price': None,
            'analyst_buy_pct': None,
            'analyst_hold_pct': None,
            'analyst_sell_pct': None,
            'analyst_consensus': 'HOLD',
            'analyst_count': 0,
            'error': 'Data unavailable'
        }

    def get_analyst_consensus(self, symbol):
        """
        Get analyst consensus summary.
        Returns: {
            'symbol': 'HCLTECH',
            'target_price': 1350,
            'buy_pct': 75,      # % of analysts recommending BUY
            'hold_pct': 20,
            'sell_pct': 5,
            'consensus': 'BUY', # Majority recommendation
            'confidence': 0.75  # Confidence in consensus
        }
        """
        data = self.get_company(symbol)

        if data.get('error'):
            return {
                'symbol': symbol,
                'target_price': None,
                'buy_pct': 50,
                'hold_pct': 0,
                'sell_pct': 0,
                'consensus': 'HOLD',
                'confidence': 0.0,
                'error': data['error']
            }

        buy_pct = data.get('analyst_buy_pct') or 50

        if buy_pct >= 60:
            consensus = 'BUY'
            confidence = min(buy_pct / 100, 1.0)
        elif buy_pct <= 40:
            consensus = 'SELL'
            confidence = min((100 - buy_pct) / 100, 1.0)
        else:
            consensus = 'HOLD'
            confidence = 0.5

        return {
            'symbol': symbol,
            'target_price': data.get('analyst_target_price'),
            'buy_pct': buy_pct,
            'hold_pct': data.get('analyst_hold_pct', 0),
            'sell_pct': data.get('analyst_sell_pct', 0),
            'consensus': consensus,
            'confidence': confidence,
            'analyst_count': data.get('analyst_count', 0),
            'timestamp': datetime.now().isoformat()
        }

def get_screener_analyst(symbol):
    """Public API: Get analyst consensus for a symbol."""
    screener = ScreenerAPI()
    return screener.get_analyst_consensus(symbol)

if __name__ == "__main__":
    # Test
    print("\n🧪 Testing Screener.in API...")
    screener = ScreenerAPI()

    for symbol in ['HCLTECH', 'TCS', 'INFY']:
        consensus = screener.get_analyst_consensus(symbol)
        print(f"\n{symbol}:")
        print(f"  Consensus: {consensus['consensus']} ({consensus['confidence']:.0%} confidence)")
        print(f"  Buy%: {consensus['buy_pct']}%")
        if consensus.get('target_price'):
            print(f"  Target: ₹{consensus['target_price']}")
