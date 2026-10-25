"""
FORESIGHT Topping v12 — Real-Time Distribution Classifier
==========================================================
Architecture shift: instead of predicting a top N days ahead (episode-based),
classify EACH DAY as NORMAL / WATCH / DIST based on concurrent signals.

Why this is different from v7-v11:
  - v7-v11: "did the composite fire before a confirmed top?" → N=8 tops
  - v12:    "on days classified as DIST, was forward return lower?" → N=500+ days

Validation: Method A IS VALID here because the signal is concurrent/descriptive,
not predictive. If DIST days show lower fwd10d than NORMAL days, the classifier
has discriminating power.

State machine:
  DIST  (2): 0.10≤Curve≤0.3 AND warn≥0.50 AND (uvr<0.47 OR pct50<35)
             Curve floor 0.10: inverted curve = Fed-response FA → excluded
  WATCH (1): any 2 of {Curve≤0.5, warn≥0.45, uvr<0.50, pct50<40, nh_nl<−3}
  NORMAL(0): otherwise

Output: backtest_breadth_topping_v12_YYMMDD.md
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime, date, timedelta
import statistics

ROOT        = Path(__file__).resolve().parents[2]
BREADTH_DB  = ROOT / "data" / "regime" / "market_health.db"
MACRO_DB    = ROOT / "data" / "macro" / "macro_series.db"
OHLCV_DB    = ROOT / "data" / "ohlcv.db"
OUTPUT_DIR  = ROOT / "output"

# ── thresholds (motivated by v11 findings) ──────────────────────────────────
DIST_CURVE_MIN   = 0.10   # T10Y2Y ≥ this = exclude inverted curve (both streaks = FAs)
DIST_CURVE_MAX   = 0.30   # T10Y2Y ≤ this = structural stress (flat curve only)
DIST_WARN_MIN    = 0.50   # breadth_warn_score ≥ this = internal weakness
DIST_UVR_MAX     = 0.47   # up_volume_ratio_15d ≤ this = distribution pressure
DIST_PCT50_MAX   = 35.0   # pct_above_50dma ≤ this = breadth collapsed

WATCH_CURVE_MAX  = 0.50
WATCH_WARN_MIN   = 0.45
WATCH_UVR_MAX    = 0.50
WATCH_PCT50_MAX  = 40.0
WATCH_NHNL_MAX   = -3.0   # net_nh_nl_52w_pct ≤ this = new-lows dominating

FWD_WINDOWS = [5, 10, 20]   # trading days forward return windows


def load_breadth() -> dict:
    """Returns {date_str: row_dict}"""
    conn = sqlite3.connect(BREADTH_DB)
    rows = conn.execute("""
        SELECT date, pct_above_50dma, pct_above_200dma,
               up_volume_ratio_15d, breadth_warn_score,
               nh52w_pct, nl52w_pct, net_nh_nl_52w_pct
        FROM breadth_history ORDER BY date
    """).fetchall()
    conn.close()
    out = {}
    for r in rows:
        out[r[0]] = {
            "pct50":     r[1],
            "pct200":    r[2],
            "uvr":       r[3],
            "warn":      r[4],
            "nh":        r[5],
            "nl":        r[6],
            "nh_nl":     r[7],
        }
    return out


def load_macro(series_id: str) -> dict:
    """Returns {date_str: float} for a FRED series, forward-filled."""
    conn = sqlite3.connect(MACRO_DB)
    rows = conn.execute(
        "SELECT date, value FROM macro_series WHERE series_id=? ORDER BY date",
        (series_id,)
    ).fetchall()
    conn.close()
    raw = {r[0]: r[1] for r in rows if r[1] is not None}
    # forward-fill to trading days
    if not raw:
        return {}
    dates_sorted = sorted(raw.keys())
    filled = {}
    last_val = None
    for d in dates_sorted:
        last_val = raw[d]
        filled[d] = last_val
    return filled


def load_qqq_prices() -> dict:
    """Returns {date_str: close} for QQQ from ohlcv.db"""
    conn = sqlite3.connect(OHLCV_DB)
    rows = conn.execute(
        "SELECT date, close FROM ohlcv WHERE ticker='QQQ' ORDER BY date"
    ).fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows if r[1] is not None}


def ffill_macro_to_dates(macro: dict, target_dates: list) -> dict:
    """Forward-fill macro values to match breadth dates."""
    out = {}
    last = None
    macro_sorted = sorted(macro.keys())
    mi = 0
    for d in sorted(target_dates):
        # advance macro pointer up to this date
        while mi < len(macro_sorted) and macro_sorted[mi] <= d:
            last = macro[macro_sorted[mi]]
            mi += 1
        if last is not None:
            out[d] = last
    return out


def classify_day(b: dict, curve: float | None, vix: float | None,
                 hy: float | None) -> int:
    """
    Returns 2=DIST, 1=WATCH, 0=NORMAL.
    DIST requires Curve≤0.3 AND warn≥0.50 AND (uvr<0.47 OR pct50<35).
    WATCH requires any 2 of 5 weak signals.
    """
    if b is None:
        return 0

    # ── DIST gate (AND logic — all 3 conditions required) ───────────────────
    # Curve floor 0.10: inverted curve = Fed responds → QQQ bounces = FA pattern
    if (curve is not None
            and curve >= DIST_CURVE_MIN and curve <= DIST_CURVE_MAX
            and b["warn"] >= DIST_WARN_MIN
            and (b["uvr"] <= DIST_UVR_MAX or b["pct50"] <= DIST_PCT50_MAX)):
        return 2

    # ── WATCH gate (any 2 of 5 weak signals) ────────────────────────────────
    weak = 0
    if curve is not None and curve <= WATCH_CURVE_MAX:
        weak += 1
    if b["warn"] >= WATCH_WARN_MIN:
        weak += 1
    if b["uvr"] <= WATCH_UVR_MAX:
        weak += 1
    if b["pct50"] <= WATCH_PCT50_MAX:
        weak += 1
    if b["nh_nl"] is not None and b["nh_nl"] <= WATCH_NHNL_MAX:
        weak += 1
    if weak >= 2:
        return 1

    return 0


def calc_forward_returns(qqq: dict, dates: list) -> dict:
    """For each date, compute fwd5d/fwd10d/fwd20d return."""
    qqq_dates = sorted(qqq.keys())
    date_idx = {d: i for i, d in enumerate(qqq_dates)}
    out = {}
    for d in dates:
        if d not in date_idx:
            continue
        i = date_idx[d]
        row = {}
        for w in FWD_WINDOWS:
            j = i + w
            if j < len(qqq_dates) and qqq_dates[j] in qqq:
                p0 = qqq[d]
                p1 = qqq[qqq_dates[j]]
                if p0 and p0 > 0:
                    row[f"fwd{w}d"] = (p1 - p0) / p0 * 100
        out[d] = row
    return out


def ttest_welch(a: list, b: list):
    """Welch's t-test, returns (t_stat, p_approx, effect_d)."""
    if len(a) < 2 or len(b) < 2:
        return None, None, None
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    na, nb = len(a), len(b)
    se = ((va / na) + (vb / nb)) ** 0.5
    if se == 0:
        return 0, 1.0, 0
    t = (ma - mb) / se
    # df via Welch-Satterthwaite (approx)
    df = (va / na + vb / nb) ** 2 / (
        (va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)
    )
    # p-value approximation using t-distribution CDF (scipy not required)
    # Use normal approximation for large df
    import math
    if df > 30:
        z = abs(t)
        p = 2 * (1 - 0.5 * (1 + math.erf(z / math.sqrt(2))))
    else:
        # rough beta-function approximation
        x = df / (df + t * t)
        # regularized incomplete beta (approximation)
        def _ibeta_approx(x, a, b_):
            # crude numerical integration
            N = 1000
            dx = x / N
            s = 0
            from math import gamma
            coeff = gamma(a + b_) / (gamma(a) * gamma(b_))
            for k in range(N):
                xk = (k + 0.5) * dx
                s += xk ** (a - 1) * (1 - xk) ** (b_ - 1) * dx
            return coeff * s
        try:
            a_ = df / 2
            b_ = 0.5
            p = _ibeta_approx(x, a_, b_)
        except Exception:
            p = None
    # Cohen's d
    sp = ((va + vb) / 2) ** 0.5
    d = (ma - mb) / sp if sp > 0 else 0
    return t, p, d


def run():
    print("Loading data...")
    breadth  = load_breadth()
    curve_raw = load_macro("T10Y2Y")
    vix_raw   = load_macro("VIXCLS")
    hy_raw    = load_macro("BAMLH0A0HYM2")
    qqq       = load_qqq_prices()

    all_dates = sorted(breadth.keys())
    print(f"  Breadth days: {len(all_dates)}  ({all_dates[0]} to {all_dates[-1]})")
    print(f"  T10Y2Y series: {len(curve_raw)} points")
    print(f"  QQQ prices:    {len(qqq)} days")

    curve = ffill_macro_to_dates(curve_raw, all_dates)
    vix   = ffill_macro_to_dates(vix_raw,   all_dates)
    hy    = ffill_macro_to_dates(hy_raw,    all_dates)

    # ── Classify each day ───────────────────────────────────────────────────
    labels = {}  # date -> 0/1/2
    for d in all_dates:
        b = breadth.get(d)
        c = curve.get(d)
        v = vix.get(d)
        h = hy.get(d)
        labels[d] = classify_day(b, c, v, h)

    n_dist  = sum(1 for v in labels.values() if v == 2)
    n_watch = sum(1 for v in labels.values() if v == 1)
    n_norm  = sum(1 for v in labels.values() if v == 0)
    print(f"\n  Classification: DIST={n_dist} WATCH={n_watch} NORMAL={n_norm}")

    # ── Forward returns by state ─────────────────────────────────────────────
    fwd = calc_forward_returns(qqq, all_dates)

    results = {}
    for w in FWD_WINDOWS:
        key = f"fwd{w}d"
        by_state = {0: [], 1: [], 2: []}
        for d in all_dates:
            if d in fwd and key in fwd[d]:
                by_state[labels[d]].append(fwd[d][key])
        results[w] = by_state

    # ── Statistical tests: DIST vs NORMAL ───────────────────────────────────
    print("\n=== DISTRIBUTION CLASSIFIER — FORWARD RETURN ANALYSIS ===\n")
    stats_rows = []
    for w in FWD_WINDOWS:
        dist_rets  = results[w][2]
        watch_rets = results[w][1]
        norm_rets  = results[w][0]

        if not dist_rets or not norm_rets:
            continue

        md = statistics.mean(dist_rets)
        mn = statistics.mean(norm_rets)
        diff = md - mn

        t, p, d = ttest_welch(dist_rets, norm_rets)

        pct_neg_dist = sum(1 for r in dist_rets if r < 0) / len(dist_rets) * 100
        pct_neg_norm = sum(1 for r in norm_rets if r < 0) / len(norm_rets) * 100

        row = {
            "window": w,
            "n_dist": len(dist_rets),
            "n_norm": len(norm_rets),
            "mean_dist": round(md, 2),
            "mean_norm": round(mn, 2),
            "diff_pp": round(diff, 2),
            "pct_neg_dist": round(pct_neg_dist, 1),
            "pct_neg_norm": round(pct_neg_norm, 1),
            "t_stat": round(t, 3) if t else None,
            "p_value": round(p, 4) if p else None,
            "cohens_d": round(d, 3) if d else None,
        }
        stats_rows.append(row)

        sig = "✅ SIGNIFICANT" if (p and p < 0.05) else ("⚠️ MARGINAL" if (p and p < 0.15) else "❌ NOT SIG")
        p_str = f"{p:.4f}" if p is not None else "n/a"
        print(f"fwd{w}d: DIST mean={md:.2f}%  NORMAL mean={mn:.2f}%  diff={diff:+.2f}pp  "
              f"p={p_str}  N_dist={len(dist_rets)}  {sig}")

    # ── WATCH analysis ───────────────────────────────────────────────────────
    print("\n--- WATCH vs NORMAL ---")
    for w in FWD_WINDOWS:
        watch_rets = results[w][1]
        norm_rets  = results[w][0]
        if not watch_rets or not norm_rets:
            continue
        mw = statistics.mean(watch_rets)
        mn = statistics.mean(norm_rets)
        t, p, d = ttest_welch(watch_rets, norm_rets)
        p_str2 = f"{p:.4f}" if p is not None else "n/a"
        print(f"fwd{w}d: WATCH mean={mw:.2f}%  NORMAL mean={mn:.2f}%  diff={mw-mn:+.2f}pp  "
              f"p={p_str2}  N_watch={len(watch_rets)}")

    # ── Threshold sensitivity sweep ──────────────────────────────────────────
    print("\n=== THRESHOLD SWEEP (DIST gate, fwd10d) ===")
    sweep_results = []
    for curve_th in [0.20, 0.25, 0.30, 0.35, 0.40]:
        for warn_th in [0.45, 0.50, 0.55, 0.60]:
            dist_rets = []
            norm_rets_sw = []
            for d in all_dates:
                b = breadth.get(d)
                c = curve.get(d)
                if b is None or c is None:
                    continue
                if d not in fwd or "fwd10d" not in fwd[d]:
                    continue
                is_dist = (c <= curve_th
                           and b["warn"] >= warn_th
                           and (b["uvr"] <= DIST_UVR_MAX or b["pct50"] <= DIST_PCT50_MAX))
                if is_dist:
                    dist_rets.append(fwd[d]["fwd10d"])
                else:
                    norm_rets_sw.append(fwd[d]["fwd10d"])
            if len(dist_rets) < 5:
                continue
            md = statistics.mean(dist_rets)
            mn = statistics.mean(norm_rets_sw)
            t, p, d_ = ttest_welch(dist_rets, norm_rets_sw)
            sweep_results.append({
                "curve_th": curve_th, "warn_th": warn_th,
                "n_dist": len(dist_rets), "mean_dist": round(md, 2),
                "mean_norm": round(mn, 2), "diff": round(md - mn, 2),
                "p": round(p, 4) if p else None
            })

    # Sort by diff (most negative = best for DIST signal)
    sweep_results.sort(key=lambda x: x["diff"])
    for r in sweep_results[:15]:
        sig = "✅" if (r["p"] and r["p"] < 0.05) else ("⚠️" if (r["p"] and r["p"] < 0.15) else "  ")
        print(f"  {sig} Curve≤{r['curve_th']} Warn≥{r['warn_th']} "
              f"N={r['n_dist']:3d} DIST={r['mean_dist']:+.2f}% NORM={r['mean_norm']:+.2f}% "
              f"diff={r['diff']:+.2f}pp p={r['p']}")

    # ── Consecutive DIST day analysis ────────────────────────────────────────
    print("\n=== SUSTAINED DIST STREAKS (3+ consecutive days) ===")
    dist_dates = [d for d in sorted(labels.keys()) if labels[d] == 2]
    streaks = []
    if dist_dates:
        streak = [dist_dates[0]]
        for i in range(1, len(dist_dates)):
            prev = datetime.fromisoformat(dist_dates[i-1])
            curr = datetime.fromisoformat(dist_dates[i])
            if (curr - prev).days <= 5:  # allow weekends
                streak.append(dist_dates[i])
            else:
                if len(streak) >= 3:
                    streaks.append(streak)
                streak = [dist_dates[i]]
        if len(streak) >= 3:
            streaks.append(streak)

    print(f"  Streaks of 3+ days: {len(streaks)}")
    for s in streaks:
        start, end = s[0], s[-1]
        # fwd10d from streak start
        if start in fwd and "fwd10d" in fwd[start]:
            f10 = fwd[start]["fwd10d"]
            b0  = breadth.get(start, {})
            c0  = curve.get(start)
            c0_str = f"{c0:.2f}" if c0 is not None else "?"
            warn_val = b0.get('warn')
            w_str = f"{warn_val:.2f}" if warn_val is not None else "?"
            print(f"  {start}→{end} ({len(s)}d): curve={c0_str} warn={w_str} fwd10d={f10:+.2f}%")
        else:
            print(f"  {start}→{end} ({len(s)}d)")

    # ── Write output ─────────────────────────────────────────────────────────
    today_str = date.today().strftime("%y%m%d")
    out_path = OUTPUT_DIR / f"backtest_breadth_topping_v12_{today_str}.md"

    lines = [
        f"# FORESIGHT Topping v12 — Real-Time Distribution Classifier",
        f"**Date:** {date.today()}",
        f"**Architecture:** Concurrent state classifier (NORMAL/WATCH/DIST), Method A valid",
        "",
        "## Data Coverage",
        f"- Breadth history: {all_dates[0]} to {all_dates[-1]} (N={len(all_dates)} days)",
        f"- T10Y2Y: {len(curve)} days forward-filled",
        f"- QQQ prices: {len(qqq)} days",
        "",
        "## Classification Summary",
        f"| State | N days | % of sample |",
        f"|-------|--------|-------------|",
        f"| DIST (2) | {n_dist} | {n_dist/len(all_dates)*100:.1f}% |",
        f"| WATCH (1) | {n_watch} | {n_watch/len(all_dates)*100:.1f}% |",
        f"| NORMAL (0) | {n_norm} | {n_norm/len(all_dates)*100:.1f}% |",
        "",
        "## DIST Gate (AND logic)",
        f"- T10Y2Y ≤ {DIST_CURVE_MAX} AND breadth_warn ≥ {DIST_WARN_MIN}",
        f"- AND (up_vol_ratio_15d ≤ {DIST_UVR_MAX} OR pct_above_50dma ≤ {DIST_PCT50_MAX})",
        "",
        "## Forward Return Analysis",
        "",
        "### DIST vs NORMAL",
        "| Window | N(DIST) | N(NORM) | Mean DIST | Mean NORM | Diff | p-value | Cohen's d | Verdict |",
        "|--------|---------|---------|-----------|-----------|------|---------|-----------|---------|",
    ]

    for row in stats_rows:
        sig = "✅ SIG" if (row["p_value"] and row["p_value"] < 0.05) else (
              "⚠️ MARGINAL" if (row["p_value"] and row["p_value"] < 0.15) else "❌")
        lines.append(
            f"| fwd{row['window']}d | {row['n_dist']} | {row['n_norm']} | "
            f"{row['mean_dist']:+.2f}% | {row['mean_norm']:+.2f}% | "
            f"{row['diff_pp']:+.2f}pp | {row['p_value']} | {row['cohens_d']} | {sig} |"
        )

    lines += [
        "",
        "## Threshold Sweep (fwd10d, N≥5)",
        "| Curve≤ | Warn≥ | N(DIST) | Mean DIST | Mean NORM | Diff | p-value |",
        "|--------|-------|---------|-----------|-----------|------|---------|",
    ]
    for r in sweep_results[:20]:
        sig = "✅" if (r["p"] and r["p"] < 0.05) else ("⚠️" if (r["p"] and r["p"] < 0.15) else "  ")
        lines.append(
            f"| {r['curve_th']} | {r['warn_th']} | {r['n_dist']} | "
            f"{r['mean_dist']:+.2f}% | {r['mean_norm']:+.2f}% | "
            f"{r['diff']:+.2f}pp | {r['p']} {sig}|"
        )

    lines += [
        "",
        "## Sustained DIST Streaks (3+ consecutive days)",
        f"Total: {len(streaks)} streaks",
        "",
    ]
    for s in streaks:
        start, end = s[0], s[-1]
        if start in fwd and "fwd10d" in fwd[start]:
            f10 = fwd[start]["fwd10d"]
            b0  = breadth.get(start, {})
            c0  = curve.get(start)
            c0s = f"{c0:.2f}" if c0 is not None else "?"
            wv = b0.get('warn')
            ws = f"{wv:.2f}" if wv is not None else "?"
            lines.append(f"- {start}→{end} ({len(s)}d): curve={c0s} warn={ws} fwd10d={f10:+.2f}%")
        else:
            lines.append(f"- {start}→{end} ({len(s)}d)")

    lines += [
        "",
        "## Methodology Note",
        "**Why Method A is valid here (unlike v7-v11):**",
        "- v7-v11 were LEADING indicators — they fired before tops, so during distribution",
        "  QQQ was still rising → fwd return positive by construction → Method A invalid.",
        "- v12 is a CONCURRENT classifier — it labels the current state. If DIST days",
        "  show lower forward returns than NORMAL days, the classifier has discriminating",
        "  power that can inform position sizing.",
        "- This is the same principle as regime-conditional investing: 'when in distribution,",
        "  expected return is lower, so size down.'",
        "",
        "## Activation Criterion",
        "- Pass: DIST mean_fwd10d significantly lower than NORMAL (diff < -1pp AND p < 0.10)",
        "- If pass: size_modifier = 0.85 on DIST days (BoA review required first)",
        "- This is independent of the predictive topping signal — concurrent sizing overlay",
    ]

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n✅ Output: {out_path.name}")
    return stats_rows, sweep_results


if __name__ == "__main__":
    run()
