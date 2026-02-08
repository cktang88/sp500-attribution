from __future__ import annotations

import hashlib
import json
import time
from datetime import date
from pathlib import Path

import pandas as pd

from sp500_explorer.config import PRICES_CACHE_DIR


def is_cache_fresh(cache_file: Path, ttl_seconds: int) -> bool:
    if not cache_file.exists():
        return False
    age_seconds = time.time() - cache_file.stat().st_mtime
    return age_seconds <= ttl_seconds


def read_cached_frame(cache_file: Path) -> pd.DataFrame:
    if not cache_file.exists():
        return pd.DataFrame()
    try:
        return pd.read_parquet(cache_file)
    except Exception:
        return pd.DataFrame()


def write_cached_frame(cache_file: Path, frame: pd.DataFrame) -> None:
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(cache_file)


def prices_cache_path(tickers: tuple[str, ...], start_date: date, end_date: date) -> Path:
    payload = {
        "tickers": list(tickers),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return PRICES_CACHE_DIR / f"{digest}.parquet"

