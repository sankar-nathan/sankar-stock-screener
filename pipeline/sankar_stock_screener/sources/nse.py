"""NSE adapter: the official list of listed equities (symbol, name, ISIN, series).

NSE sometimes rejects automated requests, so we use browser-like headers,
retry, and the caller falls back to the last good copy in the store.
"""
from __future__ import annotations

import io
import logging
import time

import pandas as pd
import requests

log = logging.getLogger(__name__)

EQUITY_LIST_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/csv,application/octet-stream,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


def fetch_equity_list(retries: int = 3, timeout: int = 30) -> pd.DataFrame:
    """Return DataFrame[symbol, name, series, isin, listing_date]."""
    last_err: Exception | None = None
    for url in EQUITY_LIST_URLS:
        for attempt in range(retries):
            try:
                s = requests.Session()
                s.headers.update(HEADERS)
                # touching the home page sets cookies some NSE hosts require
                try:
                    s.get("https://www.nseindia.com/", timeout=timeout)
                except requests.RequestException:
                    pass
                r = s.get(url, timeout=timeout)
                r.raise_for_status()
                return parse_equity_list(r.text)
            except Exception as e:  # noqa: BLE001 - any failure -> retry/fallback
                last_err = e
                log.warning("NSE list attempt %s on %s failed: %s", attempt + 1, url, e)
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Could not download NSE equity list: {last_err}")


def parse_equity_list(csv_text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(csv_text))
    df.columns = [c.strip().upper() for c in df.columns]
    out = pd.DataFrame({
        "symbol": df["SYMBOL"].astype(str).str.strip(),
        "name": df["NAME OF COMPANY"].astype(str).str.strip(),
        "series": df["SERIES"].astype(str).str.strip(),
        "isin": df["ISIN NUMBER"].astype(str).str.strip(),
        "listing_date": pd.to_datetime(df["DATE OF LISTING"], format="%d-%b-%Y", errors="coerce"),
    })
    if len(out) < 500:
        raise ValueError(f"NSE list looks truncated ({len(out)} rows)")
    return out
