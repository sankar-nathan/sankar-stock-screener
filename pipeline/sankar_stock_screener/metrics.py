"""Turn raw prices + fundamentals into the metrics every screen uses (pandas)."""
from __future__ import annotations

import math
import statistics
from typing import Any

import numpy as np
import pandas as pd

from .sectors import sector_group


# --------------------------------------------------------------------------- helpers
def _num(x) -> float | None:
    try:
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _series(stmt: dict, *rows: str) -> list[tuple[pd.Timestamp, float]]:
    """Annual values of the first available row name, oldest first."""
    out = []
    for date, vals in sorted(stmt.items()):
        for r in rows:
            v = _num(vals.get(r))
            if v is not None:
                out.append((pd.Timestamp(date), v))
                break
    return out


def _cagr(series: list[tuple[pd.Timestamp, float]]) -> float | None:
    if len(series) < 2:
        return None
    (d0, v0), (d1, v1) = series[0], series[-1]
    years = (d1 - d0).days / 365.25
    if years < 0.9 or v0 is None or v1 is None or v0 <= 0 or v1 <= 0:
        return None
    return ((v1 / v0) ** (1 / years) - 1) * 100


def _latest(series):
    return series[-1][1] if series else None


def _down_streak(series, n=2) -> bool:
    """True when the last n year-on-year changes were all declines."""
    if len(series) < n + 1:
        return False
    vals = [v for _, v in series[-(n + 1):]]
    return all(b < a for a, b in zip(vals, vals[1:]))


def _safe_div(a, b, scale=1.0):
    a, b = _num(a), _num(b)
    if a is None or b is None or b == 0:
        return None
    return a / b * scale


# --------------------------------------------------------------------------- price metrics
def price_metrics(prices: pd.DataFrame) -> pd.DataFrame:
    """One row per symbol of price-derived metrics (input sorted or not)."""
    rows = []
    for sym, g in prices.sort_values("date").groupby("symbol", sort=False):
        c = g["close"].to_numpy(dtype=float)
        v = g["volume"].to_numpy(dtype=float)
        if len(c) < 2:
            continue
        last = c[-1]

        def ret(n):
            return (last / c[-n - 1] - 1) * 100 if len(c) > n else None

        dma200 = c[-200:].mean() if len(c) >= 200 else None
        yr = c[-252:]
        daily = np.diff(np.log(yr)) if len(yr) > 20 else np.array([])
        rows.append({
            "symbol": sym,
            "price": last,
            "last_date": g["date"].iloc[-1],
            "chg_1d": (last / c[-2] - 1) * 100,
            "ret_1m": ret(21), "ret_6m": ret(126), "ret_1y": ret(252), "ret_3y": ret(756),
            "dma50": c[-50:].mean() if len(c) >= 50 else None,
            "dma200": dma200,
            "pct_vs_200dma": (last / dma200 - 1) * 100 if dma200 else None,
            "high_52w": yr.max(), "low_52w": yr.min(),
            "drawdown_52w": (last / yr.max() - 1) * 100,
            "avg_value_cr": float(np.mean(c[-60:] * v[-60:]) / 1e7),
            "volatility": float(daily.std() * np.sqrt(252) * 100) if daily.size else None,
            "history_days": len(c),
        })
    return pd.DataFrame(rows)


def monthly_multiple(prices_sym: pd.DataFrame, per_share: list, key: str, lag_days: int = 60,
                     years: int = 5) -> list[dict]:
    """Month-end price ÷ the latest yearly per-share value that was public at that date."""
    if not per_share:
        return []
    px = prices_sym.set_index("date")["close"].resample("ME").last().dropna()
    px = px[px.index >= px.index.max() - pd.DateOffset(years=years)]
    out, ps = [], sorted(per_share)
    for d, p in px.items():
        known = [v for fy, v in ps if fy + pd.Timedelta(days=lag_days) <= d]
        if known and known[-1] > 0:
            out.append({"date": d.strftime("%Y-%m-%d"), key: p / known[-1]})
    return out


def price_on(prices_sym: pd.DataFrame, when: pd.Timestamp) -> float | None:
    """Last close on or before `when` (prices_sym sorted by date)."""
    sub = prices_sym[prices_sym["date"] <= when]
    if sub.empty or (when - sub["date"].iloc[-1]).days > 10:
        return None
    return float(sub["close"].iloc[-1])


# --------------------------------------------------------------------------- fundamentals
INFO_MONEY = ("netIncomeToCommon", "totalRevenue", "ebitda", "totalDebt", "totalCash",
              "operatingCashflow", "freeCashflow")


def statement_currency(payload: dict) -> str:
    """'INR' or 'USD'. Some dual-listed companies (e.g. Infosys) file their Yahoo statements in USD."""
    info = payload.get("info", {}) or {}
    cur = info.get("financialCurrency")
    if cur:
        return str(cur).upper()
    # older stored data has no currency field: detect USD by the size of EPS vs profit per share
    te, sh = _num(info.get("trailingEps")), _num(info.get("sharesOutstanding"))
    net = _series(payload.get("income", {}), "Net Income Common Stockholders", "Net Income")
    if te and sh and net and net[-1][1] > 0:
        r = te / (net[-1][1] / sh)
        if 82 <= r <= 100:
            return "USD"
    return "INR"


def to_inr(payload: dict, fx) -> dict:
    """Convert a USD-reported payload to rupees, using the USD/INR rate on each statement date."""
    out = {"info": dict(payload.get("info", {}))}
    for k in INFO_MONEY:
        if _num(out["info"].get(k)) is not None:
            out["info"][k] = out["info"][k] * fx(None)
    for part in ("income", "balance", "cashflow", "balance_q"):
        out[part] = {}
        for d, vals in (payload.get(part) or {}).items():
            rate = fx(pd.Timestamp(d))
            out[part][d] = {k: (v if k in ("Ordinary Shares Number", "Share Issued") else v * rate)
                            for k, v in vals.items()}
    return out


def fundamental_metrics(symbol: str, payload: dict, price: float | None,
                        prices_sym: pd.DataFrame | None, rules: dict, fx=None) -> dict[str, Any]:
    currency = statement_currency(payload)
    if currency == "USD":
        payload = to_inr(payload, fx or (lambda d: rules["market"].get("usd_inr_fallback", 88.0)))
    info = payload.get("info", {}) or {}
    inc, bal, cf = payload.get("income", {}), payload.get("balance", {}), payload.get("cashflow", {})

    revenue = _series(inc, "Total Revenue", "Operating Revenue")
    net = _series(inc, "Net Income Common Stockholders", "Net Income")
    eps = _series(inc, "Diluted EPS", "Basic EPS")
    ebit = _series(inc, "EBIT", "Operating Income")
    interest = _series(inc, "Interest Expense")
    ebitda_s = _series(inc, "EBITDA", "Normalized EBITDA")
    equity = _series(bal, "Stockholders Equity", "Common Stock Equity")
    debt = _series(bal, "Total Debt")
    assets = _series(bal, "Total Assets")
    cur_liab = _series(bal, "Current Liabilities")
    cur_assets = _series(bal, "Current Assets")
    cash = _series(bal, "Cash And Cash Equivalents")
    shares_s = _series(bal, "Ordinary Shares Number", "Share Issued")
    cfo = _series(cf, "Operating Cash Flow")
    bq = payload.get("balance_q", {}) or {}
    equity_q = _series(bq, "Stockholders Equity", "Common Stock Equity")
    debt_q = _series(bq, "Total Debt")
    assets_q = _series(bq, "Total Assets")
    fcf = _series(cf, "Free Cash Flow")

    sector = sector_group(info.get("sector"), info.get("industry"))
    sec_cfg = rules["sectors"].get(sector, rules["sectors"]["Others"])
    financial = bool(sec_cfg["financial"])

    shares = _num(info.get("sharesOutstanding")) or _latest(shares_s)
    eq_l, debt_l, net_l = _latest(equity), _latest(debt) or 0.0, _latest(net)
    assets_l = _latest(assets)
    # balance-sheet items: use the newest of annual vs latest quarterly/half-year filing
    if equity_q and (not equity or equity_q[-1][0] > equity[-1][0]):
        eq_l = equity_q[-1][1]
        debt_l = (_latest(debt_q) if debt_q and debt_q[-1][0] == equity_q[-1][0] else debt_l) or 0.0
        assets_l = _latest(assets_q) if assets_q and assets_q[-1][0] == equity_q[-1][0] else assets_l
    ebit_l = _latest(ebit)
    # Trailing-12-month EPS: Yahoo's own figure is sometimes not adjusted after a split/bonus.
    # Take the middle of up to 3 independent estimates, so one bad source can't decide alone.
    cands = [v for v in (_num(info.get("trailingEps")),
                         (_num(info.get("netIncomeToCommon")) / shares) if (shares and _num(info.get("netIncomeToCommon"))) else None,
                         (net_l / shares) if (shares and net_l is not None) else None) if v is not None]
    if len(cands) >= 3:
        eps_ttm = statistics.median(cands)
    elif len(cands) == 2:
        a, b = cands
        eps_ttm = min(a, b) if (a > 0 and b > 0 and max(a, b) / min(a, b) > 1.5) else a
    else:
        eps_ttm = cands[0] if cands else None
    eps_fy = (net_l / shares) if (shares and net_l is not None) else None
    # one-time profit jumps (asset sales, inventory gains) shouldn't make a stock look cheap
    eps_value = eps_ttm
    spike = bool(eps_ttm and eps_fy and eps_fy > 0 and eps_ttm > 1.6 * eps_fy)
    if spike:
        eps_value = 1.6 * eps_fy
    bvps = (eq_l / shares) if (eq_l and shares) else _num(info.get("bookValue"))

    m: dict[str, Any] = {"symbol": symbol, "sector": sector, "industry": info.get("industry"),
                         "financial": financial, "cyclical": bool(sec_cfg["cyclical"]),
                         "valuation_basis": sec_cfg["valuation"]}
    m["name"] = info.get("longName") or info.get("shortName")
    m["mcap_cr"] = (_num(info.get("marketCap")) or ((price or 0) * (shares or 0)) or None)
    m["mcap_cr"] = m["mcap_cr"] / 1e7 if m["mcap_cr"] else None
    # cross-check net worth: Yahoo's balance sheet sometimes includes subsidiaries' minority
    # shareholders (e.g. HDFC Bank). If it disagrees with Yahoo's own book value by >25%,
    # trust the book value and warn the user to verify.
    bv_info = _num(info.get("bookValue"))
    bv_mismatch = bool(bvps and bv_info and bv_info > 0 and not (0.8 <= bvps / bv_info <= 1.25))
    if bv_mismatch:
        bvps = bv_info
    m["eps_ttm"], m["bvps"], m["eps_value"] = eps_ttm, bvps, eps_value
    m["bv_mismatch"] = bv_mismatch
    m["currency_converted"] = currency != "INR"
    m["pe"] = price / eps_ttm if (price and eps_ttm and eps_ttm > 0) else None
    m["pb"] = price / bvps if (price and bvps and bvps > 0) else _num(info.get("priceToBook"))
    if bv_mismatch and shares and net_l is not None:
        eq_l = bvps * shares          # use the consistent net worth everywhere below
    m["ev_ebitda"] = _num(info.get("enterpriseToEbitda"))

    # ROE / ROA the Screener.in way: last full year's profit / average of opening & closing balance
    def _avg_last2(s):
        return (s[-1][1] + s[-2][1]) / 2 if len(s) >= 2 else _latest(s)
    roe_y, roa_y = _num(info.get("returnOnEquity")), _num(info.get("returnOnAssets"))
    avg_eq, avg_as = _avg_last2(equity), _avg_last2(assets)
    if bv_mismatch:
        avg_eq = eq_l
    m["roe"] = (_safe_div(net_l, avg_eq, 100) if (net_l is not None and avg_eq and avg_eq > 0)
                else (roe_y * 100 if roe_y is not None else None))
    m["roa"] = (_safe_div(net_l, avg_as, 100) if (net_l is not None and avg_as)
                else (roa_y * 100 if roa_y is not None else None))
    cap_emp = None
    if _latest(assets) is not None and _latest(cur_liab) is not None:
        cap_emp = _latest(assets) - _latest(cur_liab)
    elif eq_l is not None:
        cap_emp = eq_l + debt_l
    m["roce"] = None if financial else _safe_div(ebit_l, cap_emp, 100)
    opm = _num(info.get("operatingMargins"))
    m["op_margin"] = opm * 100 if opm is not None else _safe_div(ebit_l, _latest(revenue), 100)
    npm = _num(info.get("profitMargins"))
    m["net_margin"] = npm * 100 if npm is not None else _safe_div(net_l, _latest(revenue), 100)
    m["de"] = None if financial else (_safe_div(debt_l, eq_l) if eq_l and eq_l > 0 else None)
    int_l = abs(_latest(interest)) if _latest(interest) else None
    if financial:
        m["int_cover"] = None
    elif int_l:
        m["int_cover"] = _safe_div(ebit_l, int_l)
    else:
        # no interest line: only "unlimited cover" when the company really has no debt
        m["int_cover"] = 99.0 if (ebit_l and ebit_l > 0 and debt_l <= 0) else None
    m["current_ratio"] = None if financial else _safe_div(_latest(cur_assets), _latest(cur_liab))
    m["equity_to_assets"] = _safe_div(eq_l, assets_l, 100)

    # cash conversion: operating cash flow vs profit over the last 3 years
    cfo3 = [v for _, v in cfo[-3:]]
    net3 = [v for _, v in net[-3:]]
    m["cfo_to_pat"] = (sum(cfo3) / sum(net3)) if (not financial and cfo3 and net3 and sum(net3) > 0) else None

    ebitda = _num(info.get("ebitda")) or _latest(ebitda_s)
    m["net_debt_ebitda"] = None if financial else (
        (debt_l - (_latest(cash) or 0)) / ebitda if ebitda and ebitda > 0 else None)

    m["sales_cagr"] = _cagr(revenue)
    # profit growth from net profit (immune to bonus issues / splits that break per-share history)
    m["eps_cagr"] = _cagr(net) if len(net) >= 2 else _cagr(eps)
    m["bv_cagr"] = _cagr(equity)
    m["years_of_data"] = len(net)
    # if profit multiplied over the history window, old P/Es were inflated by depressed profits
    m["profit_jumped"] = bool(len(net) >= 2 and net[0][1] > 0 and net[-1][1] / net[0][1] > 2.5)
    if len(net) >= 2:
        ups = sum(1 for (_, a), (_, b) in zip(net, net[1:]) if b > a)
        m["profit_up_years"] = f"{ups}/{len(net) - 1}"
        m["profit_consistency"] = ups / (len(net) - 1) * 100
    else:
        m["profit_up_years"], m["profit_consistency"] = None, None

    dy = _num(info.get("trailingAnnualDividendYield"))
    if dy is None:
        dy = _num(info.get("dividendYield"))
        dy = dy / 100 if (dy is not None and dy > 0.3) else dy
    m["div_yield"] = dy * 100 if dy is not None else None
    ins, inst = _num(info.get("heldPercentInsiders")), _num(info.get("heldPercentInstitutions"))
    m["insider_pct"] = ins * 100 if ins is not None else None
    m["inst_pct"] = inst * 100 if inst is not None else None

    # ----------------------------------------------------------- history of valuation multiples
    # Monthly P/E and P/B history. Prices are split/bonus-adjusted, so per-share values must be
    # too: we divide yearly profit and net worth by TODAY's share count (Yahoo's reported EPS
    # is not always restated after bonus issues, e.g. HDFC Bank).
    pe_hist, pb_hist = [], []
    if prices_sym is not None and not prices_sym.empty and shares:
        eps_adj = [(d, v / shares) for d, v in net]
        bv_adj = [(d, v / shares) for d, v in equity]
        pe_hist = monthly_multiple(prices_sym, eps_adj, "pe")
        pb_hist = monthly_multiple(prices_sym, bv_adj, "pb")
    m["pe_hist"], m["pb_hist"] = pe_hist, pb_hist

    # ----------------------------------------------------------- red flags (data-driven only)
    flags = []
    if net_l is not None and net_l < 0:
        flags.append("loss_latest")
    if sum(1 for _, v in net[-4:] if v < 0) >= 2:
        flags.append("repeated_losses")
    if eq_l is not None and eq_l <= 0:
        flags.append("negative_equity")
    if not financial:
        always_profitable = bool(net) and all(v > 0 for _, v in net)
        if len(cfo) >= 2 and sum(v for _, v in cfo) <= 0:
            # hard flag unless it's a steadily profitable group whose cash goes into a lending
            # arm or fast growth (e.g. two-wheeler makers with finance subsidiaries)
            flags.append("negative_cfo" if always_profitable else "no_cash")
        elif sum(1 for _, v in cfo[-3:] if v < 0) >= 2:
            flags.append("negative_cfo")         # caution
        if m["cfo_to_pat"] is not None and len(cfo3) >= 2 and m["cfo_to_pat"] < 0.5 and "no_cash" not in flags:
            flags.append("paper_profits")        # caution (lumpy order-based or lending-arm businesses)
        hd = rules["red_flags"]["high_debt"]
        limit = hd.get("sector_threshold", {}).get(sector, hd["threshold"])
        if m["de"] is not None and m["de"] > limit:
            # debt is dangerous when profits can't comfortably pay the interest
            covered = m["int_cover"] is not None and m["int_cover"] >= hd.get("safe_interest_cover", 3)
            flags.append("high_debt_covered" if covered else "high_debt")
        if len(debt) >= 3 and len(equity) >= 3 and equity[-3][1] > 0 and eq_l and eq_l > 0:
            de_then = debt[-3][1] / equity[-3][1]
            if m["de"] is not None and m["de"] - de_then > 0.5 and m["de"] > 1:
                flags.append("debt_jump")
    if spike:
        flags.append("profit_spike")
    if _down_streak(revenue):
        flags.append("falling_sales")
    if _down_streak(net):
        flags.append("falling_profit")
    if m["insider_pct"] is not None and m["insider_pct"] < 25:
        flags.append("low_holding")
    m["flags"] = flags

    # annual table for the stock page
    years = sorted({d for d, _ in revenue} | {d for d, _ in net})
    lookup = lambda s: {d: v for d, v in s}  # noqa: E731
    eps_adj_l = [(d, v / shares) for d, v in net] if shares else eps
    R, N, E, EQ, D, C = map(lookup, (revenue, net, eps_adj_l, equity, debt, cfo))
    m["annual"] = [{
        "year": d.strftime("%Y-%m-%d"), "revenue_cr": _cr(R.get(d)), "profit_cr": _cr(N.get(d)),
        "eps": E.get(d), "equity_cr": _cr(EQ.get(d)), "debt_cr": _cr(D.get(d)), "cfo_cr": _cr(C.get(d)),
    } for d in years]
    m["about"] = (info.get("longBusinessSummary") or "")[:900]
    m["website"] = info.get("website")
    return m


def _cr(v):
    return round(v / 1e7, 2) if v is not None else None
