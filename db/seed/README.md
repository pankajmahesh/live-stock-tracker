# Core 15 development seed

`core15.sql` is a small PostgreSQL seed for development and low-cost deployments. It contains the Core 15 symbols configured by the dashboard that exist in the source database (14 at generation time), their referenced fundamental snapshots and quality scores, recent ratings and profiles, one year of daily prices and indicators, and seven days of price quotes.

It intentionally excludes raw ingestion payloads and the full quote history.

Restore it after the schema:

```sh
createdb portfolio_tracker
psql -d portfolio_tracker -f db/schema.sql
psql -d portfolio_tracker -f db/seed/core15.sql
psql -d portfolio_tracker -f db/seed/core15_stock_final.sql
```

The configured `TATAMOTORS` symbol was not present in the source `securities` table when this seed was generated.
