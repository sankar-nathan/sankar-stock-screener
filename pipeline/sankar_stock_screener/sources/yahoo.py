"""Yahoo Finance adapter (via yfinance): adjusted price history and company fundamentals.

Yahoo is unofficial and rate-limits, so everything here is defensive:
batched downloads, retries with back-off, throttling, and per-stock failures
never stop the run (the store keeps the last good copy).
"""
from __future__ import annotations

import logging
import math
import time
from typing import Iterable

import pandas as pd

log = logging.getLogger(__name__)

INFO_FIELDS = [
    "financialCurrency", "currency", "longName", "shortName", "sector", "industry", "marketCap", "currentPrice",
    "trailingPE", "priceToBook", "bookValue", "trailingEps", "returnOnEquity",
    "returnOnAssets", "debtToEquity", "currentRatio", "operatingMargins", "profitMargins",
    "trailingAnnualDividendYield", "dividendYield", "payoutRatio", "heldPercentInsiders",
    "heldPercentInstitutions", "sharesOutstanding", "enterpriseToEbitda", "ebitda",
    "totalDebt", "totalCash", "totalRevenue", "netIncomeToCommon", "operatingCashflow",
    "freeCashflow", "beta", "website", "longBusinessSummary",
]

INCOME_ROWS = ["Total Revenue", "Operating Revenue", "Net Income", "Net Income Common Stockholders",
               "Diluted EPS", "Basic EPS", "EBIT", "Operating Income", "Interest Expense",
               "Pretax Income", "EBITDA", "Normalized EBITDA"]
BALANCE_ROWS = ["Stockholders Equity", "Common Stock Equity", "Total Debt", "Total Assets",
                "Current Liabilities", "Current Assets", "Cash And Cash Equivalents",
                "Ordinary Shares Number", "Share Issued"]
CASHFLOW_ROWS = ["Operating Cash Flow", "Free Cash Flow", "Capital Expenditure"]


def yahoo_ticker(nse_symbol: str) -> str:
    return f"{nse_symbol}.NS"


def _clean(v):
    try:
        if v is None:
            return None
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return v if isinstance(v, str) else None


def _statement_to_dict(df: pd.DataFrame | None, rows: list[str]) -> dict:
    """{ 'YYYY-MM-DD': {row: value} } for the rows we care about."""
    out: dict[str, dict] = {}
    if df is None or getattr(df, "empty", True):
        return out
    for col in df.columns:
        key = pd.Timestamp(col).strftime("%Y-%m-%d")
        vals = {}
        for r in rows:
            if r in df.index:
                v = _clean(df.at[r, col])
                if v is not None:
                    vals[r] = v
        if vals:
            out[key] = vals
    return out


def _safe(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001 - optional extra data
        return None


def fetch_fundamentals(symbol: str, retries: int = 3) -> dict:
    """Return {'info': {...}, 'income': {...}, 'balance': {...}, 'cashflow': {...}}."""
    import yfinance as yf

    last: Exception | None = None
    for attempt in range(retries):
        try:
            t = yf.Ticker(yahoo_ticker(symbol))
            raw = t.info or {}
            info = {k: _clean(raw.get(k)) if k not in ("longName", "shortName", "sector", "industry", "website",
                                                         "longBusinessSummary", "financialCurrency", "currency")
                    else raw.get(k) for k in INFO_FIELDS}
            if not info.get("marketCap") and not info.get("currentPrice"):
                raise ValueError("empty info")
            return {
                "info": info,
                "income": _statement_to_dict(t.income_stmt, INCOME_ROWS),
                "balance": _statement_to_dict(t.balance_sheet, BALANCE_ROWS),
                # latest quarter / half-year balance sheet -> fresher book value (like Screener.in)
                "balance_q": _statement_to_dict(_safe(lambda: t.quarterly_balance_sheet), BALANCE_ROWS),
                "cashflow": _statement_to_dict(t.cashflow, CASHFLOW_ROWS),
            }
        except Exception as e:  # noqa: BLE001
            last = e
            wait = 5 * (attempt + 1) * (3 if "Too Many" in str(e) or "429" in str(e) else 1)
            log.info("fundamentals %s attempt %s failed (%s); sleeping %ss", symbol, attempt + 1, e, wait)
            time.sleep(wait)
    raise RuntimeError(f"fundamentals failed for {symbol}: {last}")


def download_prices(symbols: Iterable[str], period: str = "6y", chunk: int = 80,
                    yahoo_symbols: bool = False) -> pd.DataFrame:
    """Adjusted daily closes + volume. Returns long DataFrame[symbol, date, close, volume].

    `symbols` are NSE symbols unless yahoo_symbols=True (used for indices like ^NSEI).
    """
    import yfinance as yf

    symbols = list(symbols)
    frames = []
    for i in range(0, len(symbols), chunk):
        part = symbols[i:i + chunk]
        tickers = part if yahoo_symbols else [yahoo_ticker(s) for s in part]
        data = None
        for attempt in range(3):
            try:
                data = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                                   group_by="ticker", threads=True, progress=False)
                break
            except Exception as e:  # noqa: BLE001
                log.warning("price chunk %s attempt %s failed: %s", i, attempt + 1, e)
                time.sleep(10 * (attempt + 1))
        if data is None or data.empty:
            continue
        for sym, tk in zip(part, tickers):
            try:
                sub = data[tk] if isinstance(data.columns, pd.MultiIndex) else data
            except KeyError:
                continue
            sub = sub[["Close", "Volume"]].dropna(subset=["Close"])
            if sub.empty:
                continue
            frames.append(pd.DataFrame({
                "symbol": sym,
                "date": pd.to_datetime(sub.index).tz_localize(None).normalize(),
                "close": sub["Close"].astype(float).values,
                "volume": sub["Volume"].fillna(0).astype(float).values,
            }))
        time.sleep(1.0)
    if not frames:
        return pd.DataFrame(columns=["symbol", "date", "close", "volume"])
    return pd.concat(frames, ignore_index=True)
