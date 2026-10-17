"""
foresight_constants.py — Single source of truth for FORESIGHT thresholds.

All three scripts (state_tracker, episode_analyzer, bottom_analyzer) import from here.
Any calibration change must be made ONCE in this file only.
"""

CAUTION_THRESHOLD  = 0.45   # warn >= this triggers CAUTION zone
RECOVERY_THRESHOLD = 0.40   # warn < this after CAUTION = genuine recovery
GAP_TOLERANCE      = 1      # 1-day gap allowed inside a CAUTION episode


def is_caution_raw(rec: dict) -> bool:
    """True when the record is in the CAUTION zone (ma20d < 0 AND warn >= threshold)."""
    return rec["ma20d"] < 0 and rec["warn"] >= CAUTION_THRESHOLD
