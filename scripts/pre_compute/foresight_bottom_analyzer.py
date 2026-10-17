"""
foresight_bottom_analyzer.py  —  FORESIGHT BOTTOMING / Recovery Event Analyzer
DE-team build, 2026-10-17.

Purpose:
  Reconstruct all historical RECOVERY events from timing_records.csv.
  A RECOVERY event fires when:
    1. A CAUTION episode just ended (warn was ≥ 0.45, now < 0.45)
    2. AND warn dropped cleanly below RECOVERY_THRESHOLD (0.40)
  This is the "all-clear" signal after a breadth deterioration episode.

  For each recovery event, compute: warn at recovery, depth of prior episode,
  forward return at 5d / 10d / 20d after the recovery.

  Output: data/regime/foresight_bottom_events.json

HYPOTHESIS: N is small (currently estimated 5-15 events from 29 episodes).
  Minimum N≥10 confirmed RECOVERY events before activating any mechanical
  size bonus. DO NOT trade off this signal until N≥10.

Run: python -X utf8 scripts/pre_compute/foresight_bottom_analyzer.py
"""

import csv, json, os, statistics, random
from pathlib import Path
from datetime import datetime
from collections import Counter
from foresight_constants import CAUTION_THRESHOLD, RECOVERY_THRESHOLD, GAP_TOLERANCE, is_caution_raw as _is_caution_raw_fn

RECOV_LOG = Path(__file__).resolve().parents[2] / "data" / "regime" / "foresight_recovery_log.json"

BASE_DIR  = Path(__file__).resolve().parents[2]
CSV_PATH  = BASE_DIR / "data" / "regime" / "timing_records.csv"
OUT_PATH  = BASE_DIR / "data" / "regime" / "foresight_bottom_events.json"


def load_records():
    with open(str(CSV_PATH), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        try:
            out.append({
                "date":         r["date"],
                "ma20d":        float(r["ma20d"]),
                "warn":         float(r["warn"]),
                "fwd2w":        float(r["fwd2w"]),
                "dd6m":         float(r.get("dd6m", 0) or 0),
                "momentum_dir": r.get("momentum_dir", ""),
                "subreg":       r.get("subreg", ""),
            })
        except (ValueError, KeyError):
            pass
    return out


def _is_caution_raw(rec):
    return _is_caution_raw_fn(rec)


def reconstruct_bottom_events(records):
    """
    Reconstruct RECOVERY events from timing_records.csv.

    Algorithm:
      1. Find all CAUTION episodes (same as episode_analyzer, with gap tolerance)
      2. For each episode, look at the first day AFTER the episode ends
      3. If warn_at_exit < RECOVERY_THRESHOLD → this is a RECOVERY event
      4. Compute forward returns at +5d, +10d, +20d from the recovery day

    Returns list of recovery event dicts.
    """
    events = []
    in_episode = False
    ep_start_idx = None
    ep_records = []
    gap_count = 0

    def _close_episode(ep_recs, all_recs, ep_end_idx):
        """After episode ends, check if next day is a RECOVERY event."""
        if not ep_recs:
            return None
        caution_days = [r for r in ep_recs if _is_caution_raw(r)]
        if not caution_days:
            return None

        # Day AFTER the episode ends
        recovery_idx = ep_end_idx + 1
        if recovery_idx >= len(all_recs):
            return None  # no data after episode

        recov_day = all_recs[recovery_idx]

        # Must drop below RECOVERY_THRESHOLD to count
        if recov_day["warn"] >= RECOVERY_THRESHOLD:
            return None

        # Build event
        max_warn   = max(r["warn"] for r in caution_days)
        max_depth  = min(r["ma20d"] for r in caution_days)
        ep_dur     = len(ep_recs)

        # Forward returns from recovery day
        # fwd2w at index i = "2-week return starting from row i's date" (~10 trading days)
        # fwd10d = fwd2w FROM the recovery day itself (not offset by 10)
        fwd10d   = all_recs[recovery_idx]["fwd2w"] if recovery_idx < len(all_recs) else None
        # fwd20d = compounded: first 2W × second 2W (need 10 records of offset for second window)
        _fwd2wk2 = all_recs[recovery_idx + 10]["fwd2w"] if recovery_idx + 10 < len(all_recs) else None
        fwd20d   = round((1 + fwd10d) * (1 + _fwd2wk2) - 1, 6) if (fwd10d is not None and _fwd2wk2 is not None) else None
        # fwd5d cannot be computed from timing_records.csv (no 5-day column exists)

        # Classify outcome based on 2W forward return from recovery day
        if fwd10d is None:
            outcome = "OPEN"
        elif fwd10d > 0.03:   outcome = "STRONG_ADVANCE"
        elif fwd10d > 0.01:   outcome = "MILD_ADVANCE"
        elif fwd10d > -0.01:  outcome = "FLAT"
        elif fwd10d > -0.03:  outcome = "MILD_DECLINE"
        else:                  outcome = "MAJOR_DECLINE"

        # warn_drop_magnitude: how decisively warn fell from peak → recovery
        # Large drop = more convincing all-clear; small drop = possible false signal
        warn_drop = round(max_warn - recov_day["warn"], 3)

        # Dominant momentum_dir at recovery day and during episode
        ep_mom_counts = Counter(r.get("momentum_dir", "") for r in caution_days if r.get("momentum_dir"))
        dominant_ep_momentum = ep_mom_counts.most_common(1)[0][0] if ep_mom_counts else "UNKNOWN"
        recov_momentum = recov_day.get("momentum_dir", "UNKNOWN")

        return {
            "recovery_date":          recov_day["date"],
            "episode_start":          ep_recs[0]["date"],
            "episode_end":            ep_recs[-1]["date"],
            "episode_duration":       ep_dur,
            "caution_days":           len(caution_days),
            "episode_max_warn":       round(max_warn, 3),
            "episode_max_depth":      round(max_depth, 2),
            "warn_at_recovery":       round(recov_day["warn"], 3),
            "warn_drop_magnitude":    warn_drop,
            "dominant_ep_momentum":   dominant_ep_momentum,
            "momentum_at_recovery":   recov_momentum,
            "fwd2w_from_recovery_pct": round(fwd10d * 100, 2) if fwd10d is not None else None,
            "fwd20d_compound_pct":     round(fwd20d * 100, 2) if fwd20d is not None else None,
            "outcome_10d":             outcome,
        }

    for i, rec in enumerate(records):
        is_caut = _is_caution_raw(rec)

        if is_caut:
            if not in_episode:
                in_episode = True
                ep_start_idx = i
                ep_records = [rec]
                gap_count = 0
            else:
                ep_records.append(rec)
                gap_count = 0
        else:
            if in_episode:
                ep_records.append(rec)
                gap_count += 1
                if gap_count > GAP_TOLERANCE:
                    # Episode ended — ep_end_idx is last non-gap day
                    ep_end_idx = i - gap_count
                    ev = _close_episode(ep_records[:ep_end_idx - ep_start_idx + 1],
                                        records, ep_end_idx)
                    if ev:
                        events.append(ev)
                    in_episode = False
                    ep_start_idx = None
                    ep_records = []
                    gap_count = 0

    # Close open episode if data ends during one
    if in_episode and ep_records:
        ep_end_idx = len(records) - 1
        ev = _close_episode(ep_records, records, ep_end_idx)
        if ev:
            ev["outcome_10d"] = "OPEN"
            events.append(ev)

    # Assign sequential IDs
    for i, ev in enumerate(events):
        ev["event_id"] = i + 1

    return events



def _load_recovery_log():
    """Read foresight_recovery_log.json for regime data (written by state_tracker)."""
    try:
        if RECOV_LOG.exists():
            return json.loads(RECOV_LOG.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _enrich_recovery_log(records):
    """
    Backfill fwd_return_10d/fwd_return_20d into live recovery_log entries once
    enough time has passed.

    The recovery_log is written at the moment of a live RECOVERY event and
    contains regime data but no forward returns (future is unknown at fire time).
    This function runs after the analyzer reconstructs all records and patches
    each log entry where:
      1. fwd_return_10d is missing or None
      2. 10+ records exist in timing_records.csv after the recovery_date

    Write is atomic (tmp → replace) to prevent corruption on OneDrive.
    """
    log = _load_recovery_log()
    if not log:
        return  # no live events yet

    # Build date → index lookup from records
    date_to_idx = {r["date"]: i for i, r in enumerate(records)}

    changed = False
    for entry in log:
        if entry.get("fwd_return_10d") is not None:
            continue  # already enriched
        recov_date = entry.get("recovery_date", "")
        idx = date_to_idx.get(recov_date)
        if idx is None:
            continue  # recovery date not in CSV yet (very recent)

        # fwd2w at index i = 2W return starting from row i's date
        # Use recovery day's own fwd2w (not +10 offset) for the 10-trading-day return
        fwd10d   = records[idx]["fwd2w"] if idx < len(records) else None
        _fwd2wk2 = records[idx + 10]["fwd2w"] if idx + 10 < len(records) else None
        fwd20d   = round((1 + fwd10d) * (1 + _fwd2wk2) - 1, 6) if (fwd10d is not None and _fwd2wk2 is not None) else None

        if fwd10d is None:
            continue  # not enough data yet — will retry tomorrow

        entry["fwd_return_2w"]  = round(fwd10d * 100, 2)
        entry["fwd_return_20d"] = round(fwd20d * 100, 2) if fwd20d is not None else None

        if fwd10d > 0.03:        entry["outcome_10d"] = "STRONG_ADVANCE"
        elif fwd10d > 0.01:      entry["outcome_10d"] = "MILD_ADVANCE"
        elif fwd10d > -0.01:     entry["outcome_10d"] = "FLAT"
        elif fwd10d > -0.03:     entry["outcome_10d"] = "MILD_DECLINE"
        else:                    entry["outcome_10d"] = "MAJOR_DECLINE"

        entry["enriched_at"] = datetime.now().isoformat()
        changed = True
        print(f"  [recovery_log] Enriched {recov_date}: fwd10d={entry['fwd_return_10d']:+.2f}% ({entry['outcome_10d']})")

    if changed:
        RECOV_LOG.parent.mkdir(parents=True, exist_ok=True)
        tmp = RECOV_LOG.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(log, indent=2), encoding="utf-8")
        import os as _os
        _os.replace(str(tmp), str(RECOV_LOG))
        print(f"  [recovery_log] Wrote enriched log → {RECOV_LOG.name}")


def analyze_events(events, records):
    """Aggregate stats across all closed RECOVERY events."""
    closed = [e for e in events if e.get("outcome_10d") != "OPEN"]
    if not closed:
        return {}

    import math as _math
    from datetime import datetime as _dt, timedelta as _td

    n = len(closed)
    fwd10 = [e["fwd2w_from_recovery_pct"] for e in closed if e["fwd2w_from_recovery_pct"] is not None]
    fwd20 = [e["fwd20d_compound_pct"] for e in closed if e["fwd20d_compound_pct"] is not None]

    pos_10d        = sum(1 for x in fwd10 if x > 0)
    strong_advance = sum(1 for e in closed if e["outcome_10d"] == "STRONG_ADVANCE")
    major_decline  = sum(1 for e in closed if e["outcome_10d"] == "MAJOR_DECLINE")

    # Baseline return: exclude last 14 calendar days (incomplete fwd2w windows)
    # This prevents look-ahead bias when new CSV rows arrive with partial forward returns
    last_d = _dt.strptime(records[-1]["date"], "%Y-%m-%d").date()
    cutoff = last_d - _td(days=14)
    complete_recs = [r for r in records
                     if _dt.strptime(r["date"], "%Y-%m-%d").date() <= cutoff]
    all_fwd = [r["fwd2w"] * 100 for r in complete_recs if r["fwd2w"] is not None]
    base_rate_10d = round(statistics.mean(all_fwd), 2) if all_fwd else None

    # Lift vs baseline (signal value = avg_fwd2w_from_recovery minus unconditional base rate)
    avg_fwd10 = round(statistics.mean(fwd10), 2) if fwd10 else None
    lift_vs_base = round(avg_fwd10 - base_rate_10d, 2) if (avg_fwd10 is not None and base_rate_10d is not None) else None

    # Standard error and 95% CI on mean fwd return (N=3 → SE ≈ ±2-3pp, CI wide)
    se_fwd10 = round(statistics.stdev(fwd10) / _math.sqrt(len(fwd10)), 2) if len(fwd10) >= 2 else None
    ci_lo_fwd = round(avg_fwd10 - 1.96 * se_fwd10, 2) if se_fwd10 is not None else None
    ci_hi_fwd = round(avg_fwd10 + 1.96 * se_fwd10, 2) if se_fwd10 is not None else None
    ci_straddles_zero = (ci_lo_fwd is not None and ci_lo_fwd <= 0 <= ci_hi_fwd)

    # Episode duration distribution — key signal quality tracker
    ep_durs = [e["episode_duration"] for e in closed]
    dur_dist = {
        "short_1d":    sum(1 for d in ep_durs if d == 1),
        "medium_2_3d": sum(1 for d in ep_durs if 2 <= d <= 3),
        "long_4plus":  sum(1 for d in ep_durs if d >= 4),
    }
    # fwd10d by episode duration group (key quality indicator)
    short_fwd10  = [e["fwd2w_from_recovery_pct"] for e in closed if e["episode_duration"] == 1       and e["fwd2w_from_recovery_pct"] is not None]
    medium_fwd10 = [e["fwd2w_from_recovery_pct"] for e in closed if 2 <= e["episode_duration"] <= 3  and e["fwd2w_from_recovery_pct"] is not None]
    long_fwd10   = [e["fwd2w_from_recovery_pct"] for e in closed if e["episode_duration"] >= 4        and e["fwd2w_from_recovery_pct"] is not None]

    # Regimes represented — read from persistent recovery_log (has regime_at_recovery)
    log_entries = _load_recovery_log()
    log_regimes = list({e.get("regime_at_recovery", "") for e in log_entries if e.get("regime_at_recovery")})
    regimes_represented = len(log_regimes)

    # WFT activation gate: N≥10 AND regimes_represented≥2
    wft_activation_ready = (n >= 10 and regimes_represented >= 2)

    # Duration-filtered sensitivity: exclude 1-day episodes (potential false signals)
    # Key question: does filtering short eps improve the signal quality?
    # Track this as N grows — if N≥5 of filtered set passes, test as a hard gate.
    filtered_2d = [e for e in closed if e["episode_duration"] >= 2]
    n_filt = len(filtered_2d)
    filt_fwd10 = [e["fwd2w_from_recovery_pct"] for e in filtered_2d if e["fwd2w_from_recovery_pct"] is not None]
    filt_pos   = sum(1 for x in filt_fwd10 if x > 0)
    filt_avg   = round(statistics.mean(filt_fwd10), 2) if filt_fwd10 else None
    filt_lift  = round(filt_avg - base_rate_10d, 2) if (filt_avg is not None and base_rate_10d is not None) else None
    duration_sensitivity = {
        "min_ep_days_2":  {
            "n":                n_filt,
            "positive_rate":    round(filt_pos / max(n_filt, 1) * 100, 1) if n_filt else None,
            "avg_fwd10d_pct":   filt_avg,
            "lift_vs_base":     filt_lift,
            "note": (
                f"Excluding 1-day episodes. N={n_filt}/{n} remain. "
                "Consider adding min_ep_days=2 gate when N_filtered>=5."
            ),
        }
    }

    # --- Bootstrap CI on positive_rate_10d ---
    random.seed(42)
    if len(fwd10) >= 3:
        pos_fn = lambda vals: sum(1 for x in vals if x > 0) / len(vals)
        boots = sorted([pos_fn(random.choices(fwd10, k=len(fwd10))) for _ in range(5000)])
        bci_lo = round(boots[125] * 100, 1)
        bci_hi = round(boots[4875] * 100, 1)
        obs_pos_pct = round(pos_10d / max(n, 1) * 100, 1)
        bootstrap_ci_95 = {
            "positive_rate_10d": obs_pos_pct,
            "ci_lo_pct": bci_lo,
            "ci_hi_pct": bci_hi,
            "n": n,
            "interpretation": (
                f"{obs_pos_pct}% pos [95% CI: {bci_lo}%–{bci_hi}%] — "
                + ("statistically significant" if bci_lo > 50.0 else "NOT statistically significant — N too small")
            ),
        }
    else:
        bootstrap_ci_95 = {"note": "N<3 — bootstrap not meaningful"}

    # --- Warn drop magnitude analysis ---
    warn_drops = [e.get("warn_drop_magnitude") for e in closed if e.get("warn_drop_magnitude") is not None]
    avg_warn_drop = round(statistics.mean(warn_drops), 3) if warn_drops else None
    # Correlate warn_drop with fwd10d (key quality signal: large drop = more decisive all-clear)
    drop_fwd_pairs = [(e.get("warn_drop_magnitude"), e["fwd2w_from_recovery_pct"])
                      for e in closed if e.get("warn_drop_magnitude") is not None and e["fwd2w_from_recovery_pct"] is not None]
    warn_drop_analysis = {
        "avg_warn_drop":      avg_warn_drop,
        "events":             [{"date": e["recovery_date"],
                                "drop": e.get("warn_drop_magnitude"),
                                "fwd2w": e["fwd2w_from_recovery_pct"],
                                "outcome": e["outcome_10d"]}
                               for e in closed],
        "insight": ("Large warn_drop = warn fell far from episode peak → "
                    "more convincing all-clear. Track correlation at N>=10."),
    }

    # --- Momentum at recovery analysis ---
    mom_recov = Counter(e.get("momentum_at_recovery", "") for e in closed)
    mom_analysis = {
        "distribution": dict(mom_recov),
        "insight": "Track: does FALLING momentum at recovery = better 10d outcome?",
    }

    return {
        "n_recovery_events":          n,
        "n_closed":                   len(closed),
        "positive_rate_10d":          round(pos_10d / max(n, 1) * 100, 1),
        "strong_advance_rate":        round(strong_advance / max(n, 1) * 100, 1),
        "major_decline_rate":         round(major_decline / max(n, 1) * 100, 1),
        "avg_fwd2w_from_recovery_pct": avg_fwd10,
        "avg_fwd20d_compound_pct":    round(statistics.mean(fwd20), 2) if fwd20 else None,
        "base_rate_2w":               base_rate_10d,
        "lift_vs_base_10d":           lift_vs_base,
        "lift_se":                    se_fwd10,
        "lift_ci_95":                 {"lo": ci_lo_fwd, "hi": ci_hi_fwd,
                                       "straddles_zero": ci_straddles_zero},
        "avg_warn_at_recovery": round(statistics.mean(e["warn_at_recovery"] for e in closed), 3),
        "avg_episode_duration": round(statistics.mean(ep_durs), 1) if ep_durs else None,
        "episode_duration_dist":dur_dist,
        "fwd10d_by_ep_duration": {
            "short_1d_avg":    round(statistics.mean(short_fwd10),  2) if short_fwd10  else None,
            "medium_2_3d_avg": round(statistics.mean(medium_fwd10), 2) if medium_fwd10 else None,
            "long_4plus_avg":  round(statistics.mean(long_fwd10),   2) if long_fwd10   else None,
        },
        "duration_sensitivity":  duration_sensitivity,
        "bootstrap_ci_95":       bootstrap_ci_95,
        "warn_drop_analysis":    warn_drop_analysis,
        "momentum_at_recovery":  mom_analysis,
        "regimes_represented":   regimes_represented,
        "regimes_list":          log_regimes,
        "wft_activation_ready":  wft_activation_ready,
        # join_note: documents the ID fields across files to prevent confusion
        # recovery_log.episode_id  = CAUTION episode counter (how many distinct CAUTION episodes led to recovery)
        # bottom_events.event_id   = sequential RECOVERY event number (not all episodes resolve to recovery)
        # These are intentionally different — not every CAUTION episode triggers a RECOVERY event.
        "join_note": (
            "episode_id (in recovery_log) = CAUTION episode counter; "
            "event_id (in bottom_events) = sequential RECOVERY number. "
            "These differ because not every CAUTION episode resolves to a RECOVERY event."
        ),
        "hypothesis_note": (
            "HYPOTHESIS — N=1 bull cycle (2025-2026). "
            f"Minimum N>=10 recovery events AND regimes_represented>=2 required for WFT. "
            f"Current N={n}, regimes={regimes_represented}. DO NOT trade off this signal mechanically."
        ),
        "activation_status": (
            "WFT_READY — N≥10 + regimes≥2, run foresight_wft_recovery.py"
            if wft_activation_ready else
            f"INSUFFICIENT_PRECISION — CI straddles zero at N={n}"
            if ci_straddles_zero else
            f"HYPOTHESIS — N={n}/10, regimes={regimes_represented}/2"
        ),
    }


def run():
    print("[foresight_bottom_analyzer] Reconstructing RECOVERY events...")

    if not CSV_PATH.exists():
        print(f"  [ERROR] timing_records.csv not found: {CSV_PATH}")
        return

    records = load_records()
    if not records:
        print(f"  [ERROR] No records in {CSV_PATH}")
        return

    print(f"  Records: {len(records)}  ({records[0]['date']} → {records[-1]['date']})")

    events = reconstruct_bottom_events(records)

    # Enrich live recovery_log entries with fwd returns once 10 trading days have passed
    _enrich_recovery_log(records)

    stats  = analyze_events(events, records)

    out = {
        "generated_at":      datetime.now().isoformat(),
        "caution_threshold": CAUTION_THRESHOLD,
        "recovery_threshold":RECOVERY_THRESHOLD,
        "n_records":         len(records),
        "date_range":        [records[0]["date"], records[-1]["date"]],
        "recovery_events":   events,
        "aggregate":         stats,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    import os as _os
    tmp = OUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, indent=2), encoding="utf-8")
    _os.replace(str(tmp), str(OUT_PATH))
    print(f"  [output] {OUT_PATH}")

    n_ev = len(events)
    print()
    print("  ══ FORESIGHT RECOVERY EVENT SUMMARY ═══════════════════════")
    print(f"  Total recovery events: {n_ev}")
    if stats:
        print(f"  Positive rate (10d):   {stats.get('positive_rate_10d', '?')}%")
        avg10 = stats.get('avg_fwd2w_from_recovery_pct')
        base  = stats.get('base_rate_2w')
        lift  = stats.get('lift_vs_base_10d')
        ci    = stats.get('lift_ci_95', {})
        print(f"  Avg fwd 2W:            {avg10:+.2f}%  (base={base:+.2f}%, lift={lift:+.2f}%)" if avg10 is not None else "  Avg fwd 2W:            N/A")
        if ci.get('lo') is not None:
            print(f"  Lift 95% CI:           [{ci['lo']:+.2f}%, {ci['hi']:+.2f}%]  straddles_zero={ci.get('straddles_zero')}")
        print(f"  Avg fwd 20d compound:  {stats.get('avg_fwd20d_compound_pct', '?'):+.2f}%" if stats.get('avg_fwd20d_compound_pct') is not None else "  Avg fwd 20d compound:  N/A")
        # Episode duration breakdown (key quality signal)
        dur = stats.get('fwd10d_by_ep_duration', {})
        dist = stats.get('episode_duration_dist', {})
        print(f"  Ep duration (fwd10d):  short(1d)={dur.get('short_1d_avg', 'N/A')}% n={dist.get('short_1d',0)}"
              f" | medium(2-3d)={dur.get('medium_2_3d_avg', 'N/A')}% n={dist.get('medium_2_3d',0)}"
              f" | long(4+)={dur.get('long_4plus_avg', 'N/A')}% n={dist.get('long_4plus',0)}")
        # Duration sensitivity (filter: min_ep_days >= 2)
        ds = stats.get("duration_sensitivity", {}).get("min_ep_days_2", {})
        if ds:
            ds_n = ds.get("n", 0)
            ds_avg = ds.get("avg_fwd10d_pct")
            ds_lift = ds.get("lift_vs_base")
            ds_pos = ds.get("positive_rate")
            ds_avg_str = f"{ds_avg:+.2f}%" if ds_avg is not None else "N/A"
            ds_lift_str = f"{ds_lift:+.2f}pp" if ds_lift is not None else "N/A"
            print(f"  Filter(ep≥2d):         N={ds_n} | {ds_pos}% pos | avg={ds_avg_str} | lift={ds_lift_str}")
        print(f"  Regimes:               {stats.get('regimes_represented',0)}/2 ({', '.join(stats.get('regimes_list', [])) or 'none logged yet'})")
        print(f"  Activation:            {stats.get('activation_status', '?')}")
    print()
    if events:
        print(f"  {'#':<4} {'Date':<12} {'Ep':<10} {'EpDays':<8} {'MaxWarn':<9} {'RecovWarn':<11} {'Fwd10d%':<10} {'Outcome'}")
        print(f"  {'─'*4} {'─'*12} {'─'*10} {'─'*8} {'─'*9} {'─'*11} {'─'*10} {'─'*14}")
        for ev in events:
            fwd10 = f"{ev['fwd2w_from_recovery_pct']:+.2f}%" if ev['fwd2w_from_recovery_pct'] is not None else "  N/A"
            ep_short = ev["episode_start"][5:]  # MM-DD
            print(f"  {ev['event_id']:<4} {ev['recovery_date']:<12} {ep_short:<10} "
                  f"{ev['episode_duration']:<8} {ev['episode_max_warn']:<9.3f} "
                  f"{ev['warn_at_recovery']:<11.3f} {fwd10:<10} {ev['outcome_10d']}")
    else:
        print("  No RECOVERY events found in current data range.")

    print()
    print(f"  ⚠ {stats.get('activation_status', 'N/A')}")
    return out


if __name__ == "__main__":
    run()
