---
name: foresight-topping-status
description: "FORESIGHT Topping signal development status, backtest v6 results, C9 wiring, evaluation alignment, activation criteria"
metadata:
  node_type: memory
  type: project
  originSessionId: e8cbc4b7-2cd2-4f8b-bdc6-fffec444f4c7
  modified: 2026-10-18T00:00:00.000Z
---

# FORESIGHT Topping Signal — Status 2026-10-18 (v6 update)

**Status: N=0/10 HYPOTHESIS. Log-only. size_modifier = 1.0 (no effect).**

## Evaluation Standard — Aligned With Bottom Signal

**Criterion:** B-ATH ≥2/3 WFT windows (same institutional standard as Bottom B-ATB ≥2/3)
- **TOP_SIGNAL_WINDOW=20d**: signal must fire within 20 days BEFORE confirmed top
- **TOP_DRAWDOWN=8%**: QQQ must decline ≥8% within TOP_LOOKFWD=40 days
- **WFT windows:** W1=COVID-2020, W2=Bear-2022 (incl. slow 2021 top), W3=Tariff-2025
- **Asymmetry vs Bottom:** TOP_LOOKFWD=40d vs Bottom recovery window=30d after trough. Intentional — tops distribute slowly, bottoms recover faster. Both use B-event criterion for same structural reason: Method A inapplicable to both (bottom signals fire AT troughs showing high fwd return; topping signals fire DURING distribution before decline).
- **Method A structural incompatibility (same as Bottom):** Leading indicators always show positive forward returns during distribution. B-ATH/B-ATB is the ONLY valid criterion for both signal types.

## What Is Wired (post v6 upgrade, 2026-10-18)

State machine: `scripts/pre_compute/foresight_state_tracker.py`
- TOPPING_WATCH: `_n_diverging_raw >= 2 AND _top_score >= 0.40`
- Price gate: QQQ within 8% of 52W high
- Mutual exclusion: CAUTION (bottom) always suppresses topping
- **9 signal slots (C9 added v6):**

C2=0.18, C1=0.16, C3=0.11, C4=0.11, C5=0.07, C6=0.11, C7=0.12, C8=0.06, C9=0.08 (sum=1.00)

**C9 S12 OR S13** (new v6): Non-event slow-top coverage. B-ATH 3/3. Weight=0.08.
- S12 (stalling at highs): no new 10d high while QQQ within 8% of 52W high → B-ATH W2+W3 PASS
- S13 (up-day volume deceleration): recent up-vol avg <80% prior up-vol avg at ATH → B-ATH W1+W2 PASS
- C9 = S12 OR S13: analytical B-ATH W1=77.8%, W2=90.9%, W3=64% → 3/3 PRODUCTION
- Fields in market_health.json: `foresight_topping_s12_stalling`, `foresight_topping_s13_upvol_dec`, `foresight_topping_c9_slow_or_vol`

**C7 COMP>=2 v5**: n_v5_full = s1b+s2b+s3b + partial(s4b-s9) + s10_overext. B-ATH 3/3. Weight=0.12.

**C8 PRECISION**: COMP>=2 v5 AND (s1b OR s2b OR s10). Dist/ext anchor required. B-ATH 3/3. Weight=0.06.

## Backtest v6 Results (2026-10-18)

Engine: `scripts/pre_compute/backtest_breadth_topping_v6.py`
Report: `output/backtest_breadth_topping_v6_261018.md`

| Signal | W1 | W2 | W3 | STATUS |
|--------|----|----|----|----|
| S12 stalling | FAIL 22% | PASS 90.9% | PASS 64% | PROD 2/3 |
| S13 upvol_dec | PASS 77.8% | PASS 90.9% | FAIL 59% | PROD 2/3 |
| S14 flat_advance | FAIL | FAIL | FAIL | ABANDONED |
| **C9 = S12 OR S13** | **PASS 77.8%** | **PASS 90.9%** | **PASS 64%** | **PROD 3/3** |
| COMP>=2 v6 | PASS 100% | PASS 100% | PASS 100% | PROD 3/3 |

Coverage gap CLOSED: C9 covers non-event tops (slow grinding corrections). Event-driven tops (COVID, rate shock) already covered by C7/C8 via S10+S1b. S14 abandoned — fires only 1.4% of days, 0/3 windows.

## Backtest v5 Results (2026-10-18)

- COMP>=2 v5: W1=100%, W2=91%, W3=100% — B-ATH 3/3 (S10 fixed W1 from 78%→100%)
- PRECISION: W1=100%, W2=91%, W3=100% — B-ATH 3/3

## Activation Path (BoA-gated)

Phase 1 (current): size_mod=1.0, log-only
Phase 2 (N>=10 + BoA): size_mod=0.85
Phase 3 (N>=20, >=2 regimes): size_mod=0.75

Revalidation: N>=10 TOPPING_WATCH episodes with QQQ dd>=-8% within 40 days. Est Q2-Q3 2027.
