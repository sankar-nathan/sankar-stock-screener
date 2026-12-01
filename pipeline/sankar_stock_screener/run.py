"""Daily pipeline: python -m sankar_stock_screener.run --store ../store --out ../web/public/data

Steps: universe -> prices -> liquidity filter -> fundamentals (rolling refresh)
       -> metrics (pandas) -> scores & medians (DuckDB) -> fair value, verdicts,
       sell signals -> validation -> JSON export.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import analyze
from .export import export
from .metrics import fundamental_metrics, price_metrics
from .store import Store

log = logging.getLogger("sankar_stock_screener")
INDICES = ["^NSEI", "^BSESN", "^NSEBANK", "^INDIAVIX", "INR=X"]   # INR=X: USD/INR rate
CONFIG = Path(__file__).resolve().parent.parent / "config" / "rules.yaml"


class LiveSources:
    """Real data sources. Tests swap this for a fake with the same methods."""

    def equity_list(self):
        from .sources import nse
        return nse.fetch_equity_list()

    def prices(self, symbols, period):
        from .sources import yahoo
        return yahoo.download_prices(symbols, period)

    def index_prices(self, period):
        from .sources import yahoo
        return yahoo.download_prices(INDICES, period, yahoo_symbols=True)

    def fundamentals(self, symbol):
        from .sources import yahoo
        return yahoo.fetch_fundamentals(symbol)


def load_rules(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


# --------------------------------------------------------------------------- step 1: universe
def step_universe(src, store: Store, rules: dict) -> pd.DataFrame:
    try:
        uni = src.equity_list()
        uni = uni[uni["series"].isin(rules["universe"]["series"])].reset_index(drop=True)
        store.write_parquet("universe.parquet", uni)
        log.info("universe: %d symbols from NSE", len(uni))
    except Exception as e:  # noqa: BLE001
        uni = store.read_parquet("universe.parquet")
        if uni is None:
            raise RuntimeError("No equity list available (source failed and no stored copy)") from e
        log.warning("NSE list failed (%s); using stored copy of %d symbols", e, len(uni))
    return uni


# --------------------------------------------------------------------------- step 2: prices
def step_prices(src, store: Store, symbols: list[str], years: int, full: bool) -> pd.DataFrame:
    stored = store.read_parquet("prices.parquet")
    period = f"{years}y"
    if stored is None or full:
        prices = src.prices(symbols, period)
        if stored is not None and prices["symbol"].nunique() < 0.5 * stored["symbol"].nunique():
            log.warning("full price download incomplete; keeping stored prices")
            prices = stored
    else:
        have = stored.groupby("symbol").size()
        known = [s for s in symbols if have.get(s, 0) >= 200]
        missing = [s for s in symbols if s not in set(known)]
        recent = src.prices(known, "1mo") if known else stored.iloc[0:0]
        # detect split/bonus/dividend re-adjustments: stored closes no longer match
        merged = recent.merge(stored, on=["symbol", "date"], suffixes=("", "_old"))
        merged["diff"] = (merged["close"] / merged["close_old"] - 1).abs()
        readjusted = merged.groupby("symbol")["diff"].median()
        readjusted = list(readjusted[readjusted > 0.01].index)
        refetch = missing + readjusted
        log.info("prices: %d updated, %d new/readjusted symbols need full history", len(known), len(refetch))
        full_hist = src.prices(refetch, period) if refetch else stored.iloc[0:0]
        keep = stored[~stored["symbol"].isin(full_hist["symbol"].unique())]
        prices = pd.concat([keep, recent, full_hist], ignore_index=True)
        if recent["symbol"].nunique() < 0.3 * max(len(known), 1):
            log.warning("only %d/%d symbols refreshed today — data source problem?",
                        recent["symbol"].nunique(), len(known))
    prices["date"] = pd.to_datetime(prices["date"])
    prices = (prices.drop_duplicates(["symbol", "date"], keep="last")
                    .sort_values(["symbol", "date"]))
    cutoff = prices["date"].max() - pd.Timedelta(days=365 * years + 10)
    prices = prices[prices["date"] >= cutoff].reset_index(drop=True)
    store.write_parquet("prices.parquet", prices)
    return prices


def step_indices(src, store: Store) -> pd.DataFrame | None:
    try:
        idx = src.index_prices("2y")
        if idx is not None and not idx.empty:
            store.write_parquet("index_prices.parquet", idx)
            return idx
    except Exception as e:  # noqa: BLE001
        log.warning("index download failed: %s", e)
    return store.read_parquet("index_prices.parquet")


# --------------------------------------------------------------------------- step 4: fundamentals
def step_fundamentals(src, store: Store, eligible: list[str], per_run: int, max_minutes: float,
                      throttle: float) -> dict:
    fund = store.fundamentals()
    order = sorted(eligible, key=lambda s: fund.get(s, {}).get("fetched_at") or "")
    missing = sum(1 for s in eligible if s not in fund)
    # first run (or many new listings): fetch everything missing, within the time budget
    todo = order[:max(per_run, missing)]
    start, ok, fail = time.time(), 0, 0
    for i, sym in enumerate(todo):
        if (time.time() - start) / 60 > max_minutes:
            log.warning("fundamentals: time budget reached after %d stocks", i)
            break
        try:
            payload = src.fundamentals(sym)
            fund[sym] = {"fetched_at": datetime.now(timezone.utc).isoformat(), **payload}
            ok += 1
        except Exception as e:  # noqa: BLE001
            fail += 1
            log.info("fundamentals %s failed: %s", sym, e)
        if (i + 1) % 50 == 0:
            store.save_fundamentals(fund)  # checkpoint
            log.info("fundamentals progress %d/%d (ok %d, failed %d)", i + 1, len(todo), ok, fail)
        time.sleep(throttle)
    store.save_fundamentals(fund)
    log.info("fundamentals refreshed: %d ok, %d failed, %d stored total", ok, fail, len(fund))
    return fund


# --------------------------------------------------------------------------- step 5+: analysis
def make_fx(idx: pd.DataFrame | None, fallback: float):
    """USD/INR rate on (or before) a date; latest rate when date is None."""
    if idx is None or idx.empty or "INR=X" not in set(idx["symbol"]):
        return lambda d: fallback
    s = idx[idx["symbol"] == "INR=X"].set_index("date")["close"].sort_index()

    def fx(d):
        if d is None:
            return float(s.iloc[-1])
        sub = s[s.index <= d]
        return float(sub.iloc[-1]) if len(sub) else fallback
    return fx


def analyse(uni: pd.DataFrame, prices: pd.DataFrame, pm: pd.DataFrame, fund: dict,
            eligible: list[str], rules: dict, idx: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    fx = make_fx(idx, rules["market"].get("usd_inr_fallback", 88.0))
    by_sym = {s: g.sort_values("date") for s, g in prices[prices["symbol"].isin(eligible)].groupby("symbol")}
    pm_idx = pm.set_index("symbol")
    names = uni.set_index("symbol")["name"].to_dict()
    isins = uni.set_index("symbol")["isin"].to_dict()
    rows, details = [], {}
    now = pd.Timestamp.now(tz="UTC")
    for sym in eligible:
        if sym not in fund or sym not in pm_idx.index:
            continue
        p = pm_idx.loc[sym].to_dict()
        m = fundamental_metrics(sym, fund[sym], p["price"], by_sym.get(sym), rules, fx)
        m.update(p)
        m["symbol"] = sym
        m["name"] = m.get("name") or names.get(sym, sym)
        m["isin"] = isins.get(sym)
        fetched = fund[sym].get("fetched_at")
        m["fund_age_days"] = (now - pd.Timestamp(fetched)).days if fetched else None
        if m.get("drawdown_52w") is not None and m["drawdown_52w"] < -50:
            m["flags"].append("big_fall")
        if m.get("bv_mismatch"):
            m["flags"].append("data_mismatch")
        rows.append(m)
        details[sym] = m
    df = pd.DataFrame(rows)
    if df.empty:
        raise RuntimeError("No stocks could be analysed")

    # size buckets as SEBI defines them: top 100 large, next 150 mid, rest small
    df = df.sort_values("mcap_cr", ascending=False, na_position="last").reset_index(drop=True)
    df["cap_size"] = np.where(df.index < 100, "Large", np.where(df.index < 250, "Mid", "Small"))
    df["risk"] = pd.cut(df["volatility"], [-1, 25, 40, 1e9], labels=["Low", "Medium", "High"]).astype(str)
    df.loc[df["volatility"].isna(), "risk"] = None

    # valuation
    val = rules["valuation"]
    meds = analyze.sector_medians(df, val["pe_cap"], rules["scoring"]["min_sector_size"])
    fv_rows = [analyze.fair_value(r, meds.get(r["sector"], meds["__market__"]), rules) for r in df.to_dict("records")]
    fv = pd.DataFrame(fv_rows)
    for c in fv.columns:
        df[c] = fv[c]
        for sym, v in zip(df["symbol"], fv[c]):
            details[sym][c] = v
    df["trend_ok"] = [None if pd.isna(d) else bool(p >= val["trend_ok_vs_200dma"] * d)
                      for p, d in zip(df["price"], df["dma200"])]

    # scores
    ranks = analyze.percentile_ranks(df, rules["scoring"]["min_sector_size"]).set_index("symbol")
    w = rules["scoring"]["weights"]
    out = []
    for r in df.to_dict("records"):
        rk = ranks.loc[r["symbol"]].to_dict()
        p = analyze.pillar_scores(rk, r["financial"])
        r.update(p)
        r["score"] = analyze.total_score(p, w)
        r["checks"] = analyze.evaluate_checks(r, rules)
        r["verdict"], r["passed"], r["total"] = analyze.quality_verdict(r["checks"], r["flags"], p["q"], rules)
        r["exit"], r["exit_reasons"] = analyze.exit_signal(r, rules)
        # beginner list: strong company, attractive price, no downtrend, and a fair value we trust
        r["beginner_pick"] = bool(r["verdict"] == "strong" and r["zone"] in ("deep_value", "buy")
                                  and r.get("trend_ok") and r["cap_size"] in ("Large", "Mid")
                                  and r.get("fv_confidence") in ("high", "medium")
                                  and (r.get("mos") or 0) < 100 and not r["flags"])
        out.append(r)
        details[r["symbol"]].update(r)
    df = pd.DataFrame(out).sort_values("score", ascending=False, na_position="last").reset_index(drop=True)
    return df, {"medians": meds}


def excluded_list(uni: pd.DataFrame, pm: pd.DataFrame, fund: dict, analysed: set, u: dict) -> list[dict]:
    """Every listed stock we don't show, with the plain-English reason (searchable on the site)."""
    pmi = pm.set_index("symbol") if not pm.empty else pm
    latest = pm["last_date"].max() if not pm.empty else None
    out = []
    for r in uni.itertuples():
        if r.symbol in analysed:
            continue
        if r.symbol not in pmi.index:
            why = "No recent trading data"
        else:
            p = pmi.loc[r.symbol]
            if p["last_date"] < latest - pd.Timedelta(days=10):
                why = "Not traded in the last 10 days (suspended or very illiquid)"
            elif p["price"] < u["min_price"]:
                why = f"Penny stock (price below ₹{u['min_price']}): too risky for beginners"
            elif p["avg_value_cr"] < u["min_avg_traded_value_cr"]:
                why = f"Too little trading (under ₹{u['min_avg_traded_value_cr'] * 100:.0f} lakh a day): hard to buy and sell at a fair price"
            elif r.symbol not in fund:
                why = "Company financials not available yet (new listing or data source gap)"
            else:
                why = "Not enough data to analyse"
        out.append({"symbol": r.symbol, "name": r.name, "reason": why})
    return out


def sector_summary(df: pd.DataFrame, meds: dict) -> list[dict]:
    out = []
    for sec, g in df.groupby("sector"):
        out.append({
            "sector": sec, "count": len(g), "mcap_cr": g["mcap_cr"].sum(),
            "ret_1m": g["ret_1m"].median(), "ret_1y": g["ret_1y"].median(), "chg_1d": g["chg_1d"].median(),
            "pe_median": meds.get(sec, {}).get("pe"), "pb_median": meds.get(sec, {}).get("pb"),
            "strong": int((g["verdict"] == "strong").sum()),
            "buy_zone": int(g["zone"].isin(["deep_value", "buy"]).sum()),
            "median_ratio": g["ratio"].median(),
        })
    return sorted(out, key=lambda x: -x["mcap_cr"])


def market_summary(df: pd.DataFrame, rules: dict) -> dict:
    big = df[df["cap_size"] == "Large"]
    ratio = big["ratio"].median()
    zone = next((z["id"] for z in rules["valuation"]["zones"] if ratio and ratio <= z["max_ratio"]), None)
    return {
        "large_cap_median_ratio": ratio, "large_cap_zone": zone,
        "pct_above_200dma": float((df["pct_vs_200dma"] > 0).mean() * 100),
        "advances": int((df["chg_1d"] > 0).sum()), "declines": int((df["chg_1d"] < 0).sum()),
        "verdicts": df["verdict"].value_counts().to_dict(), "zones": df["zone"].value_counts().to_dict(),
        "exits": df["exit"].value_counts().to_dict(),
    }


# --------------------------------------------------------------------------- main
def run(store_dir: str, out_dir: str, sources=None, full_prices: bool = False,
        max_fetch_minutes: float | None = None, throttle: float = 0.7) -> dict:
    rules = load_rules()
    src = sources or LiveSources()
    store = Store(store_dir)
    t0 = time.time()
    uni = step_universe(src, store, rules)
    prices = step_prices(src, store, uni["symbol"].tolist(), rules["universe"]["price_history_years"],
                         full_prices or datetime.now(timezone.utc).weekday() == 6)
    idx = step_indices(src, store)
    pm = price_metrics(prices)
    u = rules["universe"]
    eligible = pm[(pm["price"] >= u["min_price"]) & (pm["avg_value_cr"] >= u["min_avg_traded_value_cr"])
                  & (pm["last_date"] >= pm["last_date"].max() - pd.Timedelta(days=10))]["symbol"].tolist()
    log.info("eligible (liquid, active, price ≥ ₹%s): %d", u["min_price"], len(eligible))
    budget = max_fetch_minutes if max_fetch_minutes is not None else float(os.getenv("SCREENER_MAX_FETCH_MINUTES", "150"))
    fund = step_fundamentals(src, store, eligible, u["fundamentals_refresh_per_run"], budget, throttle)
    df, extra = analyse(uni, prices, pm, fund, eligible, rules, idx)

    # validation: never publish a site that suddenly lost most stocks
    prev = store.read_json("last_good.json", {})
    if prev.get("analysed") and len(df) < 0.6 * prev["analysed"]:
        raise RuntimeError(f"Validation failed: only {len(df)} stocks vs {prev['analysed']} last time")

    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "price_date": prices["date"].max().strftime("%Y-%m-%d"),
        "counts": {"listed": len(uni), "eligible": len(eligible), "analysed": len(df),
                   "with_fundamentals": len(fund)},
        "market": market_summary(df, rules),
        "sources": ["NSE equity list (nseindia.com)", "Yahoo Finance prices & company financials"],
        "demo": False,
    }
    excluded = excluded_list(uni, pm, fund, set(df["symbol"]), u)
    meta["counts"]["excluded"] = len(excluded)
    export(Path(out_dir), df, {r["symbol"]: r for r in df.to_dict("records")}, prices[prices["symbol"].isin(df["symbol"])],
           idx, rules, meta, sector_summary(df, extra["medians"]))
    (Path(out_dir) / "excluded.json").write_text(json.dumps(excluded, separators=(",", ":")))
    store.write_json("last_good.json", {"analysed": len(df), "at": meta["generated_at"]})
    store.log_run({"analysed": len(df), "eligible": len(eligible), "seconds": round(time.time() - t0)})
    log.info("done: %d stocks exported in %.0fs", len(df), time.time() - t0)
    return meta


def main():
    ap = argparse.ArgumentParser(description="Sankar Stock Screener daily data pipeline")
    ap.add_argument("--store", default="../store", help="folder for persistent raw data")
    ap.add_argument("--out", default="../web/public/data", help="folder the website reads")
    ap.add_argument("--full-prices", action="store_true", help="re-download full price history")
    ap.add_argument("--max-fetch-minutes", type=float, default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    run(args.store, args.out, full_prices=args.full_prices, max_fetch_minutes=args.max_fetch_minutes)


if __name__ == "__main__":
    main()
