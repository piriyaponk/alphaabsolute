"""
foresight_constants.py — Single source of truth for FORESIGHT thresholds.

All three scripts (state_tracker, episode_analyzer, bottom_analyzer) import from here.
Any calibration change must be made ONCE in this file only.
"""

CAUTION_THRESHOLD  = 0.50   # warn >= this triggers CAUTION zone
# Raised 0.45→0.50 (DA-quant 2026-10-17): threshold 0.45 fired 31.6% of all days — too sticky.
# Bull-market CAUTION days at 0.45–0.50 had ABOVE-average fwd2w (+1.137%) → size reduction was return drag.
# At 0.50: fire rate 20.0%, preserves genuine HIGH-severity episodes (warn≥0.55 = 90% pos, N=10).
# HYPOTHESIS — re-evaluate when N_CAUTION_EPISODES_AT_0.50 >= 20.
CAUTION_SCORE_FLOOR = 0.45  # warn normalizer floor for caution_score computation (kept at 0.45 so
                             # score starts near 0 when just entering CAUTION, not negative)
RECOVERY_THRESHOLD = 0.40   # warn < this after CAUTION = genuine recovery
GAP_TOLERANCE      = 1      # 1-day gap allowed inside a CAUTION episode

# Entry quality thresholds (DA-quant 2026-10-17, N=29 Day-1 entries)
# WAIT:   BOTH qqq_dist_200dma <= 5% AND pct_above_50dma <= 35%  (N=39, 51.3% pos, +1.02%)
# HIGH:   at least one bad OR pma50 35-50%: single-condition bad (qqq only=85.7%, pct50 only=77.8% pos)
# NORMAL: pct_above_50dma > 50% AND qqq_dist > 5%
# AND logic (not OR) — Round 7 2026-10-17: OR over-fired WAIT on single-bad cases with 77-85% pos
# HYPOTHESIS — recalibrate at N>=25 new observations after next correction cycle
ENTRY_QUALITY_QQQ_DIST_MIN   = 5.0   # qqq must be >5% above 200DMA; ≤5% = WAIT
ENTRY_QUALITY_PCT50_LOW      = 35.0  # pct_above_50dma floor: ≤35% = WAIT
ENTRY_QUALITY_PCT50_HIGH     = 50.0  # pct_above_50dma ceiling: >50% = NORMAL (not HIGH)

# Caution tier: STANDARD (warn 0.50-0.55, 65.5% pos) vs HIGH (warn>=0.56, 78.8% pos)
# QuanTA Round 7 2026-10-17: clear inflection at 0.56 (N=33 HIGH days).
# H-NEW-01: HIGH tier may warrant different size_modifier — activate at N>=50 HIGH days.
# HYPOTHESIS — recalibrate at N>=30 CAUTION days.
CAUTION_TIER_HIGH_THRESHOLD  = 0.56


def is_caution_raw(rec: dict) -> bool:
    """True when the record is in the CAUTION zone (ma20d < 0 AND warn >= threshold)."""
    return rec["ma20d"] < 0 and rec["warn"] >= CAUTION_THRESHOLD
