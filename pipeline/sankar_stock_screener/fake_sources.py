"""Synthetic data source for tests and offline UI development ONLY.

Companies are fictional (DEMO01, DEMO02 …) and every number is random.
The website shows a 'DEMO DATA' banner whenever this source was used.
"""
from __future__ import annotations

import zlib

import numpy as np
import pandas as pd

PROFILES = [
    ("Financial Services", "Banks - Regional"), ("Financial Services", "Credit Services"),
    ("Financial Services", "Insurance - Life"), ("Financial Services", "Asset Management"),
    ("Technology", "Information Technology Services"), ("Consumer Defensive", "Packaged Foods"),
    ("Healthcare", "Drug Manufacturers - Specialty & Generic"), ("Consumer Cyclical", "Auto Parts"),
    ("Industrials", "Specialty Industrial Machinery"), ("Industrials", "Aerospace & Defense"),
    ("Basic Materials", "Steel"), ("Basic Materials", "Building Materials"),
    ("Basic Materials", "Specialty Chemicals"), ("Energy", "Oil & Gas Refining & Marketing"),
    ("Utilities", "Utilities - Regulated Electric"), ("Real Estate", "Real Estate - Development"),
    ("Communication Services", "Telecom Services"), ("Consumer Cyclical", "Specialty Retail"),
]


class FakeSources:
    def __init__(self, n: int = 120, seed: int = 7, fail_every: int = 0):
        self.n, self.rng, self.fail_every = n, np.random.default_rng(seed), fail_every
        self.symbols = [f"DEMO{i:03d}" for i in range(1, n + 1)]
        self._calls = 0

    def equity_list(self):
        return pd.DataFrame({
            "symbol": self.symbols + ["DEMOPENNY"],
            "name": [f"Demo Company {i}" for i in range(1, self.n + 1)] + ["Demo Penny"],
            "series": "EQ", "isin": [f"INE{i:09d}" for i in range(self.n + 1)],
            "listing_date": pd.Timestamp("2010-01-01"),
        })

    def prices(self, symbols, period):
        days = 21 if period == "1mo" else int(period.rstrip("y")) * 252
        end = pd.Timestamp.today().normalize()
        dates = pd.bdate_range(end=end, periods=days)
        frames = []
        for s in symbols:
            r = np.random.default_rng(zlib.crc32((s).encode()))
            start = 20 if s == "DEMOPENNY" else r.uniform(80, 4000)
            full_dates = pd.bdate_range(end=end, periods=6 * 252)
            drift = r.normal(0.0004, 0.0003)
            path = start * np.exp(np.cumsum(r.normal(drift, 0.017, len(full_dates))))
            vol = r.uniform(2e5, 4e6, len(full_dates))
            df = pd.DataFrame({"symbol": s, "date": full_dates, "close": path, "volume": vol})
            frames.append(df[df["date"].isin(dates)])
        return pd.concat(frames, ignore_index=True)

    def index_prices(self, period):
        out = []
        for sym, base in [("^NSEI", 25000), ("^BSESN", 82000), ("^NSEBANK", 56000), ("^INDIAVIX", 14)]:
            dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=500)
            r = np.random.default_rng(zlib.crc32((sym).encode()))
            out.append(pd.DataFrame({"symbol": sym, "date": dates,
                                     "close": base * np.exp(np.cumsum(r.normal(0.0003, 0.009, 500))),
                                     "volume": 0.0}))
        return pd.concat(out, ignore_index=True)

    def fundamentals(self, symbol):
        self._calls += 1
        if self.fail_every and self._calls % self.fail_every == 0:
            raise RuntimeError("simulated rate limit")
        r = np.random.default_rng(zlib.crc32((symbol + "f").encode()))
        sector, industry = PROFILES[int(symbol[-3:]) % len(PROFILES)]
        shares = r.uniform(5e7, 3e9)
        rev0 = r.uniform(5e9, 5e11)
        growth = r.normal(0.12, 0.10)
        margin = r.uniform(0.04, 0.30)
        fin = sector == "Financial Services" and "Asset" not in industry
        years = [pd.Timestamp(f"{y}-03-31") for y in range(2022, 2026)]
        inc, bal, cf = {}, {}, {}
        equity = rev0 * r.uniform(0.6, 2.0)
        for i, d in enumerate(years):
            rev = rev0 * (1 + growth) ** i * r.uniform(0.93, 1.07)
            net = rev * margin * r.uniform(0.7, 1.2) - (rev * 0.25 if r.random() < 0.05 else 0)
            ebit = net * 1.4
            debt = equity * (r.uniform(0, 1.5) if not fin else r.uniform(4, 8))
            equity *= 1 + max(net / equity, -0.2) * 0.7
            k = d.strftime("%Y-%m-%d")
            inc[k] = {"Total Revenue": rev, "Net Income Common Stockholders": net, "Diluted EPS": net / shares,
                      "EBIT": ebit, "Interest Expense": debt * 0.08, "EBITDA": ebit * 1.2}
            assets = equity + debt + rev * 0.3
            bal[k] = {"Stockholders Equity": equity, "Total Debt": debt, "Total Assets": assets,
                      "Current Liabilities": rev * 0.2, "Current Assets": rev * 0.32,
                      "Cash And Cash Equivalents": rev * 0.05, "Ordinary Shares Number": shares}
            cf[k] = {"Operating Cash Flow": net * r.uniform(0.4, 1.4), "Free Cash Flow": net * 0.6}
        last_net = inc[years[-1].strftime("%Y-%m-%d")]["Net Income Common Stockholders"]
        return {
            "info": {"longName": f"Demo Company {int(symbol[-3:])} Ltd", "sector": sector, "industry": industry,
                     "sharesOutstanding": shares, "trailingEps": last_net / shares * r.uniform(0.95, 1.1),
                     "marketCap": None, "returnOnEquity": None, "returnOnAssets": None,
                     "heldPercentInsiders": r.uniform(0.1, 0.75), "heldPercentInstitutions": r.uniform(0.05, 0.5),
                     "trailingAnnualDividendYield": r.uniform(0, 0.04),
                     "longBusinessSummary": "Fictional company generated for demo and testing purposes."},
            "income": inc, "balance": bal, "cashflow": cf,
        }
