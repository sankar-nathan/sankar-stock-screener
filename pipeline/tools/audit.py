"""Audit the published data: recompute every rule independently and report anything inconsistent.

    python tools/audit.py ../store/site        (or any folder holding stocks.json + rules.json)

Exit code 1 if any formula/rule inconsistency is found. Outliers are listed for human review.
"""
import json
import math
import statistics as st
import sys
from collections import Counter
from pathlib import Path


def main(folder: str) -> int:
    d = Path(folder)
    S = json.loads((d / "stocks.json").read_text())
    R = json.loads((d / "rules.json").read_text())
    errors, outliers = [], []
    zones = R["valuation"]["zones"]
    hard = {k for k, v in R["red_flags"].items() if v["severity"] == "flag"}
    ex = R["exit"]

    def err(s, msg):
        errors.append(f"{s['symbol']}: {msg}")

    for s in S:
        # ---- price-zone maths
        if s["fair_value"]:
            ratio = s["price"] / s["fair_value"]
            if abs(ratio - s["ratio"]) > 0.011:
                err(s, f"ratio {s['ratio']} != price/fair {ratio:.3f}")
            expect = next(z["id"] for z in zones if ratio <= z["max_ratio"])
            near_edge = any(abs(ratio - z["max_ratio"]) < 0.006 for z in zones)
            if expect != s["zone"] and not near_edge:
                err(s, f"zone {s['zone']} but ratio {s['ratio']} means {expect}")
            if abs(s["buy_below"] - 0.9 * s["fair_value"]) > 0.02 * s["fair_value"]:
                err(s, "buy_below is not 90% of fair value")
            if abs(s["trim_above"] - ex["overvalued_ratio"] * s["fair_value"]) > 0.02 * s["fair_value"]:
                err(s, "trim_above is not 130% of fair value")
            if abs((s["fair_value"] / s["price"] - 1) * 100 - s["mos"]) > 1.0:
                err(s, "upside % inconsistent")
        elif s["zone"] != "not_valued":
            err(s, "zone without fair value")

        # ---- quality checks: recompute pass/fail from the metrics
        checks = (R["universal"]["financial" if s["financial"] else "default"]
                  + R["sector_checks"].get(s["sector"], {}).get("checks", []))
        known = passed = 0
        for c in checks:
            v = s.get(c["metric"])
            got = s["checks"].get(c["id"])
            if v is None:
                if got is not None:
                    err(s, f"check {c['id']} has result without data")
                continue
            ok = v >= c["value"] if c["op"] == "gte" else v <= c["value"]
            # metrics are rounded to 2 decimals in the export; tolerate ties at the threshold
            if got is not None and ok != got and abs(v - c["value"]) > 0.011:
                err(s, f"check {c['id']}: metric {v} vs {c['value']} -> {ok}, stored {got}")
            known += 1
            passed += bool(got)
        if (known, passed) != (s["total"], s["passed"]):
            err(s, f"passed/total {s['passed']}/{s['total']} != {passed}/{known}")

        # ---- verdict
        hard_f = [f for f in s["flags"] if f in hard]
        if known < 3:
            exp_v = "unknown"
        elif hard_f:
            exp_v = "avoid"
        elif passed / known >= 0.75 and (s["q"] or 0) >= 50:
            exp_v = "strong"
        elif passed / known >= 0.5:
            exp_v = "average"
        else:
            exp_v = "weak"
        if exp_v != s["verdict"]:
            err(s, f"verdict {s['verdict']} expected {exp_v}")

        # ---- sell signal
        reasons = []
        if s["verdict"] == "avoid":
            reasons.append("quality_broken")
        if s["fair_value"] and s["price"] / s["fair_value"] > ex["overvalued_ratio"]:
            reasons.append("overvalued")
        if set(s["flags"]) & {"falling_profit", "debt_jump", "negative_cfo", "falling_sales"}:
            reasons.append("fundamentals_weakening")
        if s.get("pct_vs_200dma") is not None and (1 + s["pct_vs_200dma"] / 100) < ex["trend_break_vs_200dma"]:
            reasons.append("trend_break")
        exp_e = ("sell" if "quality_broken" in reasons else "trim" if "overvalued" in reasons
                 else "review" if reasons else "hold")
        edge = s["fair_value"] and abs(s["price"] / s["fair_value"] - ex["overvalued_ratio"]) < 0.006
        if exp_e != s["exit"] and not edge:
            err(s, f"exit {s['exit']} expected {exp_e} ({reasons})")

        # ---- beginner pick
        bp = (s["verdict"] == "strong" and s["zone"] in ("deep_value", "buy") and bool(s["trend_ok"])
              and s["cap_size"] in ("Large", "Mid") and s["fv_confidence"] in ("high", "medium")
              and (s["mos"] or 0) < 100 and not s["flags"])
        if bp != s["beginner_pick"]:
            err(s, "beginner_pick inconsistent")

        # ---- score
        for k in ("q", "g", "s", "v", "m", "score"):
            v = s.get(k)
            if v is not None and not (0 <= v <= 100):
                err(s, f"{k} out of 0-100: {v}")
        if s["score"] is None and s["q"] is not None and s["g"] is not None:
            err(s, "score missing although pillars exist")

        # ---- plausibility (data problems, not formula errors)
        def out(msg):
            outliers.append(f"{s['symbol']:12} {s['cap_size']:5} {msg}")
        if s["pe"] is not None and (s["pe"] < 2 or s["pe"] > 300):
            out(f"P/E {s['pe']}")
        if s["roe"] is not None and abs(s["roe"]) > 80:
            out(f"ROE {s['roe']}%")
        if s["mos"] is not None and s["mos"] > 150:
            out(f"fair value {s['mos']:.0f}% above price")
        if s["sales_cagr"] is not None and s["sales_cagr"] > 100:
            out(f"sales growth {s['sales_cagr']}%/yr")
        if s["mcap_cr"] is None:
            out("no market cap")

    print(f"stocks: {len(S)}")
    for k in ("verdict", "zone", "exit", "cap_size", "fv_confidence"):
        print(f"  {k:14}", dict(Counter(x[k] for x in S).most_common()))
    big = [x for x in S if x["cap_size"] == "Large" and x["ratio"]]
    if big:
        print(f"  large-cap median price/fair value: {st.median(x['ratio'] for x in big):.2f}")
    print(f"  beginner picks: {sum(x['beginner_pick'] for x in S)}")
    print(f"\nFORMULA/RULE ERRORS: {len(errors)}")
    for e in errors[:40]:
        print("  ", e)
    print(f"\nOUTLIERS to review by hand: {len(outliers)}")
    for o in outliers[:60]:
        print("  ", o)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "../store/site"))
