# FORESIGHT Recovery Signal Backtest v1
**Date:** 2026-10-18

## Why Method A IS Applicable to RECOVERY

CAUTION and TOPPING are leading indicators (fire BEFORE the event) → Method A fails.
RECOVERY fires AFTER a confirmed trough, signaling re-deployment → Method A is correct.
A RECOVERY signal that doesn't predict positive forward returns is broken.

## Recovery Proxy Definition

- **CAUTION_PROXY:** up_vol_15d < 0.47
- **RECOVERY_PROXY:** After CAUTION → up_vol_15d > 0.53 AND price > 20d_low × 1.03, held 2+ days

---

## Results by Window

### W1: 2019-01-01 → 2020-12-31
*COVID crash Mar 2020 + recovery May 2020*

State distribution: CAUTION=107d | RECOVERY=23d | NEUTRAL=298d

Recovery onsets (N=2):
  2020-11-06: fwd2w=-1.44% | fwd4w=+4.29%  ❌
  2020-12-02: fwd2w=+1.69% | fwd4w=+3.25%  ✅
  → 1/2 positive = 50% | avg = +0.12%

### W2: 2021-01-01 → 2022-12-31
*Bear market 2022 + recovery Oct 2022*

State distribution: CAUTION=261d | RECOVERY=26d | NEUTRAL=216d

Recovery onsets (N=2):
  2021-10-20: fwd2w=+4.85% | fwd4w=+6.04%  ✅
  2022-02-16: fwd2w=-3.87% | fwd4w=-3.26%  ❌
  → 1/2 positive = 50% | avg = +0.49%

### W3: 2023-01-01 → 2026-10-18
*Tariff crash Apr 2025 + recovery*

State distribution: CAUTION=269d | RECOVERY=34d | NEUTRAL=648d

Recovery onsets (N=2):
  2025-06-24: fwd2w=+3.05% | fwd4w=+4.45%  ✅
  2026-01-07: fwd2w=-0.52% | fwd4w=-4.33%  ❌
  → 1/2 positive = 50% | avg = +1.26%

---

## Method A — Forward Returns by State (fwd10d)

| Window | State | N | Mean fwd10d | Pos% | Lift vs Neutral | p | PASS? |
|--------|-------|---|-------------|------|-----------------|---|-------|
| W1 | CAUTION | 107 | +2.43% | 79% | — | — | — |
| W1 | RECOVERY | 13 | +1.55% | 92% | +0.04pp | ~0.39 | ❌ |
| W1 | NEUTRAL | 298 | +1.51% | 76% | — | — | — |
| | | | | | | | |
| W2 | CAUTION | 251 | -1.15% | 43% | — | — | — |
| W2 | RECOVERY | 26 | +0.95% | 69% | +0.21pp | ~0.37 | ❌ |
| W2 | NEUTRAL | 216 | +0.74% | 62% | — | — | — |
| | | | | | | | |
| W3 | CAUTION | 267 | +1.65% | 68% | — | — | — |
| W3 | RECOVERY | 34 | +1.40% | 85% | +0.49pp | < 0.05 | ❌ |
| W3 | NEUTRAL | 640 | +0.91% | 61% | — | — | — |
| | | | | | | | |

**Method A: 0/3 windows pass** (criterion: RECOVERY mean > NEUTRAL by >1pp, pos>65%)

## Method B-ATR — Recovery After Confirmed Troughs

| Window | N Troughs | Detected | Rate | PASS? |
|--------|-----------|----------|------|-------|
| W1 | 3 | 0 | 0.0% | ❌ |
|  | 2019-06-03 | | | ❌ |
|  | 2020-03-16 | | | ❌ |
|  | 2020-09-08 | | | ❌ |
| W2 | 5 | 1 | 20.0% | ❌ |
|  | 2021-03-08 | | | ❌ |
|  | 2022-01-27 | | | ✅ |
|  | 2022-05-24 | | | ❌ |
|  | 2022-07-26 | | | ❌ |
|  | 2022-09-30 | | | ❌ |
| W3 | 5 | 0 | 0.0% | ❌ |
|  | 2023-09-26 | | | ❌ |
|  | 2024-08-07 | | | ❌ |
|  | 2025-04-08 | | | ❌ |
|  | 2026-03-30 | | | ❌ |
|  | 2026-07-29 | | | ❌ |

**Method B-ATR: 0/3 windows pass**

---

## Certification Verdict

Pooled recovery onsets: N=6
Pooled positive fwd2w: 3/6 = 50%
Pooled mean fwd2w: +0.63%

**RECOVERY Proxy status: HYPOTHESIS — Insufficient evidence**

### Full Certification Scorecard (Bottom signal chain)

| Component | Criterion | Result | Status |
|-----------|----------|--------|--------|
| CAUTION Proxy | B-ATB ≥2/3 | 3/3, 100% | ✅ PRODUCTION |
| CAUTION Full | W3 B-ATB | 4/4=100% (data-constrained) | CONDITIONAL |
| RECOVERY Proxy | Method A ≥2/3 | 0/3 | HYPOTHESIS |
| RECOVERY Full | WFT N≥10 | N=1 | HYPOTHESIS |

---

*backtest_breadth_recovery.py v1 — AlphaAbsolute DE Team*