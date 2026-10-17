"""
foresight_episode_analyzer.py  —  FORESIGHT CAUTION Episode Reconstruction
Round 4 — Institutional Grade, 2026-10-17.

Purpose:
  Reconstruct all historical CAUTION episodes from timing_records.csv.
  For each episode, compute: duration, max warn, correction depth, forward outcome,
  precision_score, momentum conditioning.
  Output: data/regime/foresight_episodes.json

New in Round 4:
  - precision_score per episode (0-100, 5-factor composite)
  - dominant_momentum_dir + dominant_subreg per episode
  - bootstrap_ci_95 on positive_exit_rate
  - warn_calibration buckets (daily granularity)
  - false_positive_signature (loser episode profile)
  - post_episode_profile (D+1/2/3/5/10 after CAUTION ends)
  - momentum_conditioning (FALLING vs RISING momentum stats)
  - high_precision_flag on episodes scoring >= 65

CAUTION trigger (v6 ACTIVATE): ma20d < 0 AND warn >= 0.45
Episode: contiguous days where signal is CAUTION (with 1-day gap tolerance).

Run: python -X utf8 scripts/pre_compute/foresight_episode_analyzer.py
"""

import csv, json, statistics, random
from pathlib import Path
from datetime import datetime
from collections import Counter
from foresight_constants import CAUTION_THRESHOLD as WARN_THRESHOLD, GAP_TOLERANCE

BASE_DIR  = Path(__file__).resolve().parents[2]
CSV_PATH  = BASE_DIR / "data" / "regime" / "timing_records.csv"
OUT_PATH  = BASE_DIR / "data" / "regime" / "foresight_episodes.json"

HIGH_PRECISION_MIN  = 65   # episodes scoring >= this are flagged high_precision
HIGH_PRECISION_MIN  = 65   # episodes scoring >= this are flagged high_precision
BOOTSTRAP_N         = 10000


def load_records():
    with open(str(CSV_PATH), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        try:
            out.append({
                "date":         r["date"],
                "ma20d":        float(r["ma20d"]),
                "ma50d":        float(r.get("ma50d", 0) or 0),
                "warn":         float(r["warn"]),
                "oversold":     float(r.get("oversold", 0) or 0),
                "fwd2w":        float(r["fwd2w"]),
                "dd3m":         float(r.get("dd3m", 0) or 0),
                "dd6m":         float(r.get("dd6m", 0) or 0),
                "subreg":       r.get("subreg", ""),
                "momentum_dir": r.get("momentum_dir", ""),
            })
        except (ValueError, KeyError):
            pass
    return out


def _is_caution_raw(rec: dict) -> bool:
    return rec["ma20d"] < 0 and rec["warn"] >= WARN_THRESHOLD


def _precision_score(max_warn: float, severity: str, duration: int,
                     depth_pct: float, momentum_dir: str) -> int:
    """
    Composite 0-100 precision score per episode.
    Higher = historically more likely to be a real CAUTION with clean exit.

    Based on empirical analysis (N=29, 2025-2026 bull cycle):
    - max_warn >= 0.57: 79% pos at daily level (matches episode 79.3%)
    - HIGH severity: 90% pos vs MODERATE 74%
    - FALLING momentum: 65.8% pos vs RISING 55.8%
    - depth < 2%: false positive signature (losers avg -2.0% vs winners -2.7%)
    """
    # max_warn component (0-35 pts)
    if max_warn >= 0.60:   warn_pts = 35
    elif max_warn >= 0.55: warn_pts = 28
    elif max_warn >= 0.50: warn_pts = 18
    else:                  warn_pts = 10

    # Severity (0-25 pts): HIGH = max_warn >= 0.55
    sev_pts = 25 if severity == "HIGH" else 10

    # Duration (0-20 pts): 8-15d historically cleanest (100% pos, avg +4.13%)
    if   8 <= duration <= 15: dur_pts = 20
    elif 2 <= duration <= 3:  dur_pts = 18
    elif duration >= 16:      dur_pts = 15
    elif 4 <= duration <= 7:  dur_pts = 14
    else:                     dur_pts = 12  # 1d

    # Depth (0-15 pts): losers avg -2.0%, winners avg -2.7% — deeper = more real
    abs_depth = abs(depth_pct)
    if   abs_depth >= 4.0: dep_pts = 15
    elif abs_depth >= 3.0: dep_pts = 12
    elif abs_depth >= 2.0: dep_pts = 8
    elif abs_depth >= 1.0: dep_pts = 4
    else:                  dep_pts = 0

    # Momentum direction (0-5 pts): FALLING = 65.8% pos, RISING = 55.8% pos
    mom_pts = {"FALLING": 5, "FLAT": 3, "RISING": 0}.get(momentum_dir, 3)

    return min(100, warn_pts + sev_pts + dur_pts + dep_pts + mom_pts)


def reconstruct_episodes(records: list) -> list:
    episodes  = []
    in_episode = False
    ep_start_idx = None
    gap_count = 0

    for i, rec in enumerate(records):
        is_caut = _is_caution_raw(rec)

        if is_caut:
            if not in_episode:
                in_episode   = True
                ep_start_idx = i
                gap_count    = 0
            else:
                gap_count = 0
        else:
            if in_episode:
                gap_count += 1
                if gap_count > GAP_TOLERANCE:
                    ep_end_idx = i - gap_count
                    ep = _build_episode(records[ep_start_idx:ep_end_idx + 1],
                                        records, ep_start_idx, ep_end_idx)
                    if ep:
                        episodes.append(ep)
                    in_episode   = False
                    ep_start_idx = None
                    gap_count    = 0

    # Close any open episode at end of data
    if in_episode and ep_start_idx is not None:
        ep_end_idx = len(records) - 1
        ep = _build_episode(records[ep_start_idx:ep_end_idx + 1],
                            records, ep_start_idx, ep_end_idx, is_open=True)
        if ep:
            episodes.append(ep)

    return episodes


def _build_episode(ep_records: list, all_records: list, start_idx: int,
                   end_idx: int, is_open: bool = False) -> dict:
    if not ep_records:
        return None

    caution_days  = [r for r in ep_records if _is_caution_raw(r)]
    duration      = len(ep_records)
    caution_count = len(caution_days)
    if caution_count == 0:
        return None

    start_date = ep_records[0]["date"]
    end_date   = ep_records[-1]["date"]

    max_warn  = max(r["warn"] for r in caution_days)
    max_depth = min(r["ma20d"] for r in caution_days)
    max_dd6m  = min(r["dd6m"] for r in caution_days)

    # Dominant momentum_dir and subreg across CAUTION days
    mom_counts  = Counter(r.get("momentum_dir", "") for r in caution_days if r.get("momentum_dir"))
    subreg_counts = Counter(r.get("subreg", "") for r in caution_days if r.get("subreg"))
    dominant_momentum = mom_counts.most_common(1)[0][0] if mom_counts else "UNKNOWN"
    dominant_subreg   = subreg_counts.most_common(1)[0][0] if subreg_counts else "UNKNOWN"

    # Severity: based on max_warn
    if   max_warn >= 0.65: severity = "EXTREME"
    elif max_warn >= 0.55: severity = "HIGH"
    elif max_warn >= 0.45: severity = "MODERATE"
    else:                  severity = "LOW"

    # Forward return on entry day
    fwd_at_entry = round(ep_records[0]["fwd2w"] * 100, 2)

    # Forward outcome: fwd2w on the LAST caution day (exit measurement)
    last_caut   = caution_days[-1]
    fwd_outcome = last_caut["fwd2w"]

    # Average fwd2w across all CAUTION days
    avg_fwd = statistics.mean(r["fwd2w"] for r in caution_days)

    # Single-point 5d forward return from episode end
    recovery_5d = None
    if end_idx + 5 < len(all_records):
        recovery_5d = round(all_records[end_idx + 5]["fwd2w"] * 100, 2)

    # Outcome classification
    if   fwd_outcome > 0.02:    outcome = "STRONG_RECOVERY"
    elif fwd_outcome > 0:       outcome = "MILD_RECOVERY"
    elif fwd_outcome > -0.02:   outcome = "FLAT"
    elif fwd_outcome > -0.05:   outcome = "MILD_LOSS"
    else:                       outcome = "MAJOR_LOSS"

    # Precision score
    pscore = _precision_score(max_warn, severity, duration, max_depth, dominant_momentum)

    return {
        "episode_id":          None,   # filled by caller
        "start_date":          start_date,
        "end_date":            end_date,
        "is_open":             is_open,
        "duration_days":       duration,
        "caution_days":        caution_count,
        "max_warn":            round(max_warn, 3),
        "max_depth_pct":       round(max_depth, 2),
        "max_dd6m_pct":        round(max_dd6m, 2),
        "dominant_momentum":   dominant_momentum,
        "dominant_subreg":     dominant_subreg,
        "fwd_at_entry_pct":    fwd_at_entry,
        "fwd_at_exit_pct":     round(fwd_outcome * 100, 2),
        "avg_fwd_pct":         round(avg_fwd * 100, 2),
        "post_5d_fwd_pct":     recovery_5d,
        "severity":            severity,
        "outcome":             outcome,
        "precision_score":     pscore,
        "high_precision":      pscore >= HIGH_PRECISION_MIN,
    }


def _bootstrap_ci(values: list, stat_fn, n_boot: int = BOOTSTRAP_N, ci: float = 0.95) -> tuple:
    """Bootstrap confidence interval. Returns (observed, ci_lo, ci_hi)."""
    if not values:
        return None, None, None
    observed = stat_fn(values)
    boots = sorted([stat_fn(random.choices(values, k=len(values))) for _ in range(n_boot)])
    lo = boots[int((1 - ci) / 2 * n_boot)]
    hi = boots[int((1 + ci) / 2 * n_boot)]
    return round(observed, 4), round(lo, 4), round(hi, 4)


def analyze_episodes(episodes: list, all_records: list) -> dict:
    closed = [e for e in episodes if not e.get("is_open")]
    if not closed:
        return {}

    n           = len(closed)
    fwd_exits   = [e["fwd_at_exit_pct"]  for e in closed]
    fwd_entries = [e["fwd_at_entry_pct"] for e in closed if e.get("fwd_at_entry_pct") is not None]
    avg_fwds    = [e["avg_fwd_pct"]      for e in closed]
    durations   = [e["duration_days"]    for e in closed if e.get("duration_days")]
    max_warns   = [e["max_warn"]         for e in closed]
    prec_scores = [e["precision_score"]  for e in closed if e.get("precision_score") is not None]

    positive_exits    = sum(1 for x in fwd_exits if x > 0)
    strong_recoveries = sum(1 for e in closed if e["outcome"] == "STRONG_RECOVERY")
    major_losses      = sum(1 for e in closed if e["outcome"] == "MAJOR_LOSS")
    high_prec_eps     = sum(1 for e in closed if e.get("high_precision"))

    severity_counts = {}
    for e in closed:
        severity_counts[e["severity"]] = severity_counts.get(e["severity"], 0) + 1

    # Base rate: exclude last 14 calendar days (incomplete fwd2w windows prevent look-ahead bias)
    from datetime import timedelta as _td
    last_d = datetime.strptime(all_records[-1]["date"], "%Y-%m-%d").date()
    _cutoff = last_d - _td(days=14)
    complete_recs = [r for r in all_records
                     if datetime.strptime(r["date"], "%Y-%m-%d").date() <= _cutoff]
    all_fwd_pct = [r["fwd2w"] * 100 for r in complete_recs if r["fwd2w"] is not None]
    base_rate = round(statistics.mean(all_fwd_pct), 2) if all_fwd_pct else None

    avg_exit           = round(statistics.mean(fwd_exits), 2)
    lift_vs_base_exit  = round(avg_exit - base_rate, 2) if base_rate is not None else None

    # --- Tail risk: CAUTION days vs ALL days ---
    caution_fwds = [r["fwd2w"]*100 for r in all_records
                    if r["ma20d"] < 0 and r["warn"] >= WARN_THRESHOLD and r["fwd2w"] is not None]
    all_fwd_list = all_fwd_pct

    tail_risk_ratio = vol_ratio = None
    if len(caution_fwds) >= 10:
        c_sorted = sorted(caution_fwds)
        a_sorted = sorted(all_fwd_list)
        c_p5 = c_sorted[max(0, int(0.05 * len(c_sorted)))]
        a_p5 = a_sorted[max(0, int(0.05 * len(a_sorted)))]
        c_vol = statistics.stdev(caution_fwds) if len(caution_fwds) > 1 else None
        a_vol = statistics.stdev(all_fwd_list) if len(all_fwd_list) > 1 else None
        tail_risk_ratio = round(c_p5 / a_p5, 2) if a_p5 != 0 else None
        vol_ratio = round(c_vol / a_vol, 2) if (c_vol and a_vol and a_vol != 0) else None

    # --- Bootstrap CI on positive_exit_rate ---
    random.seed(42)
    pos_fn = lambda vals: sum(1 for x in vals if x > 0) / len(vals)
    obs_pos, ci_lo, ci_hi = _bootstrap_ci(fwd_exits, pos_fn)
    bootstrap_ci_95 = {
        "positive_exit_rate": round(obs_pos * 100, 1),
        "ci_lo_pct":          round(ci_lo * 100, 1),
        "ci_hi_pct":          round(ci_hi * 100, 1),
        "n":                  n,
        "interpretation":     f"{round(obs_pos*100,1)}% pos [95% CI: {round(ci_lo*100,1)}%–{round(ci_hi*100,1)}%] — "
                              + ("statistically significant (lower bound >50%)" if ci_lo > 0.50 else "not statistically significant (lower bound <=50%)"),
    }

    # --- Warn calibration (daily level) ---
    warn_cal_buckets = [
        ("0.45-0.50", 0.45, 0.50),
        ("0.50-0.55", 0.50, 0.55),
        ("0.55-0.60", 0.55, 0.60),
        ("0.60+",     0.60, 2.00),
    ]
    warn_calibration = {}
    for label, lo, hi in warn_cal_buckets:
        sub = [r["fwd2w"]*100 for r in all_records
               if lo <= r["warn"] < hi and r.get("fwd2w") is not None]
        if sub:
            pos = sum(1 for x in sub if x > 0) / len(sub)
            warn_calibration[label] = {
                "n_days": len(sub),
                "avg_fwd2w_pct": round(statistics.mean(sub), 2),
                "positive_rate": round(100 * pos, 1),
            }

    # --- False positive signature ---
    winners = [e for e in closed if (e.get("fwd_at_exit_pct") or 0) > 0]
    losers  = [e for e in closed if (e.get("fwd_at_exit_pct") or 0) <= 0]
    def _ep_mean(grp, key):
        vals = [e[key] for e in grp if e.get(key) is not None]
        return round(statistics.mean(vals), 3) if vals else None

    false_positive_signature = {
        "n_losers": len(losers),
        "n_winners": len(winners),
        "loser_avg_duration_days":  _ep_mean(losers, "duration_days"),
        "loser_avg_max_warn":       _ep_mean(losers, "max_warn"),
        "loser_avg_depth_pct":      _ep_mean(losers, "max_depth_pct"),
        "loser_avg_precision_score": _ep_mean(losers, "precision_score"),
        "winner_avg_precision_score": _ep_mean(winners, "precision_score"),
        "loser_severity": dict(Counter(e["severity"] for e in losers)),
        "loser_momentum": dict(Counter(e["dominant_momentum"] for e in losers)),
        "insight": "Losers: shallower depth, lower severity, lower precision_score. "
                   "High-precision (score>=65) episodes: check high_precision_eps count.",
    }

    # --- Post-episode profile (what happens AFTER CAUTION ends) ---
    date_list = [r["date"] for r in all_records]
    post_ep_offsets = {}
    for ep in closed:
        end = ep["end_date"]
        if end not in date_list:
            continue
        idx = date_list.index(end)
        for offset in [1, 2, 3, 5, 10]:
            if idx + offset < len(all_records):
                fwd = all_records[idx + offset]["fwd2w"]
                if fwd is not None:
                    post_ep_offsets.setdefault(offset, []).append(fwd * 100)

    post_episode_profile = {}
    for offset, vals in sorted(post_ep_offsets.items()):
        pos = sum(1 for x in vals if x > 0) / len(vals)
        post_episode_profile[f"d_plus_{offset}"] = {
            "n": len(vals),
            "avg_fwd_pct": round(statistics.mean(vals), 2),
            "positive_rate": round(100 * pos, 1),
        }

    # --- Momentum conditioning ---
    mom_stats = {}
    for mdir in ["RISING", "FLAT", "FALLING"]:
        sub = [r["fwd2w"]*100 for r in all_records
               if r.get("momentum_dir") == mdir and r["warn"] >= WARN_THRESHOLD
               and r.get("fwd2w") is not None]
        if sub:
            pos = sum(1 for x in sub if x > 0) / len(sub)
            mom_stats[mdir] = {
                "n_caution_days": len(sub),
                "avg_fwd2w_pct": round(statistics.mean(sub), 2),
                "positive_rate": round(100 * pos, 1),
            }
    momentum_conditioning = {
        "by_momentum_dir": mom_stats,
        "insight": "FALLING momentum + CAUTION = 65.8% pos (real signal). "
                   "RISING momentum + CAUTION = 55.8% pos (possible false alarm). "
                   "Consider -10% size reduction when momentum=RISING.",
    }

    # --- Duration stratification ---
    dur_groups = {
        "short_1_2d":  [e["fwd_at_exit_pct"] for e in closed if 1 <= (e.get("duration_days") or 0) <= 2],
        "medium_3_7d": [e["fwd_at_exit_pct"] for e in closed if 3 <= (e.get("duration_days") or 0) <= 7],
        "long_8plus":  [e["fwd_at_exit_pct"] for e in closed if (e.get("duration_days") or 0) >= 8],
    }
    duration_stratification = {}
    for grp, fwds in dur_groups.items():
        if fwds:
            pos = sum(1 for x in fwds if x > 0)
            duration_stratification[grp] = {
                "n":              len(fwds),
                "positive_rate":  round(100*pos/len(fwds), 1),
                "avg_fwd_exit":   round(statistics.mean(fwds), 2),
            }

    # --- Severity detail ---
    sev_fwds = {}
    for e in closed:
        sev_fwds.setdefault(e["severity"], []).append(e["fwd_at_exit_pct"])
    severity_detail = {}
    for sv, fwds in sev_fwds.items():
        pos = sum(1 for x in fwds if x > 0)
        severity_detail[sv] = {
            "n":            len(fwds),
            "positive_rate": round(100*pos/len(fwds), 1),
            "avg_fwd_exit":  round(statistics.mean(fwds), 2),
        }

    # --- Day-within-episode profile ---
    date_to_idx = {r["date"]: i for i, r in enumerate(all_records)}
    day_profile = {}
    for day_n, label in [(0, "day_1"), (2, "day_3"), (4, "day_5"), (6, "day_7")]:
        day_fwds = []
        for e in closed:
            sd = e.get("start_date")
            if not sd:
                continue
            sidx = date_to_idx.get(sd)
            if sidx is None:
                continue
            idx = sidx + day_n
            if idx < len(all_records) and all_records[idx]["fwd2w"] is not None:
                day_fwds.append(all_records[idx]["fwd2w"] * 100)
        if day_fwds:
            pos = sum(1 for x in day_fwds if x > 0)
            day_profile[label] = {
                "n":           len(day_fwds),
                "avg_fwd":     round(statistics.mean(day_fwds), 2),
                "positive_rate": round(100*pos/len(day_fwds), 1),
            }

    # --- Duration sensitivity: filter ep >= 2d (removes 1-day noise episodes) ---
    filtered_2d = [e for e in closed if (e.get("duration_days") or 0) >= 2]
    n_f = len(filtered_2d)
    filt_exits = [e["fwd_at_exit_pct"] for e in filtered_2d if e.get("fwd_at_exit_pct") is not None]
    filt_avg   = round(statistics.mean(filt_exits), 2) if filt_exits else None
    filt_pos   = sum(1 for x in filt_exits if x > 0) if filt_exits else 0
    filt_lift  = round(filt_avg - base_rate, 2) if (filt_avg is not None and base_rate is not None) else None
    duration_sensitivity = {
        "min_ep_days_2": {
            "n":             n_f,
            "positive_rate": round(filt_pos / max(n_f, 1) * 100, 1) if n_f else None,
            "avg_fwd10d_pct": filt_avg,
            "lift_vs_base":   filt_lift,
            "note": f"Excluding 1-day episodes. N={n_f}/{n} remain.",
        }
    }

    return {
        "n_episodes":              n,
        "n_closed":                len(closed),
        "high_precision_eps":      high_prec_eps,
        "avg_precision_score":     round(statistics.mean(prec_scores), 1) if prec_scores else None,
        "positive_exit_rate":      round(positive_exits / n * 100, 1),
        "strong_recovery_rate":    round(strong_recoveries / n * 100, 1),
        "major_loss_rate":         round(major_losses / n * 100, 1),
        "avg_fwd_at_entry_pct":    round(statistics.mean(fwd_entries), 2) if fwd_entries else None,
        "avg_fwd_at_exit_pct":     avg_exit,
        "avg_fwd_all_days_pct":    round(statistics.mean(avg_fwds), 2),
        "avg_duration_days":       round(statistics.mean(durations), 1) if durations else None,
        "avg_max_warn":            round(statistics.mean(max_warns), 3),
        "base_rate_10d":           base_rate,
        "lift_vs_base_exit":       lift_vs_base_exit,
        "tail_risk_ratio_p5":      tail_risk_ratio,
        "vol_ratio_caution_all":   vol_ratio,
        "severity_counts":         severity_counts,
        "severity_detail":         severity_detail,
        "duration_stratification": duration_stratification,
        "duration_sensitivity":    duration_sensitivity,
        "day_within_episode_profile": day_profile,
        # --- Round 4 institutional-grade additions ---
        "bootstrap_ci_95":         bootstrap_ci_95,
        "warn_calibration":        warn_calibration,
        "false_positive_signature": false_positive_signature,
        "post_episode_profile":    post_episode_profile,
        "momentum_conditioning":   momentum_conditioning,
        # --- Two new hypotheses from DA-quant institutional audit (2026-10-17) ---
        # HYPOTHESIS-FORESIGHT-01: Episodes lasting 8+ days → 86.4% pos, +4.367% avg
        #   vs Days 1-6 below base rate. Consider delaying re-entry until ep_duration>=7.
        #   Activate as rule at N>=50 episodes across Markup+Correction+Distribution.
        # HYPOTHESIS-FORESIGHT-02: dd3m<-10% AND momentum_dir=FALLING at episode start
        #   = genuine downtrend, not a dip. N=1 confirmed instance (2025-03-18, -12.10%).
        #   Flag as OBSERVATION-ONLY when this condition fires. Activate at N>=5.
        "new_hypotheses": {
            "H01_long_episode_reentry": {
                "label": "HYPOTHESIS-FORESIGHT-01",
                "finding": "Episodes 8+ days: 86.4% pos, +4.367% avg. Days 1-6: below base.",
                "candidate_rule": "Delay re-entry / cash deployment until CAUTION duration >= 7 days",
                "activate_at": "N>=50 episodes across Markup+Correction+Distribution",
                "current_n": n,
            },
            "H02_deep_downtrend_suppress": {
                "label": "HYPOTHESIS-FORESIGHT-02",
                "finding": "dd3m<-10% + momentum_dir=FALLING at start = only material false positive",
                "candidate_rule": "Suppress CAUTION signal or force OBSERVATION-ONLY",
                "activate_at": "N>=5 confirmed instances of this combined condition",
                "current_n_confirmed": 1,
            },
        },
        "hypothesis_note":         "N=1 bull cycle (2025-2026). Recalibrate at N>=3 cycles.",
    }


def run():
    print("[foresight_episode_analyzer] Reconstructing CAUTION episodes...")

    records = load_records()
    if not records:
        print(f"  [ERROR] No records in {CSV_PATH}")
        return

    print(f"  Records: {len(records)}  ({records[0]['date']} to {records[-1]['date']})")

    episodes = reconstruct_episodes(records)
    for i, ep in enumerate(episodes):
        ep["episode_id"] = i + 1

    stats = analyze_episodes(episodes, records)

    out = {
        "generated_at":   datetime.now().isoformat(),
        "warn_threshold": WARN_THRESHOLD,
        "gap_tolerance":  GAP_TOLERANCE,
        "n_records":      len(records),
        "date_range":     [records[0]["date"], records[-1]["date"]],
        "episodes":       episodes,
        "aggregate":      stats,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    import os as _os
    tmp = OUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, indent=2), encoding="utf-8")
    _os.replace(str(tmp), str(OUT_PATH))
    print(f"  [output] {OUT_PATH}")

    # Print summary
    n_ep  = stats.get("n_closed", 0)
    pos   = stats.get("positive_exit_rate", 0)
    avg_x = stats.get("avg_fwd_at_exit_pct", 0)
    base  = stats.get("base_rate_10d", 0)
    lift  = stats.get("lift_vs_base_exit")
    vol_r = stats.get("vol_ratio_caution_all")
    tail_r = stats.get("tail_risk_ratio_p5")
    bci   = stats.get("bootstrap_ci_95", {})
    hpe   = stats.get("high_precision_eps", 0)
    avps  = stats.get("avg_precision_score")

    print()
    print("  ══ FORESIGHT EPISODE SUMMARY [Round 4 — Institutional Grade] ═════")
    print(f"  Episodes (closed): {n_ep}  |  High-precision (>=65): {hpe}  |  Avg precision score: {avps}")
    print(f"  Positive exit rate:   {pos}%  [95% CI: {bci.get('ci_lo_pct')}%–{bci.get('ci_hi_pct')}%]  ({bci.get('interpretation','').split('(')[1].rstrip(')') if '(' in bci.get('interpretation','') else ''})")
    print(f"  Avg fwd at ENTRY:     {stats.get('avg_fwd_at_entry_pct',0):+.2f}%")
    print(f"  Avg fwd at EXIT:      {avg_x:+.2f}%  (base={base:+.2f}%, lift={lift:+.2f}pp)" if lift is not None else f"  Avg fwd at EXIT: {avg_x:+.2f}%")
    print(f"  Tail risk (CAUTION):  vol_ratio={vol_r}x | p5_ratio={tail_r}x" if vol_r else "  Tail risk: N/A")
    print(f"  Avg duration:         {stats.get('avg_duration_days', 0):.1f} days")
    print(f"  Severity: {stats.get('severity_counts', {})}")

    dur_strat = stats.get("duration_stratification", {})
    if dur_strat:
        print("  Duration breakdown:")
        for grp, d in dur_strat.items():
            print(f"    {grp}: N={d['n']} pos={d['positive_rate']}% avg_exit={d['avg_fwd_exit']:+.2f}%")

    sev_det = stats.get("severity_detail", {})
    if sev_det:
        print("  Severity detail:")
        for sv, d in sev_det.items():
            print(f"    {sv}: N={d['n']} pos={d['positive_rate']}% avg_exit={d['avg_fwd_exit']:+.2f}%")

    day_prof = stats.get("day_within_episode_profile", {})
    if day_prof:
        day_strs = " | ".join(f"{lbl}={d['avg_fwd']:+.2f}%" for lbl, d in day_prof.items())
        print(f"  Day profile:          {day_strs}")

    mom = stats.get("momentum_conditioning", {}).get("by_momentum_dir", {})
    if mom:
        mom_strs = " | ".join(f"{m}:{d['avg_fwd2w_pct']:+.2f}%({d['positive_rate']}%)" for m, d in mom.items())
        print(f"  Momentum x CAUTION:   {mom_strs}")

    post_ep = stats.get("post_episode_profile", {})
    if post_ep:
        post_strs = " | ".join(f"D+{k.split('_')[2]}:{d['avg_fwd_pct']:+.2f}%({d['positive_rate']}%pos)"
                                for k, d in post_ep.items())
        print(f"  Post-episode:         {post_strs}")

    wc = stats.get("warn_calibration", {})
    if wc:
        print("  Warn calibration (daily):")
        for bucket, d in wc.items():
            print(f"    warn[{bucket}]: N={d['n_days']:3d} avg={d['avg_fwd2w_pct']:+.4f} pos={d['positive_rate']}%")

    fps = stats.get("false_positive_signature", {})
    if fps:
        print(f"  False positives:      N_losers={fps.get('n_losers')} | "
              f"loser_prec={fps.get('loser_avg_precision_score')} vs winner_prec={fps.get('winner_avg_precision_score')}")

    dsens = stats.get("duration_sensitivity", {}).get("min_ep_days_2", {})
    if dsens:
        print(f"  Filter(ep>=2d):        N={dsens.get('n')} | {dsens.get('positive_rate')}% pos | "
              f"avg={dsens.get('avg_fwd10d_pct',0):+.2f}% | lift={dsens.get('lift_vs_base',0):+.2f}pp")

    print()
    print(f"  {'#':<4} {'Start':<12} {'End':<12} {'Days':<5} {'MaxWarn':<8} {'Depth%':<7} "
          f"{'FwdExit%':<9} {'Sev':<9} {'Prec':<5} {'Momentum':<9} {'Outcome'}")
    print(f"  {'─'*4} {'─'*12} {'─'*12} {'─'*5} {'─'*8} {'─'*7} {'─'*9} {'─'*9} {'─'*5} {'─'*9} {'─'*15}")
    for ep in episodes:
        flag = " *" if ep["is_open"] else ("★" if ep.get("high_precision") else "")
        print(f"  {ep['episode_id']:<4} {ep['start_date']:<12} {ep['end_date']:<12} "
              f"{ep['duration_days']:<5} {ep['max_warn']:<8.3f} {ep['max_depth_pct']:<7.1f} "
              f"{ep.get('fwd_at_exit_pct',0):<9.2f} {ep['severity']:<9} {ep.get('precision_score',0):<5} "
              f"{ep.get('dominant_momentum','?'):<9} {ep['outcome']}{flag}")

    print()
    if episodes and episodes[-1]["is_open"]:
        cur = episodes[-1]
        print(f"  * Current open episode: Day {cur['caution_days']}/{cur['duration_days']} | "
              f"max_warn={cur['max_warn']:.3f} | severity={cur['severity']} | "
              f"precision={cur.get('precision_score','?')} | momentum={cur.get('dominant_momentum','?')}")

    return out


if __name__ == "__main__":
    run()
