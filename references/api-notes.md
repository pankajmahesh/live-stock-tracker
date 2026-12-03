# API Notes — What Each Source Actually Does and Doesn't

## yfinance (Python library, wraps Yahoo Finance's unofficial endpoints)

```python
import yfinance as yf
t = yf.Ticker("RELIANCE.NS")
t.info                 # dict: currentPrice, fiftyTwoWeekHigh, fiftyTwoWeekLow, trailingPE, etc.
t.history(period="1y") # DataFrame: OHLCV daily bars
t.news                 # list of dicts: title, link, publisher, providerPublishTime
```

- Ticker suffix: `.NS` for NSE, `.BO` for BSE-only listings. Most large-caps are on NSE.
- No API key, no rate-limit documentation from Yahoo — in practice, keep polling
  interval to minutes not seconds, and always wrap calls in try/except since Yahoo
  occasionally returns empty data for a ticker with no warning.
- `t.news` return shape has changed across yfinance versions before — check
  `pip show yfinance` version and test the actual keys returned (`title` vs
  `content.title` in newer versions) before assuming a fixed schema.
- Why this can't run from a browser artifact: `yfinance` is a Python library, not a
  REST endpoint with CORS headers — there is nothing for a browser to call directly.

## indianapi.in / stock.indianapi.in

Real endpoints from the user's own OpenAPI spec (`api-1.json`):

| Endpoint | Params | Use |
|---|---|---|
| `/stock` | `name` (e.g. "Tata Steel") | Company fundamentals, current price, key ratios |
| `/historical_data` | `stock_name`, `period`, `filter` | OHLC history |
| `/historical_stats` | `stock_name`, `stats` | Historical financial statistics |
| `/statement` | `stock_name`, `stats` | Financial statements |
| `/corporate_actions` | `stock_name` | Dividends, splits, bonus issues |
| `/recent_announcements` | `stock_name` | Exchange filings |
| `/stock_target_price` | `stock_id` | Analyst targets |
| `/fetch_52_week_high_low_data` | none | 52-week range, likely for a batch/watchlist |
| `/news` | none (no query params in the spec) | General market news — filter client-side by company name in the response, since the endpoint itself doesn't take a stock filter |
| `/trending`, `/price_shockers`, `/BSE_most_active`, `/NSE_most_active` | none | Market-wide movers, useful for a "what's moving today" section |
| `/mutual_funds`, `/mutual_fund_search`, `/mutual_funds_details` | varies | If the project later covers MF holdings too |

- Auth: an API key, sent as a header (check the exact header name — commonly
  `X-Api-Key` for this class of API — confirm on the indianapi.in dashboard when
  signing up, since the OpenAPI spec provided doesn't itself document the auth scheme).
- Free tier is rate-limited. Check current limits on their pricing page before setting
  a polling interval — do not assume a fixed number without checking, since these
  change.
- Why this can't run from a browser artifact: even if CORS were open, the API key
  would be visible in the browser's network tab to anyone who opens dev tools — keys
  belong on a server, never in client-side code, regardless of CORS.

## NewsAPI.org

```
GET https://newsapi.org/v2/everything?q="Reliance Industries"&language=en&sortBy=publishedAt&apiKey=KEY
GET https://newsapi.org/v2/top-headlines?country=in&category=business&apiKey=KEY
```

- Free "Developer" plan: **explicitly documented by NewsAPI as blocking requests whose
  Origin header indicates a browser** — this is a deliberate policy, not a bug or a
  CORS misconfiguration to work around. It must be called server-side. This project's
  backend already does this correctly.
- Query by exact company name in quotes for precision (`"Reliance Industries"` not
  `Reliance`) — the unquoted form returns a lot of noise from unrelated articles that
  happen to mention the word.
- Free tier has a daily request cap — check current numbers on their site; cache
  results for at least 15-30 minutes per stock rather than re-fetching on every
  dashboard refresh.

## Why moneycontrol was dropped as a source

Moneycontrol has no public, documented API. Any integration would mean scraping HTML,
which breaks silently whenever they change page structure and sits in a legal grey area
against most sites' terms of use. `yfinance`'s built-in `.news` property gives
equivalent Yahoo Finance-sourced news through a maintained library instead — same kind
of content, without the scraping fragility.

## Merging and de-duplicating news across sources

A simple, effective de-dupe: lowercase each headline, strip punctuation, and treat two
articles as duplicates if their headlines share more than ~70% of words in common
(a basic Jaccard similarity on the word-sets is enough — no need for embeddings or an
LLM call for this). Tag every article with its source (`yfinance` / `indianapi` /
`newsapi`) in the response so the dashboard can show provenance rather than presenting
merged news as if from one anonymous source.

## Scheduling pattern (optional, for always-on refresh)

```python
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime

def is_market_hours():
    now = datetime.now()  # server should run in IST, or convert explicitly
    if now.weekday() >= 5:
        return False
    return (9, 15) <= (now.hour, now.minute) <= (15, 30)

scheduler = BackgroundScheduler()
scheduler.add_job(refresh_all_prices, "interval", minutes=10)
scheduler.start()
# refresh_all_prices() should itself check is_market_hours() and skip if closed
```
