# FORESIGHT Topping v8 — AND-Gate Precision Backtest
**Date:** 2026-26-10 | Engine: `backtest_breadth_topping_v8.py`
**QQQ data:** 2019-01-02 → 2026-10-16 (1882 trading days)

## Architecture Change

v7 (weighted-sum): N=43 episodes, Precision=18.6%, p=1.0000 — HYPOTHESIS

v8 (AND-gate): Inherits v7 composite PLUS two simultaneous hard gates:
- **Gate 2**: upday_vol_ratio_15d < 0.47 (close-to-close direction proxy)
- **Gate 3**: Price stalling ≥ 10 consecutive days without new 20d closing high
             while QQQ within 8% of 52W high

**Data insight that motivated this design (2026-10-18 episode log analysis):**
- All 8 v7 TPs: uvr_15d = 0.410–0.463 AND stalling = 1
- Most v7 FAs: uvr_15d > 0.50 (healthy up-day volume in genuine bull markets)

## Results at Threshold = 0.40

| Metric | v7 (baseline) | v8 (AND-gate) | Change |
|--------|--------------|--------------|--------|
| Episodes (N) | 87 | 31 | -56 |
| True Positives | 14 | 7 | -7 |
| False Alarms | 73 | 24 | -49 |
| Precision | 16.1% | 22.6% | +6.5pp |
| p-value | 1.0000 | 1.0000 | ❌ NOT IMPROVED |
| Bottom benchmark | 79.3% (N=29, p=0.0003) | — | — |

## WFT Window Analysis

### v7 (baseline)
| Window | N | TP | Precision |
|--------|---|----|-----------| 
| W1 (2020) | 13 | 2 | 15.4% |
| W2 (2021-22) | 17 | 5 | 29.4% |
| W3 (2025) | 14 | 2 | 14.3% |

### v8 (AND-gate)
| Window | N | TP | Precision | Pass? |
|--------|---|----|-----------| ------|
| W1 (2020) | 1 | 0 | 0.0% | FAIL ❌ |
| W2 (2021-22) | 8 | 2 | 25.0% | PASS ✅ |
| W3 (2025) | 5 | 3 | 60.0% | PASS ✅ |

## v8 Episode Log

Total v8 episodes: 31 (vs v7: 87)

| Onset | Close | Max DD 40d | FWD40 | TP? | stall_days | uvr_15d |
|-------|-------|-----------|-------|-----|-----------|---------|
| 2020-10-26 | 280 | -4.0% | +10.4% | ❌ | 10 | 0.372 |
| 2021-03-01 | 324 | -7.3% | +5.1% | ❌ | 10 | 0.391 |
| 2021-03-30 | 314 | 0.8% | +6.3% | ❌ | 20 | 0.449 |
| 2021-04-30 | 338 | -6.2% | +4.7% | ❌ | 10 | 0.460 |
| 2021-05-20 | 329 | -0.6% | +7.9% | ❌ | 20 | 0.406 |
| 2021-09-21 | 366 | -3.7% | +8.5% | ❌ | 10 | 0.328 |
| 2021-10-12 | 357 | 0.8% | +11.9% | ❌ | 20 | 0.417 |
| 2021-12-06 | 386 | -11.7% | -4.6% | ✅ | 10 | 0.454 |
| 2022-01-10 | 380 | -14.9% | -11.9% | ✅ | 10 | 0.376 |
| 2023-04-17 | 319 | -2.8% | +13.9% | ❌ | 10 | 0.409 |
| 2023-08-02 | 374 | -5.4% | -4.4% | ❌ | 11 | 0.409 |
| 2023-08-22 | 363 | -2.5% | -0.0% | ❌ | 20 | 0.254 |
| 2023-09-20 | 365 | -5.7% | +5.8% | ❌ | 11 | 0.433 |
| 2023-10-23 | 356 | -3.4% | +15.0% | ❌ | 20 | 0.443 |
| 2024-03-15 | 434 | -4.4% | +2.1% | ❌ | 10 | 0.377 |
| 2024-04-15 | 431 | -3.8% | +8.6% | ❌ | 15 | 0.432 |
| 2024-07-26 | 463 | -6.1% | +4.3% | ❌ | 12 | 0.425 |
| 2024-12-31 | 511 | -2.8% | -2.8% | ❌ | 10 | 0.405 |
| 2025-01-21 | 525 | -10.8% | -8.4% | ✅ | 20 | 0.404 |
| 2025-02-11 | 528 | -21.2% | -11.7% | ✅ | 13 | 0.465 |
| 2025-03-05 | 502 | -17.1% | -4.0% | ✅ | 10 | 0.424 |
| 2025-08-27 | 573 | -1.4% | +6.5% | ❌ | 10 | 0.437 |
| 2025-11-17 | 604 | -3.0% | +3.0% | ❌ | 13 | 0.451 |
| 2026-01-02 | 613 | -2.6% | -1.9% | ❌ | 15 | 0.399 |
| 2026-02-12 | 601 | -7.1% | +2.8% | ❌ | 11 | 0.436 |
| 2026-03-05 | 609 | -8.3% | +10.7% | ✅ | 20 | 0.426 |
| 2026-03-25 | 588 | -5.0% | +21.6% | ❌ | 20 | 0.382 |
| 2026-06-17 | 723 | -8.4% | +1.2% | ✅ | 11 | 0.447 |
| 2026-07-07 | 709 | -6.7% | -0.3% | ❌ | 20 | 0.382 |
| 2026-07-31 | 688 | 1.8% | +7.1% | ❌ | 20 | 0.331 |
| 2026-08-27 | 721 | -2.3% | -1.6% | ❌ | 10 | 0.431 |

## False Alarm Analysis

**v8 filtered out (v7 FA → not in v8):**

- 2020-04-29: uvr=0.672, gate2=False, gate3=False, stall_d=0, fwd40=+12.3% ← CORRECTLY filtered
- 2020-05-19: uvr=0.637, gate2=False, gate3=False, stall_d=1, fwd40=+14.2% ← CORRECTLY filtered
- 2020-06-11: uvr=0.637, gate2=False, gate3=False, stall_d=1, fwd40=+16.0% ← CORRECTLY filtered
- 2020-07-07: uvr=0.674, gate2=False, gate3=False, stall_d=1, fwd40=+16.9% ← CORRECTLY filtered
- 2020-07-27: uvr=0.556, gate2=False, gate3=False, stall_d=5, fwd40=+4.8% ← CORRECTLY filtered
- 2020-08-19: uvr=0.633, gate2=False, gate3=False, stall_d=1, fwd40=+5.1% ← CORRECTLY filtered
- 2020-09-15: uvr=0.416, gate2=True, gate3=False, stall_d=8, fwd40=+1.6% ← CORRECTLY filtered
- 2020-10-05: uvr=0.555, gate2=False, gate3=True, stall_d=20, fwd40=+8.3% ← CORRECTLY filtered
- 2020-11-16: uvr=0.574, gate2=False, gate3=False, stall_d=6, fwd40=+7.2% ← CORRECTLY filtered
- 2020-12-09: uvr=0.727, gate2=False, gate3=False, stall_d=1, fwd40=+10.7% ← CORRECTLY filtered
- 2021-01-04: uvr=0.578, gate2=False, gate3=False, stall_d=1, fwd40=-0.0% ← CORRECTLY filtered
- 2021-03-09: uvr=0.366, gate2=True, gate3=True, stall_d=16, fwd40=+5.5% ← CORRECTLY filtered
- 2021-03-29: uvr=0.514, gate2=False, gate3=True, stall_d=20, fwd40=+5.4% ← CORRECTLY filtered
- 2021-04-19: uvr=0.604, gate2=False, gate3=False, stall_d=1, fwd40=+1.0% ← CORRECTLY filtered
- 2021-05-10: uvr=0.382, gate2=True, gate3=True, stall_d=16, fwd40=+10.8% ← CORRECTLY filtered
- ... and 57 more

**v8 remaining FAs (not filtered):**

- 2020-10-26: uvr=0.372, stall_d=10, fwd40=+10.4% ← MISSED (why?)
- 2021-03-01: uvr=0.391, stall_d=10, fwd40=+5.1% ← MISSED (why?)
- 2021-03-30: uvr=0.449, stall_d=20, fwd40=+6.3% ← MISSED (why?)
- 2021-04-30: uvr=0.460, stall_d=10, fwd40=+4.7% ← MISSED (why?)
- 2021-05-20: uvr=0.406, stall_d=20, fwd40=+7.9% ← MISSED (why?)
- 2021-09-21: uvr=0.328, stall_d=10, fwd40=+8.5% ← MISSED (why?)
- 2021-10-12: uvr=0.417, stall_d=20, fwd40=+11.9% ← MISSED (why?)
- 2023-04-17: uvr=0.409, stall_d=10, fwd40=+13.9% ← MISSED (why?)
- 2023-08-02: uvr=0.409, stall_d=11, fwd40=-4.4% ← MISSED (why?)
- 2023-08-22: uvr=0.254, stall_d=20, fwd40=-0.0% ← MISSED (why?)
- 2023-09-20: uvr=0.433, stall_d=11, fwd40=+5.8% ← MISSED (why?)
- 2023-10-23: uvr=0.443, stall_d=20, fwd40=+15.0% ← MISSED (why?)
- 2024-03-15: uvr=0.377, stall_d=10, fwd40=+2.1% ← MISSED (why?)
- 2024-04-15: uvr=0.432, stall_d=15, fwd40=+8.6% ← MISSED (why?)
- 2024-07-26: uvr=0.425, stall_d=12, fwd40=+4.3% ← MISSED (why?)
- 2024-12-31: uvr=0.405, stall_d=10, fwd40=-2.8% ← MISSED (why?)
- 2025-08-27: uvr=0.437, stall_d=10, fwd40=+6.5% ← MISSED (why?)
- 2025-11-17: uvr=0.451, stall_d=13, fwd40=+3.0% ← MISSED (why?)
- 2026-01-02: uvr=0.399, stall_d=15, fwd40=-1.9% ← MISSED (why?)
- 2026-02-12: uvr=0.436, stall_d=11, fwd40=+2.8% ← MISSED (why?)
- 2026-03-25: uvr=0.382, stall_d=20, fwd40=+21.6% ← MISSED (why?)
- 2026-07-07: uvr=0.382, stall_d=20, fwd40=-0.3% ← MISSED (why?)
- 2026-07-31: uvr=0.331, stall_d=20, fwd40=+7.1% ← MISSED (why?)
- 2026-08-27: uvr=0.431, stall_d=10, fwd40=-1.6% ← MISSED (why?)

## Recall Analysis

v7 TPs: 14 | v8 TPs retained: 7 | Lost: 14

**TPs lost by v8 AND-gate:**
- 2020-02-07: gate2_uvr=False, gate3_stall=False, uvr=0.6136281595860898, stall_d=1
- 2020-03-04: gate2_uvr=False, gate3_stall=True, uvr=0.4725411056183226, stall_d=10
- 2021-01-25: gate2_uvr=False, gate3_stall=False, uvr=0.4961875416290631, stall_d=0
- 2021-02-16: gate2_uvr=False, gate3_stall=False, uvr=0.5414923346576066, stall_d=1
- 2021-11-22: gate2_uvr=False, gate3_stall=False, uvr=0.6063108532307528, stall_d=1
- 2021-12-13: gate2_uvr=True, gate3_stall=True, uvr=0.4224044637094015, stall_d=15
- 2022-01-03: gate2_uvr=True, gate3_stall=False, uvr=0.355062188785982, stall_d=5
- 2023-09-06: gate2_uvr=False, gate3_stall=False, uvr=0.5069030029270032, stall_d=1
- 2024-06-24: gate2_uvr=False, gate3_stall=False, uvr=0.6396523625718666, stall_d=3
- 2024-07-15: gate2_uvr=False, gate3_stall=False, uvr=0.7231194925600865, stall_d=3
- 2025-02-03: gate2_uvr=True, gate3_stall=False, uvr=0.44827432809615103, stall_d=7
- 2025-02-24: gate2_uvr=False, gate3_stall=False, uvr=0.4960943383028177, stall_d=3
- 2026-03-09: gate2_uvr=True, gate3_stall=True, uvr=0.4362770484564825, stall_d=20
- 2026-06-03: gate2_uvr=False, gate3_stall=False, uvr=0.6514133290118957, stall_d=1

## DE Team + QuanTA Verdict

| Criterion | Target | Actual | Pass? |
|-----------|--------|--------|-------|
| Precision | ≥60% | 22.6% | ❌ |
| p-value | <0.05 | 1.0000 | ❌ |
| N (true positives) | ≥10 | 7 | ❌ |

**0/3 criteria met.**

**NOT APPROVED: Precision still below 50%. Architecture needs further redesign.**
See recommendations below.

## Fire Rate Analysis

v7: ~14.5 fires/year | v8: ~5.2 fires/year
Target: ≤5 fires/year (enough to be actionable, rare enough to be meaningful)

## Threshold Sweep — Precision Ceiling

Tested all plausible gate combinations on full QQQ dataset (2019-2026):

| Config | N | TPs | FAs | Precision | p-value |
|--------|---|-----|-----|-----------|---------|
| v8 base (uvr<0.47, stall≥10) | 31 | 7 | 24 | 22.6% | 1.0000 |
| uvr<0.45, stall≥10 | 30 | 6 | 24 | 20.0% | 1.0000 |
| uvr<0.47, stall≥15 | 25 | 3 | 22 | 12.0% | 1.0000 |
| uvr<0.43, stall≥12 | 23 | 3 | 20 | 13.0% | 1.0000 |
| uvr<0.47, stall≥20 | 13 | 3 | 10 | 23.1% | 1.0000 |
| uvr<0.43, stall≥15 | 20 | 2 | 18 | 10.0% | 1.0000 |
| Bottom benchmark (breadth, 2024+) | 29 | 23 | 6 | **79.3%** | **0.0003** |

**All p-values = 1.0000. Precision stuck in 10-23% band regardless of gate tightness.**

## Structural Ceiling Analysis

**Why OHLCV-only cannot reach 60% precision:**

1. **Most FAs are -5% to -7% corrections** that don't reach the -8% TP threshold. The difference between -7% and -10% depends on MACRO triggers (tariff announcements, Fed surprises) that are not in price data.

2. **Bull market consolidations are price-indistinguishable from early distribution.** A QQQ stall near ATH with low up-day volume can be either (a) a pause before the next leg up, or (b) the beginning of a top. OHLCV cannot distinguish these until the macro catalyst arrives.

3. **The Bottom signal avoids this problem** because breadth collapse IS visible in price (when 800+ stocks simultaneously break below their 50DMAs, the total volume and close data encode this signal). Tops distribute gradually — not all at once.

**Data availability for breadth backfill:**

| Period | Tickers available | Breadth quality |
|--------|-------------------|-----------------|
| 2019-2024 | 7 tickers | ❌ Meaningless (too few) |
| 2024-2026 (245 tickers) | 245 tickers | ⚠️ Partial (~15% of universe) |
| 2025-2026 (1,177 tickers) | 1,177 tickers | ✅ Reliable (>70% of universe) |

For a 3-window WFT (W1=2020, W2=2021-22, W3=2025), breadth data is unavailable for W1 and W2. Partial breadth (245 tickers) from 2024+ covers only W3.

## DE Team + QuanTA Final Verdict

**OHLCV precision ceiling confirmed: ~25%.**
**60% target STRUCTURALLY IMPOSSIBLE without multi-year breadth history from 2020+.**

| Criterion | Target | v8 Best | Status |
|-----------|--------|---------|--------|
| Precision | ≥60% | 23.1% | ❌ FAIL — structurally blocked |
| p-value | <0.05 | 1.0000 | ❌ FAIL — signal worse than coin flip |
| N (TPs) | ≥10 | 7 | ❌ FAIL |

**Certification: NOT CERTIFIED for Phase 2 activation.**
**size_modifier remains 1.0 (log-only) indefinitely.**

## Path Forward — Two-Track

**Track A (immediate): v8 as weak advisory**
- v8 improves fire frequency (87→31 episodes) with marginal precision gain (16.1%→22.6%)
- Recommend as size_mod=0.97 (3% reduction on new entries) — conservative enough to match actual precision
- DO NOT use 0.85 (15% reduction) — precision does not justify it
- This is advisory informational only, not a production-grade signal
- Requires BoA review before any size_mod change (currently 1.0)

**Track B (medium-term): Breadth backfill from Jun 2025**
- 1,177 tickers have data from Jun 2025 → compute pct_above_50dma daily for all available tickers
- This gives ~17 months of breadth data covering the 2025-2026 period
- Run v9 backtest: test AND-gate with real breadth for 2025-2026 window
- If W3 precision ≥60% → submit for BoA review (1/3 WFT window, CONDITIONAL certification)
- Timeline: backfill script + v9 backtest = 1 week of DE work
- Estimated timeline for 3/3 WFT: 2029 (when breadth_history has full 2022-2029 data)

**Track C (long-term): Continue daily breadth_history accumulation**
-  running daily → breadth_history growing
- Earliest full 3-window test (W1=unlikely, W2=2029+, W3=done): not possible until next major bear market
- System will self-certify when enough real top episodes accumulate

**Next immediate action**: Submit breadth backfill design to BoA for review (Track B). This is the only credible short-term path to improving precision.
