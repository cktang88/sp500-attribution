from __future__ import annotations

from datetime import date, timedelta
from io import StringIO

import pandas as pd
import requests
import yfinance as yf

from sp500_explorer.cache_store import (
    is_cache_fresh,
    prices_cache_path,
    read_cached_frame,
    write_cached_frame,
)
from sp500_explorer.config import (
    HTTP_HEADERS,
    PRICES_TTL_SECONDS,
    S_AND_P_WEIGHTS_URL,
    WEIGHTS_CACHE_FILE,
    WEIGHTS_TTL_SECONDS,
)


def normalize_yahoo_symbol(symbol: str) -> str:
    return symbol.strip().upper().replace(".", "-")


def _fetch_sp500_weights_from_api() -> pd.DataFrame:
    response = requests.get(S_AND_P_WEIGHTS_URL, headers=HTTP_HEADERS, timeout=20)
    response.raise_for_status()
    tables = pd.read_html(StringIO(response.text))
    if not tables:
        raise RuntimeError("Could not load S&P 500 holdings table.")

    df = tables[0].copy()
    expected = {"Symbol", "Company", "Weight"}
    missing = expected - set(df.columns)
    if missing:
        raise RuntimeError(f"Missing expected columns in holdings table: {sorted(missing)}")

    out = df[["Symbol", "Company", "Weight"]].rename(
        columns={"Symbol": "symbol", "Company": "company", "Weight": "weight_pct"}
    )
    out["symbol"] = out["symbol"].astype(str).str.strip()
    out["yf_symbol"] = out["symbol"].apply(normalize_yahoo_symbol)
    # Slickcharts often returns strings like "7.18%"; normalize before parsing.
    weight_clean = (
        out["weight_pct"]
        .astype(str)
        .str.replace("%", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.strip()
    )
    out["weight"] = pd.to_numeric(weight_clean, errors="coerce") / 100.0
    return out.dropna(subset=["weight"]).reset_index(drop=True)


def load_sp500_weights(force_refresh: bool = False) -> tuple[pd.DataFrame, str]:
    if not force_refresh and is_cache_fresh(WEIGHTS_CACHE_FILE, WEIGHTS_TTL_SECONDS):
        cached = read_cached_frame(WEIGHTS_CACHE_FILE)
        if not cached.empty:
            return cached, "cache"

    try:
        live_data = _fetch_sp500_weights_from_api()
        write_cached_frame(WEIGHTS_CACHE_FILE, live_data)
        return live_data, "live"
    except Exception:
        cached = read_cached_frame(WEIGHTS_CACHE_FILE)
        if cached.empty:
            raise
        return cached, "stale_cache"


def _fetch_prices_from_api(
    tickers: tuple[str, ...],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    data = yf.download(
        list(tickers),
        start=start_date,
        end=end_date + timedelta(days=1),
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if data.empty:
        return pd.DataFrame()

    if isinstance(data.columns, pd.MultiIndex):
        if "Close" not in data.columns.get_level_values(0):
            return pd.DataFrame()
        close = data["Close"].copy()
    else:
        if "Close" not in data.columns:
            return pd.DataFrame()
        close = data[["Close"]].copy()
        close.columns = [tickers[0]]

    return close.ffill().dropna(how="all")


def load_prices(
    tickers: tuple[str, ...],
    start_date: date,
    end_date: date,
    force_refresh: bool = False,
) -> tuple[pd.DataFrame, str]:
    unique_tickers = tuple(dict.fromkeys(tickers))
    cache_file = prices_cache_path(unique_tickers, start_date, end_date)

    if not force_refresh and is_cache_fresh(cache_file, PRICES_TTL_SECONDS):
        cached = read_cached_frame(cache_file)
        if not cached.empty:
            return cached, "cache"

    try:
        live_data = _fetch_prices_from_api(unique_tickers, start_date, end_date)
        if not live_data.empty:
            write_cached_frame(cache_file, live_data)
        return live_data, "live"
    except Exception:
        cached = read_cached_frame(cache_file)
        if cached.empty:
            raise
        return cached, "stale_cache"
