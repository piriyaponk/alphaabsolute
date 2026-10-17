"""
foresight_wft_recovery.py  —  Walk-Forward Test for RECOVERY (BOTTOMING) signal
DE-team build, 2026-10-17.

Purpose: Certify the RECOVERY signal for production deployment.
Status: BLOCKED until N >= 10 confirmed events.

Activation gate (from foresight_bottom_status.md):
  - N_recoveries >= 10
  - regimes_represented >= 2 (events must span at least 2 different market regimes)
  - pos_rate_10d >= 65%
  - avg_fwd10d > base_rate_10d
  - 2 of 3 WFT folds positive

Method: Minimal Walk-Forward Test (when N >= 10)
  SEED = max(N // 2, 5)   — train on first half
  STEP = 1                — rolling single event
  FWD  = 10               — same window as CAUTION (baked into timing_records.csv fwd2w)

Run: python -X utf8 scripts/pre_compute/foresight_wft_recovery.py
"""

import json, statistics, math
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR        = Path(__file__).resolve().parents[2]
LOG_PATH        = BASE_DIR / "data" / "regime" / "foresight_recovery_log.json"
BOTTOM_PATH     = BASE_DIR / "data" / "regime" / "foresight_bottom_events.json"
CSV_PATH        = BASE_DIR / "data" / "regime" / "timing_records.csv"

# Certification gate thresholds
MIN_N               = 10
MIN_REGIMES         = 2
MIN_POS_RATE        = 65.0   # %
WFT_MIN_POS_FOLDS   = 2      # out of 3
RECENCY_GUARD_DAYS  = 14     # exclude last N calendar days (incomplete fwd2w)


def _load_recovery_log() -> list:
    """
    Merge events from two sources:
    1. foresight_recovery_log.json — append-only live log (from state_tracker)
    2. foresight_bottom_events.json — historical analyzer output (warn_drop_analysis.events)
    Deduplicate by date. Both sources store: date, fwd2w (2W return from recovery).
    """
    events_by_date = {}

    # Source 1: live recovery log (state_tracker output)
    if LOG_PATH.exists():
        try:
            for e in json.loads(LOG_PATH.read_text(encoding="utf-8")):
                d = e.get("recovery_date", "")
                if d:
                    events_by_date[d] = {
                        "recovery_date":       d,
                        "warn_at_recovery":    e.get("warn_at_recovery"),
                        "episode_duration":    e.get("episode_duration"),
                        "regime_at_recovery":  e.get("regime_at_recovery", ""),
                        "pct_above_50dma":     e.get("pct_above_50dma"),
                    }
        except Exception:
            pass

    # Source 2: historical analyzer output (foresight_bottom_events.json)
    if BOTTOM_PATH.exists():
        try:
            bottom = json.loads(BOTTOM_PATH.read_text(encoding="utf-8"))
            for e in bottom.get("aggregate", {}).get("warn_drop_analysis", {}).get("events", []):
                d = e.get("date", "")
                if d and d not in events_by_date:
                    events_by_date[d] = {
                        "recovery_date":       d,
                        "warn_at_recovery":    None,
                        "episode_duration":    None,
                        "regime_at_recovery":  "",
                        "pct_above_50dma":     None,
                    }
        except Exception:
            pass

    return sorted(events_by_date.values(), key=lambda e: e["recovery_date"])


def _load_timing_records() -> list:
    import csv as _csv
    if not CSV_PATH.exists():
        return []
    try:
        with open(str(CSV_PATH), encoding="utf-8") as f:
            rows = list(_csv.DictReader(f))
        records = []
        for r in rows:
            try:
                records.append({
                    "date":  r["date"],
                    "fwd2w": float(r["fwd2w"]),
                    "warn":  float(r["warn"]),
                    "ma20d": float(r["ma20d"]),
                    "subreg": r.get("subreg", ""),
                })
            except (ValueError, KeyError):
                pass
        return records
    except Exception:
        return []


def _get_fwd2w_on_date(timing_records: list, target_date: str):
    """Get fwd2w for a specific recovery date from timing_records.csv."""
    for r in timing_records:
        if r["date"] == target_date:
            return r["fwd2w"]
    return None


def _regimes_represented(events: list) -> int:
    """Count distinct regimes across recovery events."""
    regimes = set()
    for e in events:
        reg = e.get("regime_at_recovery") or e.get("subreg") or ""
        if reg:
            regimes.add(reg)
    return len(regimes)


def run_summary(events: list, timing_records: list) -> dict:
    """Compute summary stats for all RECOVERY events with available fwd2w data."""
    # Recency guard: exclude events in last 14 calendar days
    if timing_records:
        last_d = datetime.strptime(timing_records[-1]["date"], "%Y-%m-%d").date()
        cutoff = last_d - timedelta(days=RECENCY_GUARD_DAYS)
    else:
        cutoff = None

    fwd_values = []
    enriched = []
    for e in events:
        rd = e.get("recovery_date", "")
        if not rd:
            continue
        event_date = datetime.strptime(rd, "%Y-%m-%d").date()
        if cutoff and event_date > cutoff:
            continue  # incomplete fwd2w window
        fwd = _get_fwd2w_on_date(timing_records, rd)
        if fwd is None:
            continue
        fwd_pct = round(fwd * 100, 3)
        fwd_values.append(fwd_pct)
        # Backfill subreg from timing_records for Source-2 events (regime_at_recovery is empty)
        subreg_from_csv = next(
            (r.get("subreg", "") for r in timing_records if r["date"] == rd), ""
        )
        enriched.append({
            **e,
            "_fwd2w_pct": fwd_pct,
            "subreg": subreg_from_csv or e.get("subreg", ""),
        })

    if not fwd_values:
        return {"n": 0, "status": "NO_DATA"}

    n         = len(fwd_values)
    pos_rate  = round(sum(1 for v in fwd_values if v > 0) / n * 100, 1)
    avg_fwd   = round(statistics.mean(fwd_values), 3)

    # Base rate from timing_records (excluding last 14d)
    if cutoff:
        complete = [r for r in timing_records
                    if datetime.strptime(r["date"], "%Y-%m-%d").date() <= cutoff]
    else:
        complete = timing_records
    all_fwd   = [r["fwd2w"] * 100 for r in complete if r.get("fwd2w") is not None]
    base_rate = round(statistics.mean(all_fwd), 3) if all_fwd else None
    lift      = round(avg_fwd - base_rate, 3) if base_rate is not None else None

    # CI (95% t-based approximation) — se computed here, CI overwritten below with t-crit
    se = None
    ci_lo = ci_hi = None
    if n >= 2:
        se = round(statistics.stdev(fwd_values) / math.sqrt(n), 3)

    # Use enriched events (with subreg backfilled) for regime count
    regimes_n = _regimes_represented(enriched)

    # t-distribution critical values for 95% CI (two-tailed, df=n-1)
    # Extended to N=30 — z=1.96 underestimates CI width by 2-12% at N=11-30
    _T95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571,
            7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262, 11: 2.228,
            12: 2.201, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042}
    t_crit = _T95.get(n) or next((v for k, v in sorted(_T95.items()) if k >= n), 1.96)
    if n >= 2:
        ci_lo = round(avg_fwd - t_crit * se, 3)
        ci_hi = round(avg_fwd + t_crit * se, 3)

    return {
        "n":                 n,
        "pos_rate_pct":      pos_rate,
        "avg_fwd2w_pct":     avg_fwd,
        "base_rate_pct":     base_rate,
        "lift_pp":           lift,
        "se":                se,
        "t_crit":            t_crit,
        "ci_lo_95":          ci_lo,
        "ci_hi_95":          ci_hi,
        "ci_straddles_zero": (ci_lo is not None and ci_lo <= 0 <= ci_hi),
        "regimes_n":         regimes_n,
        "events":            enriched,
        "status":            "OK",
    }


def run_wft(events: list, timing_records: list) -> dict:
    """
    Walk-Forward Test when N >= MIN_N.
    Uses first floor(N/2) events as seed, then one at a time.
    """
    n = len(events)
    seed_n = max(n // 2, 5)

    folds = []
    for test_idx in range(seed_n, n):
        train = events[:test_idx]
        test_event = events[test_idx]

        # Get fwd2w for the test event
        fwd = _get_fwd2w_on_date(timing_records, test_event.get("recovery_date", ""))
        if fwd is None:
            continue

        fwd_pct = fwd * 100

        # Base rate from train window
        # Use full timing_records for base rate (per pre-compute standard; train_dates removed as dead code QA-7)
        base_all  = [r["fwd2w"] * 100 for r in timing_records if r.get("fwd2w") is not None]
        base      = round(statistics.mean(base_all), 3) if base_all else 0.0

        folds.append({
            "test_date":   test_event.get("recovery_date"),
            "train_n":     len(train),
            "fwd2w_pct":   round(fwd_pct, 3),
            "positive":    fwd_pct > 0,
            "vs_base":     round(fwd_pct - base, 3),
        })

    if not folds:
        return {"n_folds": 0, "positive_folds": 0, "avg_fwd2w_pct": None, "fold_results": [], "pos_pct": 0.0}

    pos_folds = sum(1 for f in folds if f["positive"])
    avg_ret   = round(statistics.mean([f["fwd2w_pct"] for f in folds]), 3)

    return {
        "n_folds":        len(folds),
        "positive_folds": pos_folds,
        "pos_pct":        round(pos_folds / len(folds) * 100, 1),
        "avg_fwd2w_pct":  avg_ret,
        "fold_results":   folds,
    }


def main():
    print("=" * 60)
    print("FORESIGHT WFT — RECOVERY (BOTTOMING) Signal")
    print("=" * 60)

    events = _load_recovery_log()
    timing = _load_timing_records()

    n_total = len(events)
    print(f"RECOVERY events logged: {n_total}")

    if not timing:
        print(f"[ERROR] timing_records.csv not found at {CSV_PATH}")
        return

    print(f"timing_records.csv: {len(timing)} rows  ({timing[0]['date']} to {timing[-1]['date']})")
    print()

    # ── Activation gate check ─────────────────────────────────────────────────
    print("ACTIVATION GATE CHECK:")
    print(f"  N_events >= {MIN_N}?         {n_total} / {MIN_N}  {'✅' if n_total >= MIN_N else '❌ BLOCKED'}")

    if n_total < MIN_N:
        needed = MIN_N - n_total
        print()
        print(f"  STATUS: BLOCKED — need {needed} more RECOVERY events before WFT can run.")
        print(f"  Expected: ~{needed * 8}-{needed * 16} weeks depending on market conditions.")
        print()
        # Still show summary stats for the N events we have
        if n_total >= 1:
            print("CURRENT STATS (pre-certification, N too small for WFT):")
            summary = run_summary(events, timing)
            if summary["status"] == "OK":
                n_use = summary["n"]
                print(f"  Events with fwd2w data: {n_use}")
                print(f"  Pos rate:     {summary['pos_rate_pct']}%")
                print(f"  Avg fwd2w:    {summary['avg_fwd2w_pct']:+.3f}%")
                print(f"  Base rate:    {summary['base_rate_pct']:+.3f}%")
                print(f"  Lift:         {summary['lift_pp']:+.3f}pp")
                if summary["ci_lo_95"] is not None:
                    strad = "YES — CI straddles zero" if summary["ci_straddles_zero"] else "NO — CI above zero"
                    print(f"  95% CI:       [{summary['ci_lo_95']:+.3f}%, {summary['ci_hi_95']:+.3f}%]  straddles_zero={strad}")
                print()
                print("  NOTE: N too small for WFT. Showing descriptive stats only.")
        print("=" * 60)
        return

    # ── N >= 10: run full certification ───────────────────────────────────────
    summary = run_summary(events, timing)
    regimes_n = summary.get("regimes_n", 0)

    print(f"  regimes_n >= {MIN_REGIMES}?       {regimes_n} / {MIN_REGIMES}  {'✅' if regimes_n >= MIN_REGIMES else '❌ BLOCKED'}")
    print(f"  pos_rate >= {MIN_POS_RATE}%?  {summary.get('pos_rate_pct', 0)} / {MIN_POS_RATE}")
    print(f"  avg_fwd > base?        {summary.get('avg_fwd2w_pct', 0):+.3f}% vs {summary.get('base_rate_pct', 0):+.3f}%")
    print()

    if regimes_n < MIN_REGIMES:
        print(f"  STATUS: BLOCKED — regimes_represented={regimes_n}, need {MIN_REGIMES}.")
        print("=" * 60)
        return

    # ── Summary stats ─────────────────────────────────────────────────────────
    print("SUMMARY STATS:")
    print(f"  N (complete fwd2w):  {summary['n']}")
    print(f"  Pos rate:            {summary['pos_rate_pct']}%  (gate: ≥{MIN_POS_RATE}%)")
    print(f"  Avg fwd2w:           {summary['avg_fwd2w_pct']:+.3f}%")
    print(f"  Base rate:           {summary['base_rate_pct']:+.3f}%")
    print(f"  Lift:                {summary['lift_pp']:+.3f}pp")
    if summary["ci_lo_95"] is not None:
        print(f"  95% CI:              [{summary['ci_lo_95']:+.3f}%, {summary['ci_hi_95']:+.3f}%]")
    print()

    # ── WFT ──────────────────────────────────────────────────────────────────
    wft = run_wft(summary["events"], timing)
    print("WALK-FORWARD TEST:")
    print(f"  Folds: {wft['n_folds']}  (seed=first {summary['n']//2} events, step=1)")
    print(f"  Positive folds: {wft['positive_folds']} / {wft['n_folds']}  "
          f"({wft['pos_pct']}%)  (gate: ≥{WFT_MIN_POS_FOLDS}/{wft['n_folds']})")
    if wft.get("avg_fwd2w_pct") is not None:
        print(f"  Avg fwd2w across folds: {wft['avg_fwd2w_pct']:+.3f}%")
    print()
    print("  Fold details:")
    for f in wft.get("fold_results", []):
        ok = "✅" if f["positive"] else "❌"
        print(f"    {ok} {f['test_date']}  fwd2w={f['fwd2w_pct']:+.3f}%  vs_base={f['vs_base']:+.3f}pp  (train_n={f['train_n']})")

    print()

    # ── Final verdict ─────────────────────────────────────────────────────────
    gate_pos_rate = summary["pos_rate_pct"] >= MIN_POS_RATE
    gate_avg_fwd  = summary["avg_fwd2w_pct"] > (summary["base_rate_pct"] or 0)
    gate_wft      = wft["positive_folds"] >= WFT_MIN_POS_FOLDS

    print("CERTIFICATION VERDICT:")
    print(f"  Gate 1 pos_rate >= {MIN_POS_RATE}%:        {'PASS' if gate_pos_rate else 'FAIL'}")
    print(f"  Gate 2 avg_fwd > base_rate:  {'PASS' if gate_avg_fwd else 'FAIL'}")
    print(f"  Gate 3 WFT ≥{WFT_MIN_POS_FOLDS}/{wft['n_folds']} pos folds:   {'PASS' if gate_wft else 'FAIL'}")
    print()
    if gate_pos_rate and gate_avg_fwd and gate_wft:
        print("  ✅ CERTIFIED — RECOVERY signal passes all 3 gates.")
        print("     Production: add RECOVERY to v4_paper_trader.py as full-size entry signal.")
    else:
        failed = [g for g, p in [("pos_rate", gate_pos_rate), ("avg_fwd", gate_avg_fwd), ("WFT", gate_wft)] if not p]
        print(f"  ❌ CONDITIONAL — Failed gates: {failed}")
        print("     Action: continue accumulating events. Rerun at N=15 and N=20.")

    print()
    print("=" * 60)
    print("NOTE: N=1 market cycle. Hypothesis only.")
    print("Production-grade certification requires N>=50 across 3+ cycles.")
    print("=" * 60)


if __name__ == "__main__":
    main()
