"""Write the JSON files the website reads."""
from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

LIST_FIELDS = [
    "symbol", "name", "sector", "industry", "mcap_cr", "cap_size", "price", "chg_1d", "ret_1m", "ret_6m",
    "ret_1y", "pct_vs_200dma", "drawdown_52w", "avg_value_cr", "volatility", "risk",
    "pe", "pb", "div_yield", "roe", "roce", "roa", "op_margin", "sales_cagr", "eps_cagr", "bv_cagr",
    "de", "int_cover", "current_ratio", "cfo_to_pat", "net_debt_ebitda", "equity_to_assets",
    "profit_consistency", "insider_pct", "financial", "cyclical",
    "q", "g", "s", "v", "m", "score", "verdict", "passed", "total", "checks", "flags",
    "fair_value", "ratio", "mos", "zone", "fv_confidence", "buy_below", "trim_above",
    "trend_ok", "exit", "exit_reasons", "beginner_pick", "fund_age_days", "currency_converted",
]


def file_key(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "_", symbol)


def clean(v, nd=2):
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, nd)
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dict):
        return {k: clean(x, nd) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [clean(x, nd) for x in v]
    return v


def _dump(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))


def price_series(prices_sym: pd.DataFrame) -> dict:
    """Daily closes for 1 year + weekly closes for up to 6 years, with 200-day average."""
    p = prices_sym.sort_values("date").copy()
    p["dma200"] = p["close"].rolling(200, min_periods=200).mean()
    last_year = p[p["date"] >= p["date"].max() - pd.Timedelta(days=366)]
    weekly = p.set_index("date").resample("W-FRI").last().dropna(subset=["close"]).reset_index()
    fmt = lambda d: [[r.date.strftime("%Y-%m-%d"), clean(r.close), clean(r.dma200)] for r in d.itertuples()]  # noqa: E731
    return {"daily": fmt(last_year), "weekly": fmt(weekly)}


def export(out_dir: Path, df: pd.DataFrame, details: dict, prices: pd.DataFrame,
           index_prices: pd.DataFrame | None, rules: dict, meta: dict, sectors: list) -> None:
    out_dir = Path(out_dir)
    stock_dir = out_dir / "stocks"
    if stock_dir.exists():
        shutil.rmtree(stock_dir)
    stock_dir.mkdir(parents=True, exist_ok=True)

    rows = [{k: clean(r.get(k)) for k in LIST_FIELDS} for r in df.to_dict("records")]
    _dump(out_dir / "stocks.json", rows)
    _dump(out_dir / "rules.json", rules)
    _dump(out_dir / "sectors.json", clean(sectors))

    by_sym = {s: g for s, g in prices.groupby("symbol")}
    for r in df.to_dict("records"):
        sym = r["symbol"]
        d = {k: clean(r.get(k)) for k in LIST_FIELDS}
        d.update(clean({k: details[sym].get(k) for k in
                        ("annual", "pe_hist", "pb_hist", "about", "website", "profit_up_years",
                         "years_of_data", "eps_ttm", "bvps", "isin", "valuation_basis", "net_margin",
                         "ev_ebitda", "inst_pct", "high_52w", "low_52w", "dma200", "dma50",
                         "deep_value_below", "fv_methods", "zone_reason", "last_date")}, 4))
        if sym in by_sym:
            d["prices"] = price_series(by_sym[sym])
        _dump(stock_dir / f"{file_key(sym)}.json", d)

    if index_prices is not None and not index_prices.empty:
        meta["indices"] = []
        names = {"^NSEI": "Nifty 50", "^BSESN": "Sensex", "^NSEBANK": "Nifty Bank", "^INDIAVIX": "India VIX", "INR=X": "USD / INR"}
        for sym, name in names.items():
            g = index_prices[index_prices["symbol"] == sym].sort_values("date")
            if len(g) < 2:
                continue
            c = g["close"].to_numpy()
            yr = g[g["date"] >= g["date"].max() - pd.Timedelta(days=366)]
            meta["indices"].append(clean({
                "key": sym, "name": name, "value": c[-1], "chg_1d": (c[-1] / c[-2] - 1) * 100,
                "ret_1y": (c[-1] / yr["close"].iloc[0] - 1) * 100 if len(yr) else None,
                "series": [[d.strftime("%Y-%m-%d"), v] for d, v in
                           zip(yr["date"].iloc[::5], yr["close"].iloc[::5])],
            }))
    _dump(out_dir / "meta.json", clean(meta))
