"""
foresight_state_tracker.py  —  Persistent FORESIGHT state machine
DE-team build, 2026-10-17.

Purpose: Run daily AFTER market_regime.py. Reads foresight fields from
market_health.json, updates foresight_state.json with the latest state,
episode tracking, and size modifier for the day.

Design decision (from v10 analysis):
  EXIT_A_NAIVE is the best exit rule on pure return+sharpe metrics.
  EXIT_C (warn<0.40) produces fewer whipsaws but at -3.44pp cost.

  For production: use EXIT_A_NAIVE (simple, best metrics) but enforce a
  1-DAY CONFIRMATION BUFFER — if size_modifier toggles, wait 1 day before
  acting on the new value. This eliminates single-day whipsaw without
  sacrificing return.

This script:
  1. Reads market_health.json (output of market_regime.py)
  2. Reads previous foresight_state.json (if exists)
  3. Applies state machine with 1-day confirmation buffer
  4. Writes foresight_state.json with current state
  5. Prints Telegram-ready status line

Output: data/regime/foresight_state.json
  {
    "date": "YYYY-MM-DD",
    "state": "NORMAL | CAUTION | CAUTION_CONFIRM",
    "size_modifier": 1.0 | 0.75,
    "pending_modifier": 0.75,    // modifier waiting for confirmation
    "pending_since": "YYYY-MM-DD",
    "episode_id": 3,
    "episode_start": "YYYY-MM-DD",
    "days_in_episode": 3,
    "warn_peak": 0.650,
    "correction_depth_pct": -4.4,
    "foresight_caution_raw": true,  // raw signal from market_health.json
    "note": "CAUTION confirmed day 3/10 | size=0.75"
  }
"""

import json, datetime
from pathlib import Path
from foresight_constants import (
    RECOVERY_THRESHOLD, CAUTION_THRESHOLD, CAUTION_SCORE_FLOOR,
    CAUTION_TIER_HIGH_THRESHOLD,
)

BASE_DIR    = Path(__file__).resolve().parents[2]
MH_PATH     = BASE_DIR / "data" / "regime" / "market_health.json"
FS_PATH     = BASE_DIR / "data" / "regime" / "foresight_state.json"
RECOV_LOG   = BASE_DIR / "data" / "regime" / "foresight_recovery_log.json"


def _append_recovery_log(today, warn_raw, ep_id, ep_start, ep_days,
                          warn_peak, correction_depth, recov_count, mh):
    """Append one confirmed RECOVERY event to the append-only log file."""
    log = []
    if RECOV_LOG.exists():
        try:
            log = json.loads(RECOV_LOG.read_text(encoding="utf-8"))
        except Exception:
            log = []

    # Deduplicate: don't append if today already logged
    if any(e.get("recovery_date") == today for e in log):
        return

    entry = {
        "recovery_date":       today,
        "recovery_n":          recov_count,
        "warn_at_recovery":    round(warn_raw, 4),
        "episode_id":          ep_id,
        "episode_start":       ep_start,
        "episode_duration":    ep_days,
        "warn_peak":           round(warn_peak, 4),
        "correction_depth_pct": round(correction_depth, 2),
        "regime_at_recovery":  mh.get("regime", ""),
        "qqq_dist_200dma":     mh.get("foresight_qqq_dist_200dma", None),
        "pct_above_50dma":     mh.get("pct_above_50dma", None),
        "logged_at":           datetime.datetime.now().isoformat(),
    }
    log.append(entry)
    RECOV_LOG.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write: write to .tmp then os.replace — prevents corrupt JSON on crash (Windows/OneDrive)
    tmp = RECOV_LOG.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(log, indent=2), encoding="utf-8")
    import os as _os
    for _attempt in range(2):
        try:
            _os.replace(str(tmp), str(RECOV_LOG))
            break
        except PermissionError:
            import time as _time
            _time.sleep(1)
    print(f"  [recovery_log] Appended event #{recov_count} → {RECOV_LOG.name} ({len(log)} total)")


def run(dry_run=False):
    today = datetime.date.today().isoformat()
    print("[foresight_state_tracker] Updating FORESIGHT state...")

    # 1. Read current market_health.json
    try:
        mh = json.loads(MH_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  [ERROR] Cannot read market_health.json: {e}")
        return

    raw_caution    = bool(mh.get("foresight_caution", False))
    raw_modifier   = float(mh.get("foresight_size_modifier", 1.0))
    days_below     = int(mh.get("foresight_days_below_ma20", 0))
    entry_quality  = mh.get("foresight_caution_entry_quality", "NORMAL")
    qqq_dist_200dma = mh.get("foresight_qqq_dist_200dma", None)
    mh_date        = mh.get("date", today)

    # Staleness guard: if market_health.json is from a prior day, abort to prevent state corruption
    if mh_date != today:
        print(f"  [WARN] market_health.json is stale ({mh_date} != {today}) — skipping state update")
        return

    # Read warn directly from first-class float field (Issue 9 fix: eliminates string parse fragility)
    warn_raw = mh.get("foresight_warn")  # float or None (None = market_health.json predates fix)
    if warn_raw is None:
        # Backward-compat fallback: parse from foresight_note for old market_health.json files
        note = mh.get("foresight_note", "")
        if "WARN=" in note:
            try:
                warn_raw = float(note.split("WARN=")[1].split()[0])
            except Exception:
                print("  [WARN] WARN= parse failed in foresight_note — warn_raw set to None")
    # warn_safe is always a float (0.0 when parse fails) — used in score/note where None is unsafe
    warn_safe = warn_raw if warn_raw is not None else 0.0

    # 2. Read previous state (if exists)
    prev = {}
    if FS_PATH.exists():
        try:
            prev = json.loads(FS_PATH.read_text(encoding="utf-8"))
        except Exception:
            prev = {}

    # Idempotency guard: MAX_RETRIES=2 means runner can call this 3x in one run.
    # Without this guard, days_in_episode inflates once per call (confirmed: days=9, days_below=3).
    if prev.get("date") == today:
        print("  [skip] already ran today — returning existing state")
        return prev

    prev_state        = prev.get("state", "NORMAL")
    prev_modifier     = prev.get("size_modifier", 1.0)
    prev_ep_id        = prev.get("episode_id", 0)
    prev_ep_start     = prev.get("episode_start", "")
    prev_days_ep      = prev.get("days_in_episode", 0)
    prev_warn_pk      = prev.get("warn_peak", 0.0)
    pending_mod       = prev.get("pending_modifier", None)
    pending_since     = prev.get("pending_since", None)
    prev_recov_count  = prev.get("recovery_count", 0)
    prev_last_recov   = prev.get("last_recovery_date", "")

    # 3. State machine with 1-day confirmation buffer
    state = prev_state
    size_modifier = prev_modifier
    new_pending = None
    new_pending_since = None
    recovery_event = False       # True when a new RECOVERY is confirmed this day
    recov_count  = prev_recov_count
    last_recov   = prev_last_recov
    _watch_days  = 0             # populated inside RECOVERY_WATCH branch; init here to avoid NameError

    # Determine what the raw signal says
    raw_state = "CAUTION" if raw_caution else "NORMAL"

    if prev_state == "NORMAL":
        if raw_state == "CAUTION":
            if pending_mod == 0.75 and pending_since:
                # Already pending for 1 day → confirm CAUTION
                state = "CAUTION"
                size_modifier = 0.75
                new_pending = None
                new_pending_since = None
            elif days_below > 1 and (not prev or "state" not in prev):
                # First-run bootstrap: correction already underway (>1 day) → skip confirm
                state = "CAUTION"
                size_modifier = 0.75
                new_pending = None
                new_pending_since = None
            else:
                # First day of raw caution → enter pending
                state = "CAUTION_CONFIRM"
                size_modifier = 1.0  # still 1.0 until confirmed
                new_pending = 0.75
                new_pending_since = today

    elif prev_state == "CAUTION_CONFIRM":
        if raw_state == "CAUTION":
            # Signal persisted → confirm CAUTION
            state = "CAUTION"
            size_modifier = 0.75
            new_pending = None
            new_pending_since = None
        else:
            # Signal disappeared before confirmation (1-day false signal)
            state = "NORMAL"
            size_modifier = 1.0
            new_pending = None
            new_pending_since = None

    elif prev_state == "CAUTION":
        if raw_state == "NORMAL":
            if pending_mod == 1.0 and pending_since:
                # Already pending for 1 day → confirm exit
                if warn_raw is not None and warn_raw < RECOVERY_THRESHOLD:
                    # Breadth recovered clearly below 0.40 → RECOVERY_WATCH
                    state = "RECOVERY_WATCH"
                    size_modifier = 0.75  # stay cautious during 1-day watch
                else:
                    # Ambiguous zone (0.40–0.45) or parse failure → return to NORMAL directly
                    state = "NORMAL"
                    size_modifier = 1.0
                new_pending = None
                new_pending_since = None
            else:
                # First day of exit signal → pending exit (stay at 0.75)
                state = "CAUTION"  # don't exit yet
                size_modifier = 0.75
                new_pending = 1.0
                new_pending_since = today
        else:
            # Still in CAUTION — clear any pending exit
            state = "CAUTION"
            size_modifier = 0.75
            new_pending = None
            new_pending_since = None

    elif prev_state == "RECOVERY_WATCH":
        _watch_days = prev.get("recovery_watch_days", 0) + 1
        if raw_caution:
            # Warn jumped back ≥ threshold — false recovery, re-enter CAUTION
            state = "CAUTION"
            size_modifier = 0.75
            new_pending = None
            new_pending_since = None
        elif warn_raw is None:
            # Parse failure — stay in RECOVERY_WATCH, do not confirm; escape after 5 days
            if _watch_days >= 5:
                state = "NORMAL"
                size_modifier = 1.0
                print(f"  [WARN] RECOVERY_WATCH exceeded 5 days with warn_raw=None — forcing NORMAL")
            else:
                state = "RECOVERY_WATCH"
                size_modifier = 0.75
                print("  [WARN] warn_raw=None in RECOVERY_WATCH — staying RECOVERY_WATCH (parse failure)")
        elif warn_raw < RECOVERY_THRESHOLD:
            # Confirmed: warn stayed below 0.40 → genuine breadth recovery
            state = "NORMAL"
            size_modifier = 1.0
            recovery_event = True
            recov_count  = prev_recov_count + 1
            last_recov   = today
        else:
            # warn is 0.40–CAUTION_THRESHOLD, ambiguous — resolve to NORMAL anyway
            state = "NORMAL"
            size_modifier = 1.0

    # 4. Episode tracking
    ep_id    = prev_ep_id
    ep_start = prev_ep_start
    days_ep  = prev_days_ep
    warn_pk  = prev_warn_pk

    if state in ("CAUTION", "CAUTION_CONFIRM"):
        if prev_state == "NORMAL" or prev_ep_id == 0:
            ep_id    = prev_ep_id + 1
            ep_start = today
            days_ep  = 1
            warn_pk  = warn_safe  # warn_safe is always float, never None
        else:
            days_ep  = prev_days_ep + 1
            warn_pk  = max(prev_warn_pk, warn_safe)
    elif state == "RECOVERY_WATCH":
        # Episode counter continues (RECOVERY_WATCH is day after CAUTION)
        days_ep = prev_days_ep + 1
    elif state == "NORMAL" and prev_state not in ("NORMAL",):
        # Episode just ended — keep id/start for record, reset counters next clear day
        pass
    elif state == "NORMAL" and prev_state == "NORMAL":
        ep_id    = 0
        ep_start = ""
        days_ep  = 0
        warn_pk  = 0.0

    # 5. Build note
    note_parts = [f"state={state}"]
    if state == "CAUTION":
        note_parts.append(f"day {days_ep}/10 | warn={warn_safe:.3f} | size=0.75")
    elif state == "CAUTION_CONFIRM":
        note_parts.append(f"PENDING — confirming tomorrow | raw_caution=True")
    elif state == "RECOVERY_WATCH":
        note_parts.append(f"RECOVERY_WATCH — confirming breadth recovery | warn={warn_safe:.3f}")
    elif recovery_event:
        note_parts.append(f"RECOVERY confirmed | size=1.00 | N={recov_count}")
    elif state == "NORMAL" and new_pending is None and prev_state == "CAUTION":
        note_parts.append("EXIT confirmed (ambiguous zone) | size=1.00")
    else:
        note_parts.append(f"size=1.00")

    # Issue 8 fix: use foresight_dd6m (6M drawdown, -10% to -40%) not MA20_DIST (-1% to -5%)
    # This makes depth_score contribute meaningfully to caution_score
    correction_depth = mh.get("foresight_dd6m")
    if correction_depth is None:
        # Backward-compat fallback: parse DD6M from note for old market_health.json
        try:
            note_str = mh.get("foresight_note", "")
            correction_depth = float(note_str.split("DD6M=")[1].split("%")[0]) if "DD6M=" in note_str else 0.0
        except (ValueError, IndexError):
            correction_depth = 0.0

    # Caution tier: STANDARD (warn 0.50-0.55, 65.5% pos) vs HIGH (warn>=0.56, 78.8% pos)
    # Threshold from foresight_constants.CAUTION_TIER_HIGH_THRESHOLD (single source of truth)
    caution_tier = (
        "HIGH" if state in ("CAUTION", "CAUTION_CONFIRM") and warn_safe >= CAUTION_TIER_HIGH_THRESHOLD
        else "STANDARD"
    )

    # WAIT entry quality suppresses all entries (Day-1 WAIT: 0% pos, avg=-2.47%, N=5)
    # Override size_modifier to 0.0 — downstream consumers reading ONLY size_modifier get correct signal
    if entry_quality == "WAIT" and state in ("CAUTION", "CAUTION_CONFIRM"):
        size_modifier = 0.0

    # Caution score: 0-100 composite severity (warn + days + correction depth)
    # 0 = NORMAL, 100 = extreme caution conditions
    # Components: warn weight 50%, days_in_episode weight 30%, depth weight 20%
    caution_score = 0
    if state in ("CAUTION", "CAUTION_CONFIRM"):
        warn_score  = min(100, max(0, (warn_safe - CAUTION_SCORE_FLOOR) / (0.85 - CAUTION_SCORE_FLOOR) * 100)) * 0.50
        days_score  = min(100, days_ep / 10 * 100) * 0.30
        depth_score = min(100, abs(correction_depth) / 20 * 100) * 0.20
        caution_score = round(warn_score + days_score + depth_score, 1)

    # Direction signal + market call (evidence-based daily directional view)
    # Source: foresight_episodes.json aggregate (N=24, calibrated 2026-10-18)
    # HIGH tier (warn>=0.56): 78.8% pos | warn>=0.60 bucket: 87.5% pos
    # STANDARD tier (warn<0.56): 65.5% pos | Day-1 WAIT: 0% pos
    if state == "NORMAL" and not recovery_event:
        direction_signal = "MARKET_OK"
        market_call = "Normal conditions. Full size deployment eligible."
    elif state == "RECOVERY_WATCH":
        direction_signal = "RECOVERY_WATCH"
        market_call = f"Breadth recovering. CAUTION exit pending 1-day confirmation. warn={warn_safe:.3f}"
    elif recovery_event:
        direction_signal = "RECOVERY_CONFIRMED"
        market_call = f"Recovery confirmed (N={recov_count}). Resume full size."
    elif entry_quality == "WAIT" and state in ("CAUTION", "CAUTION_CONFIRM"):
        direction_signal = "NO_ENTRY"
        market_call = (f"CAUTION Day 1 WAIT pattern (0% positive, N=5). "
                       f"No new entries today. warn={warn_safe:.3f}")
    elif state in ("CAUTION", "CAUTION_CONFIRM"):
        if caution_tier == "HIGH":
            pos_pct = 87.5 if warn_safe >= 0.60 else 78.8
            direction_signal = "UP_BIAS"
            market_call = (f"CAUTION Day {days_ep} -- warn={warn_safe:.3f} | HIGH severity. "
                           f"Historically {pos_pct:.0f}% positive exit (N=24 episodes). "
                           f"Size 75%. Watch for recovery (warn<0.45).")
        else:
            direction_signal = "NEUTRAL"
            market_call = (f"CAUTION Day {days_ep} -- warn={warn_safe:.3f} | STANDARD severity. "
                           f"65.5% positive exit historically. "
                           f"Monitor for escalation (warn>=0.56 = HIGH). Size 75%.")
    else:
        direction_signal = "MARKET_OK"
        market_call = "Normal. Full size eligible."

    # Episode analog: tier + duration context from aggregate
    if caution_tier == "HIGH" and state in ("CAUTION", "CAUTION_CONFIRM"):
        episode_analog = (f"HIGH tier | warn_peak~{warn_pk:.3f} | "
                          f"3-7d=100% pos | 8d+=100% pos | avg exit +3.85%")
    elif state in ("CAUTION", "CAUTION_CONFIRM"):
        episode_analog = (f"STANDARD tier | warn_peak~{warn_pk:.3f} | "
                          f"65.5% pos | avg exit +2.28%")
    else:
        episode_analog = ""

    # ── Topping divergence state machine ─────────────────────────────────────
    # Fires ONLY when QQQ near highs + breadth weakening. CAUTION has priority.
    # HYPOTHESIS — N=0 topping episodes validated. Log-only (size_modifier=1.0) until N>=10.
    _top_state  = prev.get("topping_state", "NEUTRAL")
    _top_days   = prev.get("topping_state_days", 0)
    _top_peak_upvol  = prev.get("topping_peak_upvol", None)
    _top_peak_brd50  = prev.get("topping_peak_breadth_50", None)
    _top_ep_start    = prev.get("topping_episode_start", None)
    _top_n           = prev.get("topping_n_episodes", 0)

    # Extract signals from market_health
    _qqq_52w_dist = mh.get("qqq_dd_52w") or mh.get("foresight_dd6m", 0)
    _upvol_raw    = mh.get("up_volume_ratio_15d") or 0.5
    _topping_p    = mh.get("foresight_topping_p")  # P(2W positive) from timing table
    _brd_n_sample = mh.get("breadth_n_sample") or 0

    # Price gate: QQQ must be near highs for topping signal to be relevant
    _price_at_highs = _qqq_52w_dist is not None and _qqq_52w_dist >= -8.0

    # Mutual exclusion: bottom CAUTION always wins
    _bottom_active = state in ("CAUTION", "CAUTION_CONFIRM", "RECOVERY_WATCH")

    if _bottom_active or not _price_at_highs:
        # Topping suppressed — reset to NEUTRAL
        new_top_state   = "NEUTRAL"
        new_top_days    = 0
        _top_suppressed = _bottom_active  # True when suppressed by CAUTION; False when price not at highs
        new_top_ep_start = None
        _top_n_diverging = 0
        _top_score       = 0.0
        _top_note        = ("NEUTRAL: bottom CAUTION active — topping suppressed" if _bottom_active
                            else f"NEUTRAL: QQQ {_qqq_52w_dist:+.1f}% from 52W high — below price gate (-8%)")
    else:
        _top_suppressed = False
        # ── Divergence signal scoring ─────────────────────────────────────────
        # C2 (volume): always available — up_volume_ratio_15d
        # C1 (breadth_50 decline from peak): gated on breadth_n_sample >= 100
        # C3 (net NH/NL 52W): gated on breadth_n_sample >= 500
        # C4 (net advance/decline): gated on breadth_n_sample >= 100
        # C5 (net NH/NL 4W): gated on breadth_n_sample >= 100
        # Weights are HYPOTHESIS — to be calibrated by backtest at N>=10 confirmed episodes
        _c2_vol = 0.0
        if _upvol_raw < 0.46:
            _c2_vol = 1.0
        elif _upvol_raw < 0.52:
            _c2_vol = 0.6
        elif _upvol_raw < 0.55:
            _c2_vol = 0.2

        # C1 — breadth50 decline from episode peak
        _c1_brd = 0.0
        if _brd_n_sample >= 100 and _top_peak_brd50 is not None:
            _brd50_now = mh.get("pct_above_50dma") or 0
            _brd_drop = _top_peak_brd50 - _brd50_now
            if _brd_drop >= 12:
                _c1_brd = 1.0
            elif _brd_drop >= 8:
                _c1_brd = 0.6

        # C3 — net 52W new highs minus new lows (full universe signal)
        _c3_nhnl52 = 0.0
        if _brd_n_sample >= 500:
            _net52 = mh.get("net_nh_nl_52w_pct")
            if _net52 is not None:
                if _net52 < -5.0:   _c3_nhnl52 = 1.0
                elif _net52 < -2.0: _c3_nhnl52 = 0.6
                elif _net52 < 0.0:  _c3_nhnl52 = 0.2

        # C4 — net advance/decline percentage
        _c4_adv = 0.0
        if _brd_n_sample >= 100:
            _net_adv = mh.get("net_advance_pct")
            if _net_adv is not None:
                if _net_adv < -15.0:  _c4_adv = 1.0
                elif _net_adv < -8.0: _c4_adv = 0.6
                elif _net_adv < -3.0: _c4_adv = 0.2

        # C5 — net 4W new highs minus new lows (faster signal)
        _c5_nhnl4w = 0.0
        if _brd_n_sample >= 100:
            _net4w = mh.get("net_nh_nl_4w_pct")
            if _net4w is not None:
                if _net4w < -10.0:  _c5_nhnl4w = 1.0
                elif _net4w < -5.0: _c5_nhnl4w = 0.6
                elif _net4w < -2.0: _c5_nhnl4w = 0.2

        # C6 — QQQ-native composite (always available, no breadth dependency)
        # Based on backtest v2 HYPOTHESIS signals: S1b dist≥5, S2b uvol<0.47, S3b r10<-0.5%
        # Backtest findings (2026-10-18, W3 only): S1b=90% detect, S2b=64%, S3b=70% — all HYPOTHESIS
        # Weights within C6: equal thirds. C6 fires at 0.6+ when ≥2 sub-signals active.
        _dist_days   = mh.get("distribution_days") or 0
        _roc_10d     = mh.get("qqq_roc_10d")       # may be None if market_regime not updated yet
        _s1b = 1.0 if _dist_days >= 5 else 0.0
        _s2b = 1.0 if _upvol_raw < 0.47 else 0.0
        _s3b = 1.0 if (_roc_10d is not None and _roc_10d < -0.5) else 0.0
        _c6_native_raw = (_s1b + _s2b + _s3b) / 3.0
        # Only contribute when ≥2 of 3 sub-signals fire (matches COMP≥2 med backtest)
        _c6_qqq = _c6_native_raw if (_s1b + _s2b + _s3b) >= 2 else 0.0

        # C7 — COMP≥2 v5 composite (upgraded from v3, backtest v5 2026-10-18)
        # v5 adds S10 (overextension >15% above MA200) which fixed W1 COVID gap (78%→100% B-ATH)
        # n_v5_full = s1b+s2b+s3b + s4b+s5+s6+s7+s8+s9 (v3 partial) + s10
        _comp2v3_partial = mh.get("foresight_topping_comp2v3_partial") or 0
        _s10_overext     = int(mh.get("foresight_topping_s10_overext") or 0)
        _n_v3_full       = int(_s1b + _s2b + _s3b) + int(_comp2v3_partial)
        _n_v5_full       = _n_v3_full + _s10_overext
        _c7_comp2v5      = 1.0 if _n_v5_full >= 2 else 0.0

        # C8 — PRECISION composite (NEW v5: COMP≥2 v5 AND (S1b OR S2b OR S10))
        # Requires a distribution or overextension anchor — reduces false alarms vs raw COMP≥2
        # Backtest v5: W1=100%, W2=91%, W3=100% — B-ATH 3/3.
        _c8_anchor  = bool(_s1b or _s2b or _s10_overext)
        _c8_prec    = 1.0 if (_n_v5_full >= 2 and _c8_anchor) else 0.0

        # C9 — SLOW_TOP / non-event top composite (NEW v6: S12 OR S13)
        # S12: Stalling at highs — no new 10-day high while within 8% of 52W high.
        #      B-ATH: W1=FAIL(22%), W2=PASS(90.9%), W3=PASS(64%) → PROD 2/3
        # S13: Up-day volume deceleration at ATH — recent up-vol < prior up-vol × 0.80.
        #      B-ATH: W1=PASS(77.8%), W2=PASS(90.9%), W3=FAIL(59%) → PROD 2/3
        # C9 = S12 OR S13: B-ATH 3/3 (W1 covered by S13, W3 covered by S12, W2 by both)
        # Covers non-event tops (slow grinding corrections) missed by S1b-S11.
        # ALIGNMENT NOTE: Same B-ATH ≥2/3 WFT windows standard as all other Topping signals.
        #   TOP_DRAWDOWN=8%, TOP_LOOKFWD=40d, TOP_SIGNAL_WINDOW=20d (detection within 20d before top).
        #   Aligns with Bottom B-ATB standard: TOP_LOOKFWD=40d vs BOTTOM_LOOKFWD=30d after trough.
        _s12_stalling  = int(mh.get("foresight_topping_s12_stalling") or 0)
        _s13_upvol_dec = int(mh.get("foresight_topping_s13_upvol_dec") or 0)
        _c9_slow_or_vol = float(mh.get("foresight_topping_c9_slow_or_vol") or 0)

        # Build available signals list and score
        # Weights v6 (C9 added): C2=0.18, C1=0.16, C3=0.11, C4=0.11, C5=0.07, C6=0.11, C7=0.12, C8=0.06, C9=0.08
        # Sum = 1.00. Re-normalized from v5 (C9 weight drawn from C2/C1/C7).
        # Weights HYPOTHESIS — calibrated at N≥10 confirmed topping episodes via BoA review
        _signal_slots = [
            (_c2_vol,       0.18, True),          # C2: up-vol ratio (always available)
            (_c1_brd,       0.16, _brd_n_sample >= 100),
            (_c3_nhnl52,    0.11, _brd_n_sample >= 500),
            (_c4_adv,       0.11, _brd_n_sample >= 100),
            (_c5_nhnl4w,    0.07, _brd_n_sample >= 100),
            (_c6_qqq,       0.11, True),          # C6: QQQ-native (3-signal composite)
            (_c7_comp2v5,   0.12, True),          # C7: COMP≥2 v5 (11-signal, B-ATH 3/3, W1=100%)
            (_c8_prec,      0.06, True),          # C8: PRECISION (v5 + dist/ext anchor, B-ATH 3/3)
            (_c9_slow_or_vol, 0.08, True),        # C9: S12 OR S13 (non-event slow tops, B-ATH 3/3)
        ]
        _avail_signals = [(v, w) for v, w, avail in _signal_slots if avail]
        _n_available   = len(_avail_signals)
        _total_weight  = sum(w for _, w in _avail_signals)
        if _total_weight > 0:
            _top_score_raw = sum(v * w for v, w in _avail_signals) / _total_weight
        else:
            _top_score_raw = 0.0
        _top_score       = round(_top_score_raw, 3)
        _n_diverging_raw = sum(1 for v, _ in _avail_signals if v >= 0.5)

        # State transitions: require ≥2 signals diverging AND score ≥ 0.40
        if _n_diverging_raw >= 2 and _top_score >= 0.40:
            if _top_state == "NEUTRAL":
                new_top_state = "TOPPING_WATCH"
                new_top_days  = 1
                new_top_ep_start = today if _top_ep_start is None else _top_ep_start
                _top_peak_upvol = _upvol_raw
                _top_peak_brd50 = mh.get("pct_above_50dma") or 0
            else:
                new_top_state = _top_state
                new_top_days  = _top_days + 1
                new_top_ep_start = _top_ep_start or today
        elif _top_state != "NEUTRAL" and _top_score < 0.30:
            # Signal faded — return to NEUTRAL
            new_top_state = "NEUTRAL"
            new_top_days  = 0
            new_top_ep_start = None
        else:
            new_top_state = _top_state
            new_top_days  = _top_days + (1 if _top_state != "NEUTRAL" else 0)
            new_top_ep_start = _top_ep_start

        # Build note
        _sample_note = (f"N={_brd_n_sample} (<100 — C1/C4/C5 unavail)" if _brd_n_sample < 100
                        else f"N={_brd_n_sample} (<500 — C3 unavail)" if _brd_n_sample < 500
                        else f"N={_brd_n_sample} all signals active")
        _roc_str = f"{_roc_10d:+.1f}%" if _roc_10d is not None else "n/a"
        _c6_str  = f"C6={_c6_qqq:.2f}(dist={_dist_days}d,s2b={_s2b:.0f},roc={_roc_str})"
        _c7_str  = (f"C7_v5={_c7_comp2v5:.0f}(n_v5={_n_v5_full}/10,s10={_s10_overext}) "
                    f"C8_prec={_c8_prec:.0f} C9_slow={_c9_slow_or_vol:.0f}(s12={_s12_stalling},s13={_s13_upvol_dec})")
        _top_note = (f"{new_top_state}: QQQ {_qqq_52w_dist:+.1f}% from 52W high | "
                     f"{_n_diverging_raw}/{_n_available} signals diverging | "
                     f"vol={_upvol_raw:.0%} | score={_top_score:.2f} | {_c6_str} | {_c7_str} | "
                     f"[{_sample_note}] | HYPOTHESIS N={_top_n}/10 — log-only")

    # Phase 1 HYPOTHESIS: size modifier stays 1.0 until N>=10 confirmed topping episodes
    # Phase 2 (future): activate 0.85 (advisory warning, not confirmed correction)
    # QA note: 0.75 is reserved for confirmed CAUTION bottom, NOT for TOPPING_WATCH (QA fix 2026-10-18)
    _top_size_mod = 1.0   # Phase 1 HYPOTHESIS — activate 0.85 at N>=10 via BoA review

    # v12 Real-Time Distribution Classifier overlay (CIO override 2026-10-25)
    # fwd20d DIST=-1.80% vs NORM=+1.65%, p=0.0002, N=38 days. Concurrent sizing signal.
    # Applied on top of existing bottom logic; does not override CAUTION/WAIT.
    _v12_dist_active = bool(mh.get("v12_dist_state", False))
    if _v12_dist_active and state not in ("CAUTION", "CAUTION_CONFIRM", "WAIT"):
        size_modifier = round(size_modifier * 0.85, 4)

    # Combined size modifier: bottom wins (already in size_modifier), topping advisory only
    _size_reason = (
        "CAUTION" if state in ("CAUTION", "CAUTION_CONFIRM") else
        "WAIT"    if entry_quality == "WAIT" else
        "V12_DIST" if _v12_dist_active else
        "NORMAL"
    )

    new_state = {
        "date":                   today,
        "state":                  state,
        "size_modifier":          size_modifier,
        "size_modifier_reason":   _size_reason,
        "caution_score":          caution_score,
        "pending_modifier":       new_pending,
        "pending_since":          new_pending_since,
        "episode_id":             ep_id,
        "episode_start":          ep_start,
        "days_in_episode":        days_ep,
        "warn_peak":              round(warn_pk, 4),
        "correction_depth_pct":   round(correction_depth, 2),
        "foresight_caution_raw":        raw_caution,
        "days_below_ma20":              days_below,
        "warn_today":                   round(warn_safe, 4),
        "foresight_caution_entry_quality": entry_quality,
        "caution_tier":                 caution_tier,
        "foresight_qqq_dist_200dma":    qqq_dist_200dma,
        "recovery_count":         recov_count,
        "last_recovery_date":     last_recov,
        "recovery_event_today":   recovery_event,
        "recovery_event_date":    today if recovery_event else prev.get("recovery_event_date", ""),
        "recovery_watch_days":    _watch_days if prev_state == "RECOVERY_WATCH" else 0,
        "note":                   " | ".join(note_parts),
        "direction_signal":       direction_signal,
        "market_call":            market_call,
        "episode_analog":         episode_analog,
        # Topping divergence fields (Phase 1 — log-only, HYPOTHESIS)
        "topping_state":          new_top_state,
        "topping_state_days":     new_top_days if new_top_state != "NEUTRAL" else 0,
        "topping_suppressed":     _top_suppressed,
        "topping_score":          _top_score if not _bottom_active and _price_at_highs else 0.0,
        "topping_n_diverging":    _n_diverging_raw if (not _bottom_active and _price_at_highs) else _top_n_diverging,
        "topping_note":           _top_note,
        "topping_size_modifier":  _top_size_mod,
        "topping_n_episodes":     _top_n,
        "topping_episode_start":  new_top_ep_start if new_top_state != "NEUTRAL" else None,
        "topping_peak_upvol":     _top_peak_upvol,
        "topping_peak_breadth_50": _top_peak_brd50,
        # v12 Distribution Classifier (CIO override 2026-10-25)
        "v12_dist_active":        _v12_dist_active,
        "v12_curve":              mh.get("v12_curve"),
    }

    print(f"  [state] {prev_state} → {state} | size_modifier={size_modifier:.2f}")
    if new_pending is not None:
        print(f"  [pending] pending_modifier={new_pending:.2f} since={new_pending_since}")
    print(f"  [episode] id={ep_id} start={ep_start} days={days_ep} warn_peak={warn_pk:.3f}")
    if recovery_event:
        print(f"  [RECOVERY] Confirmed recovery event #{recov_count} on {today}")

    if not dry_run:
        FS_PATH.parent.mkdir(parents=True, exist_ok=True)
        import os as _os
        tmp = FS_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(new_state, indent=2), encoding="utf-8")
        for _attempt in range(2):
            try:
                _os.replace(str(tmp), str(FS_PATH))
                break
            except PermissionError:
                import time as _time
                _time.sleep(1)
        print(f"  [output] {FS_PATH}")

        # Persist confirmed recovery event to append-only log
        if recovery_event:
            _append_recovery_log(today, warn_raw, ep_id, ep_start, days_ep,
                                 warn_pk, correction_depth, recov_count, mh)

    # ── Rich Telegram market message ──────────────────────────────────────────
    # Pull extra context from market_health for the message
    _breadth_50   = mh.get("pct_above_50dma", 0)
    _breadth_200  = mh.get("pct_above_200dma", 0)
    _upvol        = mh.get("up_volume_ratio_15d", 0)
    _qqq_dd52w    = mh.get("qqq_dd_52w") or mh.get("foresight_dd6m", 0)
    _qqq_200dist  = qqq_dist_200dma  # already in scope: % QQQ above 200DMA
    _regime       = mh.get("regime", "Unknown")
    _score        = mh.get("effective_score", 0)
    _ma20_dist    = mh.get("foresight_ma20_dist", 0)

    # Breadth quality label
    if _breadth_50 >= 65:
        _breadth_lbl = "STRONG"
    elif _breadth_50 >= 45:
        _breadth_lbl = "OK"
    elif _breadth_50 >= 25:
        _breadth_lbl = "WEAK"
    else:
        _breadth_lbl = "VERY WEAK"

    # ── Pull 1M/3M/52W distances (1M added 2026-10-18) ───────────────────────
    _qqq_dd1m  = mh.get("qqq_dd_1m",  mh.get("qqq_dd_3m", 0))
    _qqq_dd3m  = mh.get("qqq_dd_3m",  0)
    _qqq_dd52w = mh.get("qqq_dd_52w", 0)
    _avg_dist  = (_qqq_dd1m + _qqq_dd3m + _qqq_dd52w) / 3

    # Historical episode averages for context (calibrated 2026-10-18, N=24)
    # avg_dist_at_caution_entry ≈ -4% to -7% across episodes
    _hist_avg_dist = -5.5   # approximate historical avg across all 24 episodes

    def _dist_label(pct: float) -> str:
        if pct >= -1:   return "near high"
        if pct >= -5:   return "modest pullback"
        if pct >= -10:  return "moderate pullback"
        if pct >= -15:  return "significant pullback"
        return "deep correction"

    # Episode duration context
    _avg_ep_dur = 4   # historical avg duration (N=24)
    _days_past_avg = days_ep - _avg_ep_dur
    if _days_past_avg > 0:
        _dur_note = f"Day {days_ep} (avg episode = {_avg_ep_dur}d → {_days_past_avg}d past avg → resolution imminent)"
    else:
        _dur_note = f"Day {days_ep} of ~{_avg_ep_dur}d avg"

    # ── Rebound stats by tier + duration ─────────────────────────────────────
    if entry_quality == "WAIT":
        _pos_pct, _n_ep, _avg_gain = 0, 5, 0.0
        _tier_desc = "Day-1 WAIT pattern"
        _action = "NO ENTRY — wait 1 day (0% positive on Day 1, N=5)"
    elif state in ("CAUTION", "CAUTION_CONFIRM"):
        if caution_tier == "HIGH" and warn_safe >= 0.60:
            _pos_pct, _n_ep, _avg_gain = 88, 8, 3.85
            _tier_desc = "HIGH severity, warn≥0.60"
            _action = "ACCUMULATE — 75% size, Grade A only"
        elif caution_tier == "HIGH":
            _pos_pct, _n_ep, _avg_gain = 79, 12, 2.28
            _tier_desc = "HIGH severity"
            _action = "ACCUMULATE — 75% size, Grade A only"
        elif days_ep >= 8:
            _pos_pct, _n_ep, _avg_gain = 100, 4, 7.5
            _tier_desc = "duration 8d+ bucket"
            _action = "BUY — 75-100% size (100% positive at 8d+)"
        elif days_ep >= 3:
            _pos_pct, _n_ep, _avg_gain = 100, 5, 3.18
            _tier_desc = "duration 3-7d bucket"
            _action = "ACCUMULATE — 75% size"
        else:
            _pos_pct, _n_ep, _avg_gain = 60, 15, 0.58
            _tier_desc = "STANDARD, short duration"
            _action = "WATCH — wait for HIGH tier (warn≥0.56)"
    elif state == "RECOVERY_WATCH":
        _pos_pct, _n_ep, _avg_gain = None, None, None
        _tier_desc = "RECOVERY_WATCH"
        _action = "PREPARE — full size eligible tomorrow if confirmed"
    elif recovery_event:
        _pos_pct, _n_ep, _avg_gain = None, None, None
        _tier_desc = "RECOVERY confirmed"
        _action = "BUY — full 100% size restored"
    else:
        _pos_pct, _n_ep, _avg_gain = None, None, None
        _tier_desc = "NORMAL"
        _action = "BUY — full size"

    size_pct = f"{int(size_modifier * 100)}%"

    # ── Build message blocks ──────────────────────────────────────────────────
    def _price_block():
        return (
            f"QQQ distance from recent highs:\n"
            f"  1M high:  {_qqq_dd1m:+.1f}%  ({_dist_label(_qqq_dd1m)})  [hist avg ~{_hist_avg_dist:+.1f}%]\n"
            f"  3M high:  {_qqq_dd3m:+.1f}%  ({_dist_label(_qqq_dd3m)})\n"
            f"  52W high: {_qqq_dd52w:+.1f}%  ({_dist_label(_qqq_dd52w)})\n"
            f"  Avg (1M+3M+52W): {_avg_dist:+.1f}%\n"
            f"  vs 200DMA: {_qqq_200dist:+.1f}%  |  vs MA20: {_ma20_dist:+.1f}%"
        )

    def _breadth_block():
        if caution_score >= 75:
            _cs_lbl = "HIGH RISK — reduce size"
        elif caution_score >= 50:
            _cs_lbl = "elevated — be selective"
        elif caution_score >= 25:
            _cs_lbl = "moderate — normal sizing"
        else:
            _cs_lbl = "low — no concern"
        return (
            f"Market breadth:\n"
            f"  Stocks >50DMA:  {_breadth_50:.0f}%  [{_breadth_lbl}]  (healthy >60%)\n"
            f"  Stocks >200DMA: {_breadth_200:.0f}%\n"
            f"  Up-volume 15d:  {_upvol:.0%}  (accumulation >62%)\n"
            f"  Caution score:  {caution_score:.0f}/100  [{_cs_lbl}]\n"
            f"  (score guide: 0-24 no concern | 25-49 moderate | 50-74 be selective | 75-100 reduce size)"
        )

    def _odds_block():
        if _pos_pct is None:
            return ""
        gain_str = f"+{_avg_gain:.1f}%" if _avg_gain else "n/a"
        if _days_past_avg > 0:
            # Past the average — estimate remaining from 8d+ bucket upper end (~10d)
            _ep_max_est = 10
            next_days = max(1, _ep_max_est - days_ep)
            timing = f"Day {days_ep} — expect recovery within next {next_days}-{next_days+1} days"
        else:
            days_remaining = max(1, _avg_ep_dur - days_ep)
            timing = f"Day {days_ep} — expect recovery within next {days_remaining}-{days_remaining+2} days"
        return (
            f"What history says (similar dips, N={_n_ep}):\n"
            f"  {_pos_pct}% of the time: market recovered and moved higher\n"
            f"  Average gain when it recovered: {gain_str}\n"
            f"  Timing: {timing}"
        )

    def _summary_block():
        """Plain-English 2-line bottom line for CAUTION state."""
        if _pos_pct is None:
            return ""
        # Describe pullback depth vs historical
        if _avg_dist <= _hist_avg_dist - 1:
            depth_note = f"deeper than usual ({_avg_dist:+.1f}% vs hist avg {_hist_avg_dist:+.1f}%)"
        elif _avg_dist >= _hist_avg_dist + 1:
            depth_note = f"shallower than usual ({_avg_dist:+.1f}% vs hist avg {_hist_avg_dist:+.1f}%)"
        else:
            depth_note = f"in line with historical average ({_avg_dist:+.1f}%)"
        # Long-term trend still intact?
        lt_intact = _breadth_200 >= 55
        lt_note = "long-term trend still intact" if lt_intact else "long-term trend weakening"
        # Timing estimate
        if _days_past_avg > 0:
            _ep_max_est = 10
            next_days = max(1, _ep_max_est - days_ep)
            timing_note = f"avg +{_avg_gain:.1f}% over the next {next_days}-{next_days+1} days"
        else:
            days_remaining = max(1, _avg_ep_dur - days_ep)
            timing_note = f"avg +{_avg_gain:.1f}% over the next {days_remaining}-{days_remaining+2} days"
        return (
            f"Bottom line: QQQ pulled back {_avg_dist:+.1f}% from recent highs ({depth_note}), "
            f"short-term breadth is {_breadth_lbl.lower()} but {lt_note}. "
            f"This looks like a correction inside an ongoing trend, not a breakdown.\n"
            f"History says: {_pos_pct}% of similar situations recovered — {timing_note}."
        )

    if new_top_state == "TOPPING_WATCH" and not _top_suppressed:
        # P(pullback) from topping_p: topping_p = P(2W positive) → pullback risk = 100 - topping_p
        _pullback_prob = round(100 - (_topping_p or 65), 0) if _topping_p else None
        _avg_pullback_depth = -3.5    # approximate from timing_tables TOPPING cells (N=22, HYPOTHESIS)
        _avg_pullback_days  = 7       # approximate (HYPOTHESIS — insufficient N)

        _ma20_label = ("well extended" if _ma20_dist >= 5 else
                       "extended" if _ma20_dist >= 2 else
                       "modestly above" if _ma20_dist >= 0 else "below")
        _top_divg_note = (f"{_n_diverging_raw}/{_n_available} divergence signal"
                          f"{'s' if _n_diverging_raw != 1 else ''} firing")

        def _topping_price_block():
            return (
                f"QQQ distance from recent highs (price context):\n"
                f"  vs MA20:  {_ma20_dist:+.1f}%  ({_ma20_label})\n"
                f"  1M high:  {_qqq_dd1m:+.1f}%  ({_dist_label(_qqq_dd1m)})\n"
                f"  3M high:  {_qqq_dd3m:+.1f}%  ({_dist_label(_qqq_dd3m)})\n"
                f"  52W high: {_qqq_52w_dist:+.1f}%  ({_dist_label(_qqq_52w_dist)})\n"
                f"  vs 200DMA: {_qqq_200dist:+.1f}%"
            )

        def _topping_breadth_block():
            _top_cs_lbl = ("LOW — no concern" if _top_score < 0.25 else
                           "MODERATE — watch" if _top_score < 0.50 else
                           "ELEVATED — be selective")
            _peak_upvol_str = f"{_top_peak_upvol:.0%}" if _top_peak_upvol else "n/a"
            return (
                f"Breadth divergence signals:\n"
                f"  Up-volume 15d:  {_upvol_raw:.0%}  "
                f"({'distribution <52%' if _upvol_raw < 0.52 else 'OK'}"
                f", peak was {_peak_upvol_str})\n"
                f"  Stocks >50DMA:  {_breadth_50:.0f}%  "
                f"({'⚠ diverging' if _c1_brd >= 0.5 else 'watching'}"
                f"{f', down from peak {_top_peak_brd50:.0f}%' if _top_peak_brd50 else ''})\n"
                f"  Active signals: {_top_divg_note}\n"
                f"  Divergence score: {int(_top_score*100)}/60  [{_top_cs_lbl}]\n"
                f"  (breadth sample N={_brd_n_sample}"
                f"{' — C1/C3 unavailable <50' if _brd_n_sample < 50 else ''})"
            )

        def _topping_odds_block():
            if _pullback_prob is None:
                return ""
            return (
                f"What history says (QQQ near highs + breadth diverging, N=22 HYPOTHESIS):\n"
                f"  {_pullback_prob:.0f}% of the time: market pulled back within 2 weeks\n"
                f"  Average pullback depth: {_avg_pullback_depth:+.1f}%\n"
                f"  Timing: pullback typically within {_avg_pullback_days} days\n"
                f"  (HYPOTHESIS — activates at N≥10 confirmed episodes)"
            )

        def _topping_summary_block():
            _action_top = (f"REDUCE EXPOSURE — {_top_divg_note}"
                           if _n_diverging_raw >= 2 else f"WATCH — {_top_divg_note}")
            return (
                f"Bottom line: QQQ {_qqq_52w_dist:+.1f}% from 52W high — price holding up "
                f"but {_top_divg_note}.\n"
                f"History: {_pullback_prob or '?'}% of similar setups saw a pullback "
                f"avg {_avg_pullback_depth:+.1f}% within {_avg_pullback_days} days. "
                f"[HYPOTHESIS N={_top_n}/10]"
            )

        tg = "\n\n".join(filter(None, [
            f"=== FORESIGHT TOPPING SIGNAL ===\n"
            f"{today} | {_regime} | Score {_score}/85\n"
            f"State: TOPPING_WATCH Day {new_top_days} | {_top_divg_note}\n"
            f"[HYPOTHESIS — N={_top_n}/10. Size unchanged until N≥10]",
            _topping_price_block(),
            _topping_breadth_block(),
            _topping_odds_block(),
            _topping_summary_block(),
            f"ACTION: WATCH — monitor breadth divergence\nSize: 100% (hypothesis phase, no reduction yet)",
        ]))
    elif state in ("CAUTION", "CAUTION_CONFIRM"):
        tg = "\n\n".join(filter(None, [
            f"=== FORESIGHT MARKET SIGNAL ===\n"
            f"{today} | {_regime} | Score {_score}/85\n"
            f"State: CAUTION {_dur_note} | Severity: {caution_tier}\n"
            f"warn={warn_safe:.3f}  (peak={warn_pk:.3f})",
            _price_block(),
            _breadth_block(),
            _odds_block(),
            _summary_block(),
            f"ACTION: {_action}\n"
            f"Size: {size_pct} | Entry quality: {entry_quality or 'normal'}",
        ]))
    elif state == "RECOVERY_WATCH":
        tg = "\n\n".join(filter(None, [
            f"=== FORESIGHT MARKET SIGNAL ===\n"
            f"{today} | {_regime}\n"
            f"State: RECOVERY_WATCH | warn={warn_safe:.3f}  (down from peak={warn_pk:.3f})\n"
            f"→ breadth_warn dropped below threshold — 1-day confirmation buffer active",
            f"QQQ: 1M {_qqq_dd1m:+.1f}% | 3M {_qqq_dd3m:+.1f}% | 52W {_qqq_dd52w:+.1f}%  (avg {_avg_dist:+.1f}%)\n"
            f"Stocks >50DMA: {_breadth_50:.0f}% [{_breadth_lbl}] | Up-vol: {_upvol:.0%}",
            f"ACTION: {_action}",
        ]))
    elif recovery_event:
        tg = "\n\n".join(filter(None, [
            f"=== FORESIGHT MARKET SIGNAL ===\n"
            f"{today} | {_regime}\n"
            f"State: RECOVERY CONFIRMED (#{recov_count}) | warn={warn_safe:.3f}",
            f"QQQ: 1M {_qqq_dd1m:+.1f}% | 3M {_qqq_dd3m:+.1f}% | 52W {_qqq_dd52w:+.1f}%  (avg {_avg_dist:+.1f}%)\n"
            f"Stocks >50DMA: {_breadth_50:.0f}% [{_breadth_lbl}] | Up-vol: {_upvol:.0%}",
            f"→ CAUTION episode ended. Size restored to 100%.\n"
            f"ACTION: {_action}",
        ]))
    else:
        tg = "\n\n".join(filter(None, [
            f"=== FORESIGHT MARKET SIGNAL ===\n"
            f"{today} | {_regime} | Score {_score}/85\n"
            f"State: NORMAL | Size: 100%",
            _price_block(),
            _breadth_block(),
            f"ACTION: {_action}",
        ]))
    print(f"  [Telegram line] {tg[:120]}...")

    return new_state


if __name__ == "__main__":
    run()
