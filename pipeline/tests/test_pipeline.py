"""End-to-end and unit tests. Run:  cd pipeline && python -m pytest -q"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sankar_stock_screener import analyze                     # noqa: E402
from sankar_stock_screener.fake_sources import FakeSources    # noqa: E402
from sankar_stock_screener.metrics import _cagr, price_metrics  # noqa: E402
from sankar_stock_screener.run import load_rules, run         # noqa: E402
from sankar_stock_screener.sectors import sector_group        # noqa: E402
from sankar_stock_screener.sources.nse import parse_equity_list  # noqa: E402

RULES = load_rules()


def test_sector_mapping():
    assert sector_group("Financial Services", "Banks - Regional") == "Banks"
    assert sector_group("Industrials", "Aerospace & Defense") == "Defence"
    assert sector_group("Basic Materials", "Steel") == "Metals & Mining"
    assert sector_group("Consumer Defensive", "Packaged Foods") == "FMCG"
    assert sector_group(None, None) == "Others"


def test_cagr():
    s = [(pd.Timestamp("2021-03-31"), 100.0), (pd.Timestamp("2024-03-31"), 133.1)]
    assert abs(_cagr(s) - 10.0) < 0.1
    assert _cagr([(pd.Timestamp("2021-03-31"), -5.0), (pd.Timestamp("2024-03-31"), 10.0)]) is None


def test_price_metrics_basic():
    dates = pd.bdate_range("2024-01-01", periods=300)
    df = pd.DataFrame({"symbol": "X", "date": dates, "close": range(100, 400), "volume": 1e5})
    m = price_metrics(df).iloc[0]
    assert m.price == 399 and m.dma200 > 0 and m.pct_vs_200dma > 0 and m.drawdown_52w == 0


def test_nse_parser():
    rows = "\n".join(f"SYM{i},Company {i},EQ,01-JAN-2010,1,1,INE{i:09d},1" for i in range(600))
    csv = "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n" + rows
    df = parse_equity_list(csv)
    assert len(df) == 600 and df.iloc[0].series == "EQ" and df.iloc[0].listing_date.year == 2010


def test_fair_value_and_zone():
    row = {"price": 100.0, "valuation_basis": "pe", "eps_ttm": 5.0, "bvps": 40.0, "financial": False,
           "eps_cagr": 15.0, "roe": 18.0, "pe_hist": [{"pe": 24.0 + (i % 3)} for i in range(24)]}
    fv = analyze.fair_value(row, {"pe": 22.0, "pb": 3.0}, RULES)
    assert fv["fair_value"] and fv["zone"] in {z["id"] for z in RULES["valuation"]["zones"]}
    assert set(fv["fv_methods"]) == {"own_history", "sector", "graham"}
    # weighted: own history (25x) counts double -> fair value between the methods, nearer own history
    m = fv["fv_methods"]
    assert abs(fv["fair_value"] - (2 * m["own_history"] + m["sector"] + m["graham"]) / 4) < 1e-6
    loss = analyze.fair_value({**row, "eps_ttm": -1.0}, {"pe": 22.0}, RULES)
    assert loss["zone"] == "not_valued"


def test_exit_signal():
    base = {"verdict": "strong", "ratio": 1.0, "flags": [], "price": 100, "dma200": 100}
    assert analyze.exit_signal(base, RULES)[0] == "hold"
    assert analyze.exit_signal({**base, "ratio": 1.5}, RULES)[0] == "trim"
    assert analyze.exit_signal({**base, "verdict": "avoid"}, RULES)[0] == "sell"
    assert analyze.exit_signal({**base, "price": 80}, RULES)[0] == "review"


def test_end_to_end(tmp_path):
    store, out = tmp_path / "store", tmp_path / "out"
    meta = run(str(store), str(out), sources=FakeSources(80, fail_every=17), throttle=0)
    stocks = json.loads((out / "stocks.json").read_text())
    assert meta["counts"]["analysed"] == len(stocks) > 50
    assert "DEMOPENNY" not in {s["symbol"] for s in stocks}          # penny stock filtered
    s0 = stocks[0]
    for k in ("score", "verdict", "zone", "exit", "checks", "q", "fair_value"):
        assert k in s0
    assert {s["verdict"] for s in stocks} <= {"strong", "average", "weak", "avoid", "unknown"}
    detail = json.loads((out / "stocks" / f"{s0['symbol']}.json").read_text())
    assert detail["prices"]["daily"] and detail["annual"]
    assert json.loads((out / "rules.json").read_text())["version"] == 1
    excluded = {e["symbol"]: e["reason"] for e in json.loads((out / "excluded.json").read_text())}
    assert "Penny stock" in excluded["DEMOPENNY"]
    # independent audit of every formula and rule must find zero errors
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import audit
    assert audit.main(str(out)) == 0
    # second run: incremental price update + failed fetches keep old fundamentals
    meta2 = run(str(store), str(out), sources=FakeSources(80, fail_every=3), throttle=0)
    assert meta2["counts"]["analysed"] >= meta["counts"]["analysed"] - 2


def test_bank_roe_and_latest_book_value_match_screener_method():
    """IOB FY26 numbers: ROE = profit / average equity; book value from the newest (half-year) balance sheet."""
    from sankar_stock_screener.metrics import fundamental_metrics
    cr = 1e7
    payload = {
        "info": {"sector": "Financial Services", "industry": "Banks - Regional", "sharesOutstanding": 1925.7 * cr,
                 "trailingEps": 3.43, "returnOnEquity": 0.1786},
        "income": {"2025-03-31": {"Net Income Common Stockholders": 3395.5 * cr},
                   "2026-03-31": {"Net Income Common Stockholders": 5418.47 * cr}},
        "balance": {"2025-03-31": {"Stockholders Equity": 32233.35 * cr, "Total Assets": 400000 * cr},
                    "2026-03-31": {"Stockholders Equity": 36990.67 * cr, "Total Assets": 450000 * cr}},
        "balance_q": {"2026-09-30": {"Stockholders Equity": 40440.0 * cr, "Total Assets": 470000 * cr}},
        "cashflow": {},
    }
    m = fundamental_metrics("IOB", payload, 31.18, None, RULES)
    assert abs(m["roe"] - 15.65) < 0.05          # Screener.in shows 15.6%
    assert abs(m["bvps"] - 21.0) < 0.05          # Screener.in shows ₹21.0 (Sep 2026)
    assert m["sector"] == "Banks" and m["de"] is None
