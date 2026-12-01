"""Checks, scores (DuckDB), fair value, buy zones and sell signals."""
from __future__ import annotations

import statistics
from typing import Any

import duckdb
import numpy as np
import pandas as pd

OPS = {"gte": lambda a, b: a >= b, "lte": lambda a, b: a <= b}


# --------------------------------------------------------------------------- checks
def checks_for(row: dict, rules: dict) -> list[dict]:
    uni = rules["universal"]["financial" if row["financial"] else "default"]
    sec = rules.get("sector_checks", {}).get(row["sector"], {}).get("checks", [])
    return [dict(c, stage=1) for c in uni] + [dict(c, stage=2) for c in sec]


def evaluate_checks(row: dict, rules: dict) -> dict[str, Any]:
    res = {}
    for c in checks_for(row, rules):
        v = row.get(c["metric"])
        res[c["id"]] = None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(OPS[c["op"]](v, c["value"]))
    return res


# --------------------------------------------------------------------------- scores
RANK_SPECS = {
    # name: (metric, higher_is_better)
    "r_roce": ("roce", True), "r_roe": ("roe", True), "r_roa": ("roa", True),
    "r_opm": ("op_margin", True), "r_cash": ("cfo_to_pat", True),
    "r_sales": ("sales_cagr", True), "r_eps": ("eps_cagr", True), "r_bv": ("bv_cagr", True),
    "r_consist": ("profit_consistency", True),
    "r_de": ("de", False), "r_int": ("int_cover", True), "r_cr": ("current_ratio", True),
    "r_nd": ("net_debt_ebitda", False), "r_eta": ("equity_to_assets", True), "r_vol": ("volatility", False),
    "r_mos": ("mos", True),
    "r_6m": ("ret_6m", True), "r_1y": ("ret_1y", True), "r_200": ("pct_vs_200dma", True),
}


def percentile_ranks(df: pd.DataFrame, min_sector_size: int) -> pd.DataFrame:
    """Percentile (0-100) of each metric within the stock's sector, computed in DuckDB."""
    con = duckdb.connect()
    cols = sorted({m for m, _ in RANK_SPECS.values()})
    src = df[["symbol", "sector"] + cols].copy()
    for c in cols:
        src[c] = pd.to_numeric(src[c], errors="coerce").astype("float64")
    con.register("src", src)
    exprs = []
    for name, (metric, hib) in RANK_SPECS.items():
        order = "ASC" if hib else "DESC"
        exprs.append(
            f"CASE WHEN {metric} IS NULL OR isnan({metric}) THEN NULL ELSE "
            f"100 * percent_rank() OVER (PARTITION BY grp, ({metric} IS NULL OR isnan({metric})) "
            f"ORDER BY {metric} {order}) END AS {name}")
    sql = f"""
      WITH g AS (
        SELECT *, CASE WHEN count(*) OVER (PARTITION BY sector) >= {int(min_sector_size)}
                       THEN sector ELSE '__market__' END AS grp
        FROM src)
      SELECT symbol, {', '.join(exprs)} FROM g
    """
    out = con.execute(sql).df()
    con.close()
    return out


def _avg(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.mean(vals)) if vals else None


def pillar_scores(r: dict, financial: bool) -> dict:
    if financial:
        q = _avg([r["r_roe"], r["r_roa"]])
        g = _avg([r["r_bv"], r["r_eps"], r["r_consist"]])
        s = _avg([r["r_eta"], r["r_vol"]])
    else:
        q = _avg([r["r_roce"], r["r_roe"], r["r_opm"], r["r_cash"]])
        g = _avg([r["r_sales"], r["r_eps"], r["r_consist"]])
        s = _avg([r["r_de"], r["r_int"], r["r_cr"], r["r_nd"], r["r_vol"]])
    return {"q": q, "g": g, "s": s, "v": r["r_mos"], "m": _avg([r["r_6m"], r["r_1y"], r["r_200"]])}


def total_score(p: dict, weights: dict) -> float | None:
    keymap = {"quality": "q", "growth": "g", "safety": "s", "valuation": "v", "momentum": "m"}
    num = den = 0.0
    for k, w in weights.items():
        v = p[keymap[k]]
        if v is not None and not (isinstance(v, float) and np.isnan(v)):
            num += v * w
            den += w
    return num / den if den >= 50 else None  # need at least half the weight to be meaningful


# --------------------------------------------------------------------------- valuation
def sector_medians(df: pd.DataFrame, pe_cap: float, min_size: int) -> dict:
    con = duckdb.connect()
    src = df[["sector", "pe", "pb"]].copy()
    src["pe"] = pd.to_numeric(src["pe"], errors="coerce")
    src["pb"] = pd.to_numeric(src["pb"], errors="coerce")
    con.register("src", src)
    rows = con.execute(f"""
        SELECT sector,
               median(pe) FILTER (WHERE pe > 0 AND pe < {pe_cap}) AS pe_med,
               median(pb) FILTER (WHERE pb > 0 AND pb < 30)       AS pb_med,
               count(*) AS n
        FROM src GROUP BY sector
        UNION ALL
        SELECT '__market__', median(pe) FILTER (WHERE pe > 0 AND pe < {pe_cap}),
               median(pb) FILTER (WHERE pb > 0 AND pb < 30), count(*) FROM src
    """).df()
    con.close()
    meds = {r.sector: {"pe": r.pe_med, "pb": r.pb_med, "n": int(r.n)} for r in rows.itertuples()}
    market = meds["__market__"]
    for k, v in meds.items():
        if v["n"] < min_size:
            meds[k] = {**market, "n": v["n"]}
    return meds


def fair_value(row: dict, med: dict, rules: dict) -> dict:
    """Blend of up to 3 methods. Returns fair value, zone and price levels."""
    val, mk = rules["valuation"], rules["market"]
    price = row.get("price")
    basis = row["valuation_basis"]
    fund = (row.get("eps_value") or row.get("eps_ttm")) if basis == "pe" else row.get("bvps")
    out = {"fair_value": None, "fv_methods": {}, "fv_confidence": None, "ratio": None,
           "mos": None, "zone": "not_valued", "zone_reason": None}
    if not price:
        out["zone_reason"] = "No recent price"
        return out
    if fund is None or fund <= 0:
        out["zone_reason"] = ("Loss-making: no meaningful fair value" if basis == "pe"
                              else "Negative net worth: no meaningful fair value")
        return out

    hist = [h[basis] for h in row.get(f"{basis}_hist", []) if 0 < h[basis] < (val["pe_cap"] if basis == "pe" else 30)]
    methods = {}
    if len(hist) >= val.get("min_history_months", 12):
        methods["own_history"] = statistics.median(hist) * fund
    sec_mult = med.get(basis)
    if sec_mult and not np.isnan(sec_mult):
        methods["sector"] = sec_mult * fund
    if basis == "pe" and not row["financial"]:
        g = min(max(row.get("eps_cagr") or 0.0, 0.0), val["graham_growth_cap_pct"])
        methods["graham"] = fund * (8.5 + 2 * g) * 4.4 / mk["bond_yield_pct"]
    roe = row.get("roe")
    if (row["financial"] or basis == "pb") and roe is not None and row.get("bvps"):
        lg, coe = mk["long_term_growth_pct"], mk["cost_of_equity_pct"]
        jpb = min(max((roe - lg) / (coe - lg), 0.3), 6.0)
        methods["justified_pb"] = jpb * row["bvps"]
    # guard against garbage inputs: ignore methods wildly away from price
    methods = {k: v for k, v in methods.items() if v and 0.15 * price <= v <= 6 * price}
    if not methods:
        out["zone_reason"] = "Not enough data to value"
        return out
    # weighted blend: the company's own valuation history counts most, because quality
    # companies keep trading at a premium to their sector and to textbook formulas
    w = val.get("method_weights", {})
    tot = sum(w.get(k, 1.0) for k in methods)
    fv = sum(v * w.get(k, 1.0) for k, v in methods.items()) / tot
    ratio = price / fv
    zone = next(z for z in val["zones"] if ratio <= z["max_ratio"])
    out.update({
        "fair_value": fv, "fv_methods": methods, "ratio": ratio, "mos": (fv / price - 1) * 100,
        "fv_confidence": ("low" if (max(methods.values()) / min(methods.values()) > 2.5
                                    or row.get("profit_jumped")
                                    or {"profit_spike", "data_mismatch"} & set(row.get("flags", [])))
                          else "high" if "own_history" in methods and len(hist) >= 36 and len(methods) >= 2
                          else "medium" if "own_history" in methods else "low"),
        "zone": zone["id"],
        "deep_value_below": fv * 0.70, "buy_below": fv * 0.90, "trim_above": fv * rules["exit"]["overvalued_ratio"],
    })
    return out


# --------------------------------------------------------------------------- verdicts
def quality_verdict(checks: dict, flags: list, q_score, rules: dict) -> tuple[str, int, int]:
    known = [v for v in checks.values() if v is not None]
    passed, total = sum(known), len(known)
    hard = [f for f in flags if rules["red_flags"].get(f, {}).get("severity") == "flag"]
    if total < 3:
        return "unknown", passed, total
    if hard:
        return "avoid", passed, total
    ratio = passed / total
    v = rules["scoring"]["verdict"]
    if ratio >= v["strong"]["min_pass_ratio"] and (q_score or 0) >= v["strong"]["min_quality"]:
        return "strong", passed, total
    if ratio >= v["good"]["min_pass_ratio"]:
        return "average", passed, total
    return "weak", passed, total


def exit_signal(row: dict, rules: dict) -> tuple[str, list[str]]:
    """Stock-level 'should holders sell?' signal: hold / review / trim / sell."""
    ex = rules["exit"]
    reasons = []
    if row["verdict"] == "avoid":
        reasons.append("quality_broken")
    if row.get("ratio") and row["ratio"] > ex["overvalued_ratio"]:
        reasons.append("overvalued")
    weak = {"falling_profit", "debt_jump", "negative_cfo", "falling_sales"} & set(row["flags"])
    if weak:
        reasons.append("fundamentals_weakening")
    if row.get("dma200") and row.get("price") and row["price"] < ex["trend_break_vs_200dma"] * row["dma200"]:
        reasons.append("trend_break")
    if "quality_broken" in reasons:
        return "sell", reasons
    if "overvalued" in reasons:
        return "trim", reasons
    if reasons:
        return "review", reasons
    return "hold", reasons
