# S&P 500 Attribution Explorer

Interactive Streamlit app to explore S&P 500 performance over the last 20 years (or custom window), including:

- Contribution estimates from top 10 or 20 constituents.
- Share of S&P 500 total return attributed to each of those stocks.
- A "what-if" simulator to add a new ticker at a chosen index weight and see its simulated share of index performance.

## Run (uv)

```bash
uv sync
uv run streamlit run app.py
```

Then open the local URL shown by Streamlit (usually `http://localhost:8501`).

## Project Layout

- `app.py`: thin Streamlit entrypoint.
- `sp500_explorer/config.py`: constants, URLs, cache paths, TTL settings.
- `sp500_explorer/cache_store.py`: local parquet cache read/write helpers.
- `sp500_explorer/data_access.py`: API fetch logic + cache fallback behavior.
- `sp500_explorer/analytics.py`: return and attribution math.
- `sp500_explorer/ui.py`: Streamlit UI and orchestration.

## Local API Cache

- Data is cached on disk under `.cache/`.
- S&P holdings cache TTL: 12 hours.
- Price cache TTL: 6 hours.
- On app restart, cached data is reused until TTL expiry.
- Use sidebar option `Force refresh API data` to bypass cache.

## Notes on Method

- We pull current S&P 500 constituent weights and historical prices.
- For top-constituent attribution, we use a time-varying weight path:
  - back-solve daily historical weights from current weights using daily returns
  - aggregate daily contribution as `lagged_weight * daily_return`
- Share of S&P performance is:
  - `stock_contribution / S&P_total_return`
- New-stock simulation uses a daily drift model (not static one-period weighting).

This is a practical approximation, not exact historical index attribution. Exact attribution would require official daily S&P 500 membership and float-adjusted share counts for all constituents.
