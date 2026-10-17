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

    new_state = {
        "date":                   today,
        "state":                  state,
        "size_modifier":          size_modifier,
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

    # Telegram-ready status line
    score_str = f" | score={caution_score:.0f}/100" if caution_score > 0 else ""
    quality_str = ""
    if state == "CAUTION" and entry_quality not in ("NORMAL", None):
        quality_str = f" | entry={entry_quality}"
    tier_str = f" | tier={caution_tier}" if caution_tier == "HIGH" else ""
    size_pct = f"{int(size_modifier * 100)}%"
    if state == "CAUTION":
        tg = f"⚠️ FORESIGHT CAUTION Day {days_ep}/10 | size={size_pct}{score_str} | warn={warn_safe:.3f}{quality_str}{tier_str}"
    elif state == "CAUTION_CONFIRM":
        tg = f"\U0001f7e1 FORESIGHT WATCH (confirming){score_str} | warn={warn_safe:.3f}"
    elif state == "RECOVERY_WATCH":
        tg = f"\U0001f7e2 FORESIGHT RECOVERY_WATCH | warn={warn_safe:.3f} | confirming all-clear"
    elif recovery_event:
        tg = f"\U0001f7e2 FORESIGHT RECOVERY confirmed | size=100% | N={recov_count} events"
    else:
        tg = f"✅ FORESIGHT NORMAL | size=100%"
    print(f"  [Telegram line] {tg}")

    return new_state


if __name__ == "__main__":
    run()
