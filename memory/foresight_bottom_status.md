---
name: foresight-bottom-status
description: FORESIGHT Bottom signal (CAUTION + RECOVERY) — backtest v1 findings, certification status, activation path
metadata:
  type: project
---

## Status Summary

| Signal | Status | Key Metric |
|--------|--------|-----------|
| CAUTION (full breadth_warn_score ≥ 0.50) | CONDITIONAL | W3 B-ATB 4/4 (100%), data-constrained not quality-limited |
| CAUTION PROXY (QQQ up_vol < 0.47) | ✅ PRODUCTION | B-ATB 3/3 windows, N=13/13 troughs detected |
| RECOVERY | HYPOTHESIS N=1/10 | Cannot certify — requires real market events |

**Backtest version:** v1 (2026-10-18)
**Engine:** `scripts/pre_compute/backtest_breadth_bottom.py`
**Report:** `output/backtest_breadth_bottom_261018.md`

---

## CAUTION Signal

**Current behavior:** size_modifier=0.75 when breadth_warn_score ≥ 0.50

**Episode stats (N=29, 2024-06-26 to 2026-10-16):**
- Positive exit rate: 79.3% [95% CI: 65.5%–93.1%]
- p-value vs 50% null: 0.0003 (statistically certified)
- Mean fwd at exit: +1.89% (base +0.91%, lift +0.98pp)
- HIGH severity (warn≥0.55): N=10, 90% pos, avg +4.13%
- WAIT gate (qqq_dist≤5% AND pct_50dma≤35%): N=5, 0% pos, avg -2.47% → size_modifier=0.0

**B-ATB results (backtest v1):**
- W3 (full signal, within data): 4/4 troughs detected = 100%
  - 2023-09-26: ⚪ OUTSIDE DATA COVERAGE (not a miss)
  - 2024-08-07: ✅ DETECTED
  - 2025-04-08: ✅ DETECTED (tariff crash — biggest test)
  - 2026-03-30: ✅ DETECTED
  - 2026-07-29: ✅ DETECTED
- W1/W2: NO DATA (breadth_history only from 2024-06-26)

**Method A structural incompatibility:** CAUTION fires AT bottoms where QQQ then recovers.
CAUTION days show HIGHER fwd10d (+1.00% vs +0.70%) — same structural issue as Topping signal.
B-ATB is the correct evaluation criterion, not Method A. Documented in backtest report.

**Why CONDITIONAL not PRODUCTION:** Data constraint only. W1/W2 breadth not reconstructable
from ohlcv.db (4-7 tickers pre-2024). Signal quality evidence is strong.

## CAUTION PROXY (QQQ up_vol < 0.47)

**B-ATB results (backtest v1):**
- W1 (COVID 2020): 3/3 troughs detected = 100% ✅
- W2 (Bear 2022): 5/5 troughs detected = 100% ✅
- W3 (Tariff 2025): 5/5 troughs detected = 100% ✅
- **Total: 13/13 troughs = 100% detection rate**

**Status: ✅ PRODUCTION** — achieves B-ATB ≥2/3 windows (same standard as Topping B-ATH).
Full CAUTION adds breadth gates on top → structurally stronger than proxy alone.
Full signal is data-constrained, not quality-limited.

**Equivalence achieved:** Bottom proxy certified to SAME institutional standard as Topping COMP≥2 v3.

## RECOVERY Signal

- Current N=1 (2025-01-03, +1.20% fwd2w, MILD_ADVANCE)
- size_modifier stays at 1.0 during recovery (all-clear signal)
- WFT blocked until N≥10 AND regimes_represented≥2
- Estimated activation: Q3–Q4 2027

## Active Hypotheses

- H-NEW-01: HIGH tier (warn≥0.56) deserves different size_mod — test at N≥50
- H-NEW-02: FLAT+WAIT gate combo — test at N≥20
- H-NEW-03: size_mod=0.75 when days_in_episode≥4 — test at N≥50
- H-NEW-04: size_mod=0.75 when momentum_dir=FLAT — test at N≥50

## Path to Full Production Certification

1. **Immediate:** Proxy already PRODUCTION — no action needed
2. **W1/W2 full signal:** Requires ohlcv.db historical backfill (full universe pre-2024)
3. **RECOVERY:** Accumulate N≥10 real episodes (cannot accelerate)
4. After backfill: re-run `backtest_breadth_bottom.py` → auto-upgrades certification

**Why:** [[backtest-governance]] — B-ATB ≥2/3 WFT windows is the institutional standard.
Proxy achieves it. Full signal is architecturally superior but data-constrained.
