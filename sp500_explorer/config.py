from __future__ import annotations

from pathlib import Path

S_AND_P_INDEX = "^GSPC"
S_AND_P_WEIGHTS_URL = "https://www.slickcharts.com/sp500"

WEIGHTS_TTL_SECONDS = 60 * 60 * 12
PRICES_TTL_SECONDS = 60 * 60 * 6

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = PROJECT_ROOT / ".cache"
WEIGHTS_CACHE_FILE = CACHE_DIR / "sp500_weights.parquet"
PRICES_CACHE_DIR = CACHE_DIR / "prices"

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

