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
RECOVERY_THRESHOLD = 0.40   # warn < this after CAUTION = genuine recovery
GAP_TOLERANCE      = 1      # 1-day gap allowed inside a CAUTION episode


def is_caution_raw(rec: dict) -> bool:
    """True when the record is in the CAUTION zone (ma20d < 0 AND warn >= threshold)."""
    return rec["ma20d"] < 0 and rec["warn"] >= CAUTION_THRESHOLD
