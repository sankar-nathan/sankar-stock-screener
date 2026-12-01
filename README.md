# Sankar Stock Screener: Indian stock screener for beginners

Sankar Stock Screener answers three questions for every liquid NSE stock, in plain language:

1. **Is it a good company?** Health checks for profit, growth, debt and cash, plus extra checks for each sector and a red-flag scan.
2. **Is now a good time to buy?** Today's price compared with an estimated fair value (Deep value → Buy zone → Fair → Expensive → Overheated), with a buy-in-parts plan.
3. **When should I sell?** A sell signal for each stock (Hold / Review / Book some profit / Consider selling), plus personal sell rules on **My stocks** based on your own buy price.

It runs entirely free: **GitHub Actions** refreshes the data every weekday evening, and **GitHub Pages** hosts the website. There is no server and no database to maintain.

```
NSE equity list ─┐                 ┌─ stocks.json, rules.json, meta.json, sectors.json
Yahoo prices ────┼─► Python (pandas + DuckDB) ─► data/stocks/<SYMBOL>.json ─► Angular site (GitHub Pages)
Yahoo financials ┘     rules.yaml                (+ raw store kept on the `data` branch)
```

## Repository layout

| Folder | What it is |
|---|---|
| `pipeline/config/rules.yaml` | **Every screening rule and threshold.** Change a number here and the next run applies it; the website shows the same rules. |
| `pipeline/sankar_stock_screener/` | Pipeline: `sources/` (NSE, Yahoo), `metrics.py` (pandas), `analyze.py` (DuckDB percentile scores, fair value, verdicts, sell signals), `run.py` (orchestrator), `export.py` |
| `pipeline/tests/` | Tests that run the whole pipeline on fictional data |
| `pipeline/tools/demo_data.py` | Generates **fictional** demo data for offline UI work (the site shows a DEMO banner) |
| `web/` | Angular 22 app (standalone components, signals, zoneless, no UI library) |
| `.github/workflows/daily.yml` | Schedule: pipeline → save data → build → deploy |

## Put it online (one time, ~10 minutes)

1. Create a new **public** repository on GitHub, e.g. `stock-screener`, and push this folder to it:
   ```bash
   git init -b main && git add -A && git commit -m "Sankar Stock Screener stock screener"
   git remote add origin https://github.com/<your-user>/stock-screener.git
   git push -u origin main
   ```
2. On GitHub, go to **Settings → Pages → Build and deployment → Source** and select **GitHub Actions**.
3. Go to **Actions → "Daily data refresh & deploy" → Run workflow**.
   - The first run downloads 6 years of prices and the financials of every liquid stock, which takes about **1.5–3 hours**. Later runs take 20–40 minutes.
4. Open `https://<your-user>.github.io/stock-screener/`.

After that it updates itself at **19:00 IST every weekday**. On Sundays it also re-downloads full price history, to pick up stock splits and bonuses.

## Run it on your own computer

```bash
# Pipeline (Python 3.11+)
cd pipeline
pip install -r requirements.txt
python -m pytest -q                                          # tests use fictional data, no internet needed
python -m sankar_stock_screener.run --store ../store --out ../web/public/data   # REAL data (needs internet, takes hours the first time)
# or, for quick UI work with fictional companies:
python tools/demo_data.py --out ../web/public/data

# Website
cd ../web
npm install
npx ng serve            # http://localhost:4200
```

## How the screening works

| Gate | Logic (all thresholds in `rules.yaml`) |
|---|---|
| 1 · Quality | ROCE ≥ 15%, ROE ≥ 12%, sales and EPS growth ≥ 10%, debt/equity ≤ 0.5, interest cover ≥ 4×, cash conversion ≥ 0.8, liquidity ≥ ₹2 Cr/day. **Banks, NBFCs and insurers** get their own list: ROA, book-value growth, capital cushion. |
| 2 · Sector | 18 sector groups, each with its own checks (e.g. Metals: net debt ÷ EBITDA ≤ 2 and P/B ≤ 2; IT: margin ≥ 15%, ROCE ≥ 25%). Metrics the free data lacks (CASA, NPA, order book…) are listed as "check in the annual report". |
| 3 · Red flags | Losses, repeated losses, negative net worth, negative cash flow, profits not turning into cash, very high debt. Any one removes the stock. |
| 4 · Price | Fair value = median of up to 3 methods: (a) the stock's own past P/E or P/B, (b) its sector's current median, (c) a Graham growth formula adjusted for Indian bond yields, or justified P/B from ROE for lenders and cyclicals. Zone = price ÷ fair value. |
| Score | 0–100 percentile **within the sector** (DuckDB `percent_rank`): Quality 30 · Growth 20 · Safety 20 · Valuation 20 · Momentum 10. |
| Sell signal | *Sell*: red flags. *Book profit*: price > 1.3 × fair value. *Review*: weakening results or price < 85% of its 200-day average. *Hold*: otherwise. |
| My stocks | Stop-loss (−20% **and** weaker quality), trailing stop (−25% from peak), profit booking (+50% **and** overvalued). Stored in the browser only; use Back up/Restore to move devices. |

## Checking the numbers

- `python tools/audit.py <data folder>` recomputes every zone, check, verdict, sell signal and score for every stock and fails if anything is inconsistent. The daily workflow runs it before publishing.
- Each stock page has a **Verify on Screener.in** button. Always check a stock there before buying.
- Data guards: split/bonus-safe per-share history, USD→INR conversion for companies that report in dollars, median of 3 sources for trailing EPS, capped one-time profit spikes, and a cross-check of net worth. When sources disagree, the stock shows a warning and "low confidence".

## Robustness

- **Last good copy always kept.** Raw data lives on the `data` branch. If a source fails, the pipeline uses the stored copy. If the result looks broken (fewer than 60% of yesterday's stocks), the run fails and the live site keeps yesterday's version.
- **Rolling refresh.** Financials for the 450 oldest stocks are re-fetched each run (all stocks within about 3 days), with retries and throttling. One failing stock never stops the run.
- **Split/bonus detection.** If stored prices no longer match fresh adjusted prices, that stock's full history is re-downloaded.
- **Pluggable sources.** Each source is one small adapter. To switch Yahoo for a paid feed (e.g. Kite Connect) later, replace `sources/yahoo.py` and keep the same functions.

## Known limits (be honest with yourself)

- Prices are **end-of-day** (updated each evening), not live ticks. That is fine for long-term investing.
- Yahoo Finance is an unofficial source. It has about 4 years of annual financials and sometimes rate-limits GitHub's servers; when that happens, the stored data is used. Sector metrics like bank NPAs or order books are not in free data.
- Fair value is an **estimate**. Treat it as a guide for patience, not a price target.
- **Not investment advice.** Read the annual report before buying.
