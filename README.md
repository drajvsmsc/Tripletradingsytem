uvicorn scanner.web.app:app --reload --host 0.0.0.0 --port 8001

# Triple Screen NSE Scanner

Production-ready, agentic NSE stock scanner that implements Dr. Alexander Elder’s Triple Screen Trading System from *Trading for a Living*.

## Features
- Weekly MACD-Histogram slope as the trend filter (Screen 1).
- 2-day EMA of Force Index for the daily pullback/rally (Screen 2).
- Trailing buy-stop / sell-stop entry levels (Screen 3) using daily highs/lows.
- Tight stop-loss rule per the book (1 tick beyond trade day or prior day).
- Groww API integration with retries, caching, and TTL.
- Automatic fallback to Yahoo Finance (yfinance) for symbols Groww cannot serve.
- Tick sizes pulled from Groww instruments where available.
- Optional position sizing (risk-based) for candidates.
- Configurable universe, filters, and ranking.
- CSV outputs plus a Markdown/HTML report with per-symbol explanations.

## Setup
1. Create a virtualenv and install dependencies:

```bash
cd "/Users/rajvsmsc/Documents/New project/apps/triple_screen_scanner"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

2. Configure Groww credentials (do NOT put keys in files):

```bash
export GROWW_API_KEY="YOUR_KEY"
export GROWW_API_SECRET="YOUR_SECRET"
```

3. Update `config.yaml` with the correct Groww endpoints and parameter mapping.

## Run
```bash
python -m scanner run --universe NIFTY500 --asof 2026-02-07 --mode swing
```

Outputs are written to `./outputs` (configurable):
- `long_candidates.csv`
- `short_candidates.csv`
- `debug_signals.parquet` (or `.csv` fallback)
- `report.md`
- `report.html`

## Web App
Launch the local web UI:

```bash
uvicorn scanner.web.app:app --reload --host 0.0.0.0 --port 8001
```

Then open `http://localhost:8001` in your browser.

## Universe
Edit or replace the CSVs:
- `/Users/rajvsmsc/Documents/New project/apps/triple_screen_scanner/scanner/data/universes/nifty500.csv`
- `/Users/rajvsmsc/Documents/New project/apps/triple_screen_scanner/scanner/data/universes/nifty200.csv`

Or set `universe.sources.GROWW_ALL: "groww"` to pull the full list from Groww.

## Triple Screen Rules (Implemented)
- **Screen 1 (Weekly tide):** weekly MACD-Histogram slope (last bar vs previous). Up = long only, down = short only.
- **Screen 2 (Daily wave):** 2-day EMA of Force Index. Long setup when below 0; short setup when above 0.
- **Screen 3 (Entry):**
  - Long: buy-stop at today’s high + tick.
  - Short: sell-stop at today’s low − tick.
- **Stop-loss:**
  - Long: one tick below the lower of today’s or yesterday’s low.
  - Short: one tick above the higher of today’s or yesterday’s high.

Optional (off by default): enforce that Force Index does **not** hit a new multiweek extreme.

## Adjusted vs Raw Prices
Prices are used **as returned by Groww**. If Groww serves adjusted prices, the scanner will inherit them. Update `market.adjust_prices` in `config.yaml` to document your choice.

## Groww + YFinance Fallback
If Groww returns empty data for a symbol, the scanner automatically falls back to Yahoo Finance (yfinance).
Configure this in `config.yaml`:

```yaml
data:
  providers: ["groww", "yfinance"]

yfinance:
  enabled: true
  suffix: ".NS"
  interval: "1d"
  auto_adjust: false
```

## Position Sizing (Optional)
Enable risk-based position sizing in `config.yaml`:

```yaml
portfolio:
  account_equity: 1000000
  risk_per_trade_pct: 0.01
  max_position_value_pct: 0.2
```

When set, outputs include `position_size`, `position_value`, and `risk_budget`.
## Example Output Snippet
`long_candidates.csv` (example):

```csv
symbol,weekly_macd_hist,weekly_macd_hist_prev,weekly_slope,weekly_slope_value,daily_force_2ema,daily_force_sign,screen1_pass,screen2_pass,screen3_order_price,suggested_stop_price,risk_per_share,risk_pct,rank_score,rationale
RELIANCE,1.24,1.02,UP,0.22,-1854321.0,NEG,True,True,2510.05,2468.95,41.10,0.016,0.84,"LONG tide=UP force=NEG entry=2510.05 stop=2468.95"
```

## Tests
```bash
pytest -q
```

## Notes
- The scanner uses the **last available trading day** and does not wait for Friday when resampling weekly data.
- Update `filters` and `ranking` in `config.yaml` to tune liquidity/risk constraints and ranking weights.
