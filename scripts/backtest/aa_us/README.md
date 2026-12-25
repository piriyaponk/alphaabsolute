# AA-US (System 4) backtest: reproducible copy

Research only. Nothing here is imported by the live paper traders or any workflow.

| File | What it is |
|---|---|
| `original/scripts/backtest/02_compute_signals.py`, `99b_yearly_results.py` | The original scripts, byte for byte from git (`26368d2^`). Do not edit. |
| `universe_tickers.json` | The original 1,395 names: 506 (S&P 500 of the time of the download + 3 ETFs) + 889 names with market cap >= $5B on 2026-08-31 |
| `expansion_candidates.json` | The 903 candidates with their market cap on 2026-08-31 |
| `download_prices.py` | Downloads the prices for the original scripts, prints a data hash |
| `expected_original_output.txt` | Output of the 2026-12-25 rerun |
| `monthly_universe.py`, `us_shares_2026-12-25.json`, `expected_monthly_universe.txt` | The original rule with the list remade every month; its inputs and output |
| `audit_universe.py` | Fixes one thing at a time and tests point-in-time universes |

## Rerun
```
pip install -r requirements.txt pyarrow pyyaml
cd scripts/backtest/aa_us
python download_prices.py
cd original
python scripts/backtest/02_compute_signals.py
python scripts/backtest/99b_yearly_results.py > out.txt
diff out.txt ../expected_original_output.txt
cd .. && python audit_universe.py
```
`prices.parquet` and `signals.parquet` are too large for git. Yahoo revises prices and drops delisted names, so a later download can differ slightly.

## Results, 2026-12-25
Original method (monthly, 2017-01 to 2026-07, filled at the signal close, QQQ CAGR 21.1%):

| Step | CAGR | Max DD (month-end) |
|---|---|---|
| Recorded in 2026-08/09 | 60.9% | -25.6% |
| Original scripts rerun | 60.7% | -24.7% |
| Re-implementation in `audit_universe.py` | 60.8% | -24.7% |
| + month-end holiday bug fixed | 61.2% | -24.2% |
| + only names that already qualified on that date (`monthly_universe.py`, B) | 34.6% | -24.8% |
| List remade every month from all US stocks (`monthly_universe.py`, C) | 22.0% | -43.7% |

Correction: this table first said 21.4% for row B. That run dropped names worth >= $5B that were not yet in the S&P 500 (TSLA in 2020, APP in 2024).

Daily marking, next-open fills, weekly regime check, 0.15% round trip, to 2026-12-24:

| Universe | CAGR | Excess vs QQQ | Max DD | Sharpe |
|---|---|---|---|---|
| QQQ | 19.6% | - | -35.1% | 0.76 |
| Original list (hindsight) | 55.3% | +35.7 | -28.6% | 1.25 |
| Original list, qualified then (live weights) | 32.1% | +12.5 | -32.4% | 0.93 |
| **Remade every month from all US stocks (live weights)** | **17.6%** (6.3-17.6% by rebalance day) | **-2.0** | **-56.2%** | **0.54** |
| S&P 500 + Nasdaq-100 members then | 16.7% (11.0-17.3% by rebalance day) | -2.9 | -31.7% | 0.64 |
| S&P 500 then + all Nasdaq names listed today | 2.5% | -17.1 | -77.7% | 0.20 |

## Known limits
- Yahoo has no prices for many delisted names (S&P 500 + Nasdaq-100: 435 of 525 members in 2017, 510 of 517 in 2026), so results are probably still flattering.
- Past market cap is estimated as today's market cap scaled by adjusted price (constant share count).
- "All Nasdaq" uses today's listings.
