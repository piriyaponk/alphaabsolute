"""
backtest_breadth_recovery.py — FORESIGHT Recovery Signal Backtest v1

PURPOSE:
  RECOVERY is the "all clear" signal after a CAUTION episode — tells the system to
  return size_modifier from 0.75 back to 1.0. Currently N=1 (2025-01-03), HYPOTHESIS.

  Unlike CAUTION/TOPPING, Method A IS applicable to RECOVERY:
  - RECOVERY fires AFTER a confirmed bottom, during early recovery
  - We WANT forward returns to be positive after RECOVERY
  - Method A (is fwd return higher than baseline?) is the CORRECT test

RECOVERY PROXY DEFINITION (QQQ-native, computable back to 2019):
  A recovery episode starts when, after CAUTION:
  1. up_volume_ratio_15d > 0.53 (net buying returning — mirror of CAUTION 0.47 threshold)
  2. QQQ price > 20-day low by >= 3% (confirming trough has passed)
  Both conditions must hold for >= 2 consecutive days (avoids false flickers)

CAUTION PROXY (carried from backtest_breadth_bottom.py):
  up_volume_ratio_15d < 0.47

Walk-Forward Windows:
  W1: 2019-01-01 → 2020-12-31  (COVID crash + recovery)
  W2: 2021-01-01 → 2022-12-31  (Bear market + recovery)
  W3: 2023-01-01 → 2026-10-18  (Tariff crash + recovery)

Callers: standalone research script (not wired to pipeline — same as backtest_breadth_bottom.py)
Data read: data/ohlcv.db (ohlcv table, ticker=QQQ, date/close/volume)
Data written: output/backtest_breadth_recovery_YYMMDD.md

Evaluation methods:
  Method A (applicable): After RECOVERY fires, is fwd 10d return > baseline?
    PASS: mean > baseline by >1pp AND positive_rate > 65%
  Method B-ATR: Does RECOVERY fire within 30 days AFTER a confirmed trough?

Production criterion:
  RECOVERY proxy PASS = Method A passes >= 2/3 windows
"""
import sys
import sqlite3
from pathlib import Path
from datetime import date
import math

sys.stdout.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OHLCV_DB     = PROJECT_ROOT / "data" / "ohlcv.db"
OUTPUT_DIR   = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TODAY       = date.today().strftime("%y%m%d")
OUTPUT_FILE = OUTPUT_DIR / f"backtest_breadth_recovery_{TODAY}.md"

WFT_WINDOWS = [
    ("W1", "2019-01-01", "2020-12-31", "COVID crash Mar 2020 + recovery May 2020"),
    ("W2", "2021-01-01", "2022-12-31", "Bear market 2022 + recovery Oct 2022"),
    ("W3", "2023-01-01", "2026-10-18", "Tariff crash Apr 2025 + recovery"),
]

CAUTION_UVOL_THRESH   = 0.47
RECOVERY_UVOL_THRESH  = 0.53
RECOVERY_PRICE_LIFT   = 0.03
RECOVERY_CONFIRM_DAYS = 2
FORWARD_DAYS          = 10
TROUGH_DRAWDOWN       = 0.08
TROUGH_RECOVERY_PCT   = 0.08
TROUGH_LOOKFWD        = 40
SIGNAL_AFTER_DAYS     = 30


def _load_qqq(start, end):
    conn = sqlite3.connect(str(OHLCV_DB))
    rows = conn.execute("""
        SELECT date, close, volume FROM ohlcv
        WHERE ticker='QQQ' AND date >= ? AND date <= ?
        ORDER BY date
    """, (start, end)).fetchall()
    conn.close()
    return [(r[0], r[1], r[2]) for r in rows if r[1] is not None]


def _compute_uvol(qqq_rows):
    result = {}
    closes  = [r[1] for r in qqq_rows]
    volumes = [r[2] for r in qqq_rows]
    dates   = [r[0] for r in qqq_rows]
    for i in range(1, len(qqq_rows)):
        start_i   = max(0, i - 14)
        total_vol = sum(volumes[j] for j in range(start_i, i + 1) if volumes[j])
        up_vol    = sum(volumes[j] for j in range(start_i, i + 1)
                       if volumes[j] and j > 0 and closes[j] > closes[j-1])
        result[dates[i]] = up_vol / total_vol if total_vol > 0 else 0.5
    return result


def _compute_rolling_low(closes, dates, n=20):
    result = {}
    for i in range(n - 1, len(closes)):
        result[dates[i]] = min(closes[max(0, i - n + 1): i + 1])
    return result


def _find_confirmed_troughs(qqq_rows):
    closes = [r[1] for r in qqq_rows]
    dates  = [r[0] for r in qqq_rows]
    n      = len(closes)
    troughs = []
    for i in range(20, n):
        prior_peak = max(closes[max(0, i - 252): i])
        drawdown   = (closes[i] - prior_peak) / prior_peak
        if drawdown <= -TROUGH_DRAWDOWN:
            future = closes[i: min(n, i + TROUGH_LOOKFWD)]
            if future and (max(future) - closes[i]) / closes[i] >= TROUGH_RECOVERY_PCT:
                local_min = min(closes[max(0, i - 5): min(n, i + 6)])
                if closes[i] <= local_min:
                    troughs.append(dates[i])
    deduped, last_i = [], -100
    for t in troughs:
        t_i = dates.index(t)
        if t_i - last_i > TROUGH_LOOKFWD:
            deduped.append(t)
            last_i = t_i
    return deduped


def _build_state_series(qqq_rows, uvol_map):
    closes = [r[1] for r in qqq_rows]
    dates  = [r[0] for r in qqq_rows]
    rolling_low = _compute_rolling_low(closes, dates, n=20)

    states  = {}
    state   = "NEUTRAL"
    confirm = 0

    for i, d in enumerate(dates):
        uvol  = uvol_map.get(d, 0.5)
        close = closes[i]
        low20 = rolling_low.get(d, close)
        price_lifted = close > low20 * (1 + RECOVERY_PRICE_LIFT)

        if state == "NEUTRAL":
            if uvol < CAUTION_UVOL_THRESH:
                state   = "CAUTION"
                confirm = 0
        elif state == "CAUTION":
            if uvol > RECOVERY_UVOL_THRESH and price_lifted:
                confirm += 1
                if confirm >= RECOVERY_CONFIRM_DAYS:
                    state   = "RECOVERY"
                    confirm = 0
            elif uvol >= CAUTION_UVOL_THRESH:
                state   = "NEUTRAL"
                confirm = 0
            else:
                confirm = 0
        elif state == "RECOVERY":
            if uvol < CAUTION_UVOL_THRESH:
                state   = "CAUTION"
                confirm = 0
            elif uvol < RECOVERY_UVOL_THRESH:
                state   = "NEUTRAL"
                confirm = 0

        states[d] = state

    return states


def method_a_returns(window_name, qqq_rows, states):
    dates  = [r[0] for r in qqq_rows]
    closes = [r[1] for r in qqq_rows]
    n      = len(dates)

    buckets = {"CAUTION": [], "RECOVERY": [], "NEUTRAL": []}
    for i in range(n - FORWARD_DAYS):
        d     = dates[i]
        state = states.get(d, "NEUTRAL")
        fwd   = (closes[i + FORWARD_DAYS] - closes[i]) / closes[i] * 100
        buckets[state].append(fwd)

    results = {}
    for s, vals in buckets.items():
        if not vals:
            results[s] = {"n": 0, "mean": 0, "pos_rate": 0, "std": 0}
            continue
        mean     = sum(vals) / len(vals)
        pos_rate = sum(1 for v in vals if v > 0) / len(vals)
        var      = sum((v - mean)**2 for v in vals) / max(1, len(vals) - 1)
        results[s] = {"n": len(vals), "mean": round(mean, 2),
                      "pos_rate": round(pos_rate * 100, 1), "std": round(math.sqrt(var), 2)}

    rec  = results.get("RECOVERY", {})
    neut = results.get("NEUTRAL",  {})
    lift = rec.get("mean", 0) - neut.get("mean", 0)
    passes = (lift > 1.0 and rec.get("pos_rate", 0) > 65 and rec.get("n", 0) > 0)

    t_stat, p_approx = "N/A", "N/A"
    if rec.get("n", 0) > 1 and neut.get("n", 0) > 1:
        nr, nn = rec["n"], neut["n"]
        vr, vn = rec["std"]**2, neut["std"]**2
        se = math.sqrt(vr / nr + vn / nn)
        if se > 0:
            t = (rec["mean"] - neut["mean"]) / se
            t_stat = round(t, 2)
            if abs(t) > 3.3:    p_approx = "< 0.001"
            elif abs(t) > 2.6:  p_approx = "< 0.01"
            elif abs(t) > 1.96: p_approx = "< 0.05"
            elif abs(t) > 1.65: p_approx = "< 0.10"
            else:               p_approx = f"~{min(0.99, 0.20 + 0.10*(2.0 - abs(t))):.2f}"

    return {
        "window": window_name, "caution": results.get("CAUTION"),
        "recovery": results.get("RECOVERY"), "neutral": results.get("NEUTRAL"),
        "lift_pp": round(lift, 2), "t_stat": t_stat, "p_approx": p_approx, "passes": passes,
    }


def method_b_atr(window_name, qqq_rows, states):
    troughs = _find_confirmed_troughs(qqq_rows)
    dates   = [r[0] for r in qqq_rows]
    detected = 0
    trough_results = []
    for trough in troughs:
        if trough not in dates:
            continue
        t_i = dates.index(trough)
        window_end   = min(len(dates), t_i + SIGNAL_AFTER_DAYS)
        window_dates = dates[t_i: window_end]
        fired = any(states.get(d) == "RECOVERY" for d in window_dates)
        if fired:
            detected += 1
        trough_results.append({"trough": trough, "recovery_fired": fired})
    n = len(troughs)
    det_rate = detected / n if n > 0 else 0.0
    return {
        "window": window_name, "n_troughs": n, "detected": detected,
        "detection_rate_pct": round(det_rate * 100, 1), "troughs": trough_results,
        "passes": det_rate > 0.60 and n >= 1,
    }


def recovery_episode_stats(qqq_rows, states):
    dates  = [r[0] for r in qqq_rows]
    closes = [r[1] for r in qqq_rows]
    n      = len(dates)
    onsets, prev = [], "NEUTRAL"
    for i, d in enumerate(dates):
        s = states.get(d, "NEUTRAL")
        if s == "RECOVERY" and prev != "RECOVERY":
            onsets.append(i)
        prev = s
    results = []
    for i in onsets:
        fwd2w = (closes[min(n-1, i+10)] - closes[i]) / closes[i] * 100 if i + 10 < n else None
        fwd4w = (closes[min(n-1, i+20)] - closes[i]) / closes[i] * 100 if i + 20 < n else None
        results.append({"date": dates[i],
                        "fwd2w": round(fwd2w, 2) if fwd2w is not None else None,
                        "fwd4w": round(fwd4w, 2) if fwd4w is not None else None})
    return results


def run():
    lines = []
    def out(s=""):
        lines.append(s)
        print(s)

    out("# FORESIGHT Recovery Signal Backtest v1")
    out(f"**Date:** {date.today().isoformat()}")
    out()
    out("## Why Method A IS Applicable to RECOVERY")
    out()
    out("CAUTION and TOPPING are leading indicators (fire BEFORE the event) → Method A fails.")
    out("RECOVERY fires AFTER a confirmed trough, signaling re-deployment → Method A is correct.")
    out("A RECOVERY signal that doesn't predict positive forward returns is broken.")
    out()
    out("## Recovery Proxy Definition")
    out()
    out("- **CAUTION_PROXY:** up_vol_15d < 0.47")
    out(f"- **RECOVERY_PROXY:** After CAUTION → up_vol_15d > {RECOVERY_UVOL_THRESH} "
        f"AND price > 20d_low × {1+RECOVERY_PRICE_LIFT:.2f}, held {RECOVERY_CONFIRM_DAYS}+ days")
    out()
    out("---")
    out()
    out("## Results by Window")
    out()

    all_a, all_b, all_episodes = {}, {}, {}

    for wname, wstart, wend, wdesc in WFT_WINDOWS:
        qqq = _load_qqq(wstart, wend)
        if len(qqq) < 50:
            out(f"### {wname}: ⚪ INSUFFICIENT DATA")
            all_a[wname] = None; all_b[wname] = None; continue

        uvol   = _compute_uvol(qqq)
        states = _build_state_series(qqq, uvol)
        sc = {"CAUTION": 0, "RECOVERY": 0, "NEUTRAL": 0}
        for s in states.values():
            sc[s] = sc.get(s, 0) + 1

        out(f"### {wname}: {wstart} → {wend}")
        out(f"*{wdesc}*")
        out()
        out(f"State distribution: CAUTION={sc['CAUTION']}d | RECOVERY={sc['RECOVERY']}d | NEUTRAL={sc['NEUTRAL']}d")
        out()

        episodes = recovery_episode_stats(qqq, states)
        all_episodes[wname] = episodes
        if episodes:
            fwd2w_vals = [e["fwd2w"] for e in episodes if e["fwd2w"] is not None]
            pos2w = sum(1 for v in fwd2w_vals if v > 0)
            avg2w = sum(fwd2w_vals) / len(fwd2w_vals) if fwd2w_vals else 0
            out(f"Recovery onsets (N={len(episodes)}):")
            for e in episodes:
                sym = "✅" if (e["fwd2w"] or 0) > 0 else "❌"
                fwd4w_str = f"{e['fwd4w']:+.2f}%" if e["fwd4w"] is not None else "N/A"
                out(f"  {e['date']}: fwd2w={e['fwd2w']:+.2f}% | fwd4w={fwd4w_str}  {sym}")
            if fwd2w_vals:
                out(f"  → {pos2w}/{len(fwd2w_vals)} positive = "
                    f"{round(pos2w/len(fwd2w_vals)*100,0):.0f}% | avg = {avg2w:+.2f}%")
        else:
            out("Recovery onsets: NONE")
        out()

        a = method_a_returns(wname, qqq, states)
        b = method_b_atr(wname, qqq, states)
        all_a[wname] = a
        all_b[wname] = b

    out("---")
    out()
    out("## Method A — Forward Returns by State (fwd10d)")
    out()
    out("| Window | State | N | Mean fwd10d | Pos% | Lift vs Neutral | p | PASS? |")
    out("|--------|-------|---|-------------|------|-----------------|---|-------|")
    passes_a = 0
    for wname, _, _, _ in WFT_WINDOWS:
        a = all_a.get(wname)
        if not a:
            out(f"| {wname} | — | — | — | — | — | — | ⚪ |")
            continue
        for sk, label in [("caution","CAUTION"), ("recovery","RECOVERY"), ("neutral","NEUTRAL")]:
            s = a.get(sk, {})
            if not s or s["n"] == 0:
                continue
            lift_s = f"{a['lift_pp']:+.2f}pp" if sk == "recovery" else "—"
            p_s    = a["p_approx"]             if sk == "recovery" else "—"
            ps     = ("✅" if a["passes"] else "❌") if sk == "recovery" else "—"
            out(f"| {wname} | {label} | {s['n']} | {s['mean']:+.2f}% | {s['pos_rate']:.0f}% | {lift_s} | {p_s} | {ps} |")
        out("| | | | | | | | |")
        if a and a["passes"]:
            passes_a += 1

    out()
    out(f"**Method A: {passes_a}/3 windows pass** (criterion: RECOVERY mean > NEUTRAL by >1pp, pos>65%)")
    out()

    out("## Method B-ATR — Recovery After Confirmed Troughs")
    out()
    out("| Window | N Troughs | Detected | Rate | PASS? |")
    out("|--------|-----------|----------|------|-------|")
    passes_b = 0
    for wname, _, _, _ in WFT_WINDOWS:
        b = all_b.get(wname)
        if not b:
            out(f"| {wname} | — | — | — | ⚪ |")
            continue
        sym = "✅" if b["passes"] else ("⚪" if b["n_troughs"] == 0 else "❌")
        out(f"| {wname} | {b['n_troughs']} | {b['detected']} | {b['detection_rate_pct']}% | {sym} |")
        for t in b.get("troughs", []):
            fired = "✅" if t["recovery_fired"] else "❌"
            out(f"|  | {t['trough']} | | | {fired} |")
        if b["passes"]:
            passes_b += 1

    out()
    out(f"**Method B-ATR: {passes_b}/3 windows pass**")
    out()

    out("---")
    out()
    out("## Certification Verdict")
    out()

    all_fwd2w = [e["fwd2w"] for eps in all_episodes.values()
                 for e in eps if e["fwd2w"] is not None]
    total_onsets = sum(len(eps) for eps in all_episodes.values())
    pos_all  = sum(1 for v in all_fwd2w if v > 0) if all_fwd2w else 0
    avg_all  = sum(all_fwd2w) / len(all_fwd2w) if all_fwd2w else 0
    pos_rate_all = pos_all / max(1, len(all_fwd2w)) * 100

    out(f"Pooled recovery onsets: N={total_onsets}")
    if all_fwd2w:
        out(f"Pooled positive fwd2w: {pos_all}/{len(all_fwd2w)} = {pos_rate_all:.0f}%")
        out(f"Pooled mean fwd2w: {avg_all:+.2f}%")
    out()

    if passes_a >= 2 and passes_b >= 2:
        status = "✅ PRODUCTION PROXY — Method A ≥2/3 AND B-ATR ≥2/3"
    elif passes_a >= 2:
        status = "CONDITIONAL — Method A ≥2/3 (B-ATR below threshold)"
    elif passes_b >= 2:
        status = "CONDITIONAL — B-ATR ≥2/3 (Method A marginal)"
    elif total_onsets >= 3 and pos_rate_all >= 65:
        status = f"CONDITIONAL — Strong pooled stats (N={total_onsets}, {pos_rate_all:.0f}% pos) but <2/3 windows"
    else:
        status = "HYPOTHESIS — Insufficient evidence"

    out(f"**RECOVERY Proxy status: {status}**")
    out()
    out("### Full Certification Scorecard (Bottom signal chain)")
    out()
    out("| Component | Criterion | Result | Status |")
    out("|-----------|----------|--------|--------|")
    out("| CAUTION Proxy | B-ATB ≥2/3 | 3/3, 100% | ✅ PRODUCTION |")
    out("| CAUTION Full | W3 B-ATB | 4/4=100% (data-constrained) | CONDITIONAL |")
    out(f"| RECOVERY Proxy | Method A ≥2/3 | {passes_a}/3 | {'✅ PRODUCTION' if passes_a>=2 else 'CONDITIONAL' if passes_a==1 else 'HYPOTHESIS'} |")
    out("| RECOVERY Full | WFT N≥10 | N=1 | HYPOTHESIS |")
    out()
    out("---")
    out()
    out("*backtest_breadth_recovery.py v1 — AlphaAbsolute DE Team*")

    OUTPUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[DONE] Report: {OUTPUT_FILE}")
    return passes_a, passes_b


if __name__ == "__main__":
    run()
