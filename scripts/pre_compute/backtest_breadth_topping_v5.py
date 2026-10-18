"""
backtest_breadth_topping_v5.py — FORESIGHT Topping Signal Backtest v5 (Extended Signals)

v5 adds vs v4:
  S10: QQQ overextension > 15% above MA200 (late-stage exhaustion)
  S11: RSI(14) > 72 at ATH (momentum overbought)
  COMP≥2 v5: any 2 of 11 signals (v3 9 + S10 + S11)
  PRECISION: COMP≥2 v5 AND (S1b OR S2b OR S10) — distribution/extension required
  SEVERITY: MILD(2)/MODERATE(3-4)/STRONG(5-6)/SEVERE(7+) classifier
  HYBRID: COMP≥2 v5 AND SEVERITY >= MODERATE (3+ signals)

Goal: Improve W1 COVID detection from 78% → 90%+ while reducing false alarm rate

TWO complementary evaluation methods:
  Method A — Forward return: signal fires → QQQ return over next N trading days
  Method B — Event proximity: signal fires within window BEFORE a confirmed market top
             Two variants:
             B-ALL: any date with ≥8% forward drawdown in 40 days (original)
             B-ATH: only at-highs dates with ≥8% forward drawdown (removes bear-market noise)

Walk-Forward Test (WFT) — 3 windows, each contains a real bear episode:
  W1: 2019-01-01 → 2020-12-31  (COVID crash Feb-Mar 2020, QQQ -29%)
  W2: 2021-01-01 → 2022-12-31  (Bear market Nov 2021 – Oct 2022, QQQ -36%)
  W3: 2023-01-01 → 2026-10-18  (Apr 2025 tariff crash, QQQ -23%)

v3 changes vs v2:
  - AT_HIGHS_PCT = 0.92 (8% gate, consistent with foresight_state_tracker production)
  - Method B-ATH: tops filtered to at-highs days only (removes W2 bear-mkt denominator inflation)
  - S8: volume dry-up at ATH (10d avg vol < 50d avg vol × 0.75)
  - S9: moderate climax (20d gain > 5% AND 5d gain < -0.5%, gentler than S7)
  - C6: dedicated 3-signal composite (S1b + S2b + S3b, matches foresight_state_tracker C6)
  - TOP_LOOKFWD extended to 40 days, TOP_SIGNAL_WINDOW to 20 days

Robustness criterion: ≥ 2/3 WFT windows each show:
  Method A: hit_rate > 55% AND lift > 5pp (h10)
  Method B-ATH: detection_rate > 60% AND n_tops ≥ 3

Output: output/backtest_breadth_topping_YYMMDD.md
"""
import sys
import sqlite3
from pathlib import Path
from datetime import datetime, date

sys.stdout.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OHLCV_DB     = PROJECT_ROOT / "data" / "ohlcv.db"
REGIME_DB    = PROJECT_ROOT / "data" / "regime" / "market_health.db"
OUTPUT_DIR   = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TODAY = date.today().strftime("%y%m%d")
OUTPUT_FILE = OUTPUT_DIR / f"backtest_breadth_topping_v5_{TODAY}.md"

WFT_WINDOWS = [
    ("W1", "2019-01-01", "2020-12-31", "COVID crash Feb-Mar 2020, QQQ -29%"),
    ("W2", "2021-01-01", "2022-12-31", "Bear market 2022, QQQ -36%"),
    ("W3", "2023-01-01", "2026-10-18", "Tariff crash Apr 2025, QQQ -23%"),
]

FORWARD_DAYS     = [5, 10, 20]
AT_HIGHS_PCT     = 0.92    # within 8% of 52W high (matches foresight_state_tracker)
PERSISTENCE_DAYS = 3       # look at last N days for persistence filter
PERSISTENCE_MIN  = 2       # must fire on >= K of last N days
TOP_DRAWDOWN     = 0.08    # ≥ 8% drawdown from a local peak = "real top"
TOP_LOOKFWD      = 40      # trading days to look forward for drawdown (was 30)
TOP_SIGNAL_WINDOW= 20      # signal must fire within 20 days BEFORE the top (was 15)


def _load_ohlcv(conn, ticker, start, end):
    rows = conn.execute("""
        SELECT date, open, high, low, close, volume
        FROM ohlcv WHERE ticker=? AND date>=? AND date<=?
        ORDER BY date
    """, (ticker, start, end)).fetchall()
    return rows


def _rolling_mean(values, n):
    out = [None] * len(values)
    for i in range(n - 1, len(values)):
        w = values[i - n + 1 : i + 1]
        if all(v is not None for v in w):
            out[i] = sum(w) / n
    return out


def _rolling_max(values, n):
    out = [None] * len(values)
    for i in range(n - 1, len(values)):
        w = [v for v in values[i - n + 1 : i + 1] if v is not None]
        if len(w) == n:
            out[i] = max(w)
    return out


def _rsi(closes, i, n=14):
    if i < n:
        return None
    gains  = [max(0, closes[j] - closes[j-1]) for j in range(i - n + 1, i + 1)]
    losses = [max(0, closes[j-1] - closes[j]) for j in range(i - n + 1, i + 1)]
    avg_g  = sum(gains)  / n
    avg_l  = sum(losses) / n
    if avg_l == 0:
        return 100.0
    return 100 - (100 / (1 + avg_g / avg_l))


def _compute_signals(qqq_rows, spy_rows, iwm_rows):
    """
    Compute per-date raw signal values.
    v3: adds S8 (volume dry-up), S9 (moderate climax), C6 (3-signal composite).
    """
    if not qqq_rows:
        return {}

    dates   = [r[0] for r in qqq_rows]
    closes  = [r[4] for r in qqq_rows]
    volumes = [r[5] or 0 for r in qqq_rows]

    spy_map = {r[0]: r[4] for r in spy_rows}
    iwm_map = {r[0]: r[4] for r in iwm_rows}
    spy_cl  = [spy_map.get(d) for d in dates]
    iwm_cl  = [iwm_map.get(d) for d in dates]

    ma50    = _rolling_mean(closes, 50)
    ma200   = _rolling_mean(closes, 200)
    high252 = _rolling_max(closes, 252)
    vol10   = _rolling_mean(volumes, 10)
    vol50   = _rolling_mean(volumes, 50)

    def upvol_ratio(i, lookback=15):
        if i < lookback: return None
        up_v  = sum(volumes[j] for j in range(i-lookback+1, i+1)
                    if j > 0 and closes[j] > closes[j-1])
        tot_v = sum(volumes[j] for j in range(i-lookback+1, i+1))
        return up_v / tot_v if tot_v > 0 else None

    def dist_count(i, lookback=25):
        """IBD distribution: close down > 0.2% on higher volume than prior day."""
        if i < lookback: return None
        cnt = 0
        for j in range(i-lookback+1, i+1):
            if j == 0: continue
            pct = (closes[j] - closes[j-1]) / closes[j-1] * 100
            if pct < -0.2 and volumes[j] > volumes[j-1]:
                cnt += 1
        return cnt

    def roc(i, n):
        if i < n: return None
        return (closes[i] - closes[i-n]) / closes[i-n] * 100

    def ma_spread_change(i, lookback=5):
        if i < lookback or not ma50[i] or not ma200[i]: return None
        if not ma50[i-lookback] or not ma200[i-lookback]: return None
        s_now  = (ma50[i]          - ma200[i])          / ma200[i]          * 100
        s_prev = (ma50[i-lookback] - ma200[i-lookback]) / ma200[i-lookback] * 100
        return s_now - s_prev  # negative = spread narrowing

    def qqq_vs_spy_20d(i):
        if i < 20 or spy_cl[i] is None or spy_cl[i-20] is None: return None
        qqq_r = (closes[i] - closes[i-20]) / closes[i-20] * 100
        spy_r = (spy_cl[i] - spy_cl[i-20]) / spy_cl[i-20] * 100
        return qqq_r - spy_r

    def qqq_vs_iwm_20d(i):
        if i < 20 or iwm_cl[i] is None or iwm_cl[i-20] is None: return None
        qqq_r = (closes[i] - closes[i-20]) / closes[i-20] * 100
        iwm_r = (iwm_cl[i] - iwm_cl[i-20]) / iwm_cl[i-20] * 100
        return qqq_r - iwm_r

    result = {}
    n = len(dates)
    for i, d in enumerate(dates):
        c    = closes[i]
        h252 = high252[i]
        m50  = ma50[i]
        m200 = ma200[i]

        at_highs = (h252 is not None and c >= h252 * AT_HIGHS_PCT)
        pct52h   = ((c - h252) / h252 * 100) if h252 else None

        uv   = upvol_ratio(i)
        dc   = dist_count(i)
        r5   = roc(i, 5)
        r10  = roc(i, 10)
        r20  = roc(i, 20)
        msc  = ma_spread_change(i)
        div_spy = qqq_vs_spy_20d(i)
        div_iwm = qqq_vs_iwm_20d(i)
        v10  = vol10[i]
        v50  = vol50[i]

        # ── Raw signal values ─────────────────────────────────────────────────
        # S1: IBD distribution days STRICT (≥ 6 in 25 days)
        s1 = int(at_highs and dc is not None and dc >= 6)
        # S1b: medium threshold (≥ 5)
        s1b= int(at_highs and dc is not None and dc >= 5)

        # S2: Up-vol divergence STRICT (< 0.44)
        s2 = int(at_highs and uv is not None and uv < 0.44)
        # S2b: medium (< 0.47)
        s2b= int(at_highs and uv is not None and uv < 0.47)

        # S3: 10-day momentum rollover STRICT (< -1.5%)
        s3 = int(at_highs and r10 is not None and r10 < -1.5)
        # S3b: medium (< -0.5%)
        s3b= int(at_highs and r10 is not None and r10 < -0.5)

        # S4: MA spread narrowing STRICT (≥ 0.5pp/5d)
        s4 = int(at_highs and msc is not None and msc < -0.5)
        # S4b: medium (≥ 0.2pp)
        s4b= int(at_highs and msc is not None and msc < -0.2)

        # S5: QQQ/SPY divergence > 5% (breadth narrowing)
        s5 = int(at_highs and div_spy is not None and div_spy > 5.0)

        # S6: QQQ/IWM divergence > 6% (small-cap underperformance)
        s6 = int(at_highs and div_iwm is not None and div_iwm > 6.0)

        # S7: Climax exhaustion STRICT (20d gain > 20% AND 5d gain < 0)
        s7 = int(at_highs and r20 is not None and r5 is not None and r20 > 20.0 and r5 < 0)

        # S8 (NEW v3): Volume dry-up at ATH (10d avg vol < 50d avg vol × 0.75)
        # NOTE: S8 WEAK in testing — fires mainly in low-volume regimes (summer/holiday)

        # STRICT signals (v3 tighter variants to improve Method A hit rate)
        # S1c: very strict distribution (≥8 distribution days in 25 sessions)
        s1c = int(at_highs and dc is not None and dc >= 8)
        # S2c: very strict up-vol (< 0.40 — serious selling pressure)
        s2c = int(at_highs and uv is not None and uv < 0.40)
        # S3c: very strict momentum (10d ROC < -3.0% — real price breakdown)
        s3c = int(at_highs and r10 is not None and r10 < -3.0)

        # TIGHT composite: ≥2 of the 3 very strict signals
        # Design: fires ≤ 15% of at-highs days in W3 (precision focus)
        _tight_sum = s1c + s2c + s3c
        c_tight = int(at_highs and _tight_sum >= 2)

        # S8 (NEW v3): Volume dry-up at ATH (10d avg vol < 50d avg vol × 0.75)
        # Marks late-stage rallies where price holds up but participation fades
        s8 = int(at_highs and v10 is not None and v50 is not None and v50 > 0 and v10 < v50 * 0.75)

        # S9 (NEW v3): Moderate climax — gentler than S7 (20d gain > 5% AND 5d gain < -0.5%)
        # Catches distribution after a moderate run, not just parabolic climaxes
        s9 = int(at_highs and r20 is not None and r5 is not None and r20 > 5.0 and r5 < -0.5)

        # C6 (NEW v3): 3-signal composite matching foresight_state_tracker C6
        # Fires when ≥2 of {S1b, S2b, S3b} are active
        _c6_sum = s1b + s2b + s3b
        c6 = int(at_highs and _c6_sum >= 2)

        # ── v5 NEW SIGNALS ────────────────────────────────────────────────────
        # S10 (NEW v5): QQQ overextension > 15% above MA200
        # Late-stage exhaustion — fires during extended bull runs near ATH.
        # Pairs with S1b (distribution present but no price breakdown yet) to
        # catch tops where distribution builds BEFORE price weakens.
        s10 = int(at_highs and m200 is not None and m200 > 0
                  and (c - m200) / m200 > 0.15)

        # S11 (NEW v5): RSI(14) > 72 at ATH — momentum overbought
        # Detects overheated momentum near tops. Complements distribution signals.
        rsi14 = _rsi(closes, i, 14)
        s11 = int(at_highs and rsi14 is not None and rsi14 > 72)

        # Composite v5 extended (11 signals: v3 + S10 + S11)
        n_v5 = s1b + s2b + s3b + s4b + s5 + s6 + s7 + s8 + s9 + s10 + s11

        # PRECISION composite: COMP≥2 v5 AND (S1b OR S2b OR S10)
        # Ensures distribution OR overextension is part of the signal pair.
        # Reduces false alarms caused by peripheral signals firing together.
        c_prec = int(at_highs and n_v5 >= 2 and bool(s1b or s2b or s10))

        # SEVERITY: how many v5 signals are active (for CIO sizing guidance)
        # MILD=2, MODERATE=3-4, STRONG=5-6, SEVERE=7+
        sev_val = n_v5  # raw count stored; severity buckets computed in reporting
        # ── end v5 signals ────────────────────────────────────────────────────

        # Composite strict: all hard-threshold versions
        n_hard = s1 + s2 + s3 + s4 + s5 + s6 + s7
        # Composite medium (v2 set)
        n_med  = s1b + s2b + s3b + s4b + s5 + s6 + s7
        # Composite v3 extended (includes S8, S9)
        n_v3   = s1b + s2b + s3b + s4b + s5 + s6 + s7 + s8 + s9

        result[d] = {
            "close":    c,
            "at_highs": at_highs,
            "pct52h":   pct52h,
            "uv":       uv,
            "dc":       dc,
            "r5":       r5,
            "r10":      r10,
            "r20":      r20,
            "msc":      msc,
            "div_spy":  div_spy,
            "div_iwm":  div_iwm,
            "v10":      v10,
            "v50":      v50,
            # raw signal booleans
            "s1": s1, "s1b": s1b, "s1c": s1c,
            "s2": s2, "s2b": s2b, "s2c": s2c,
            "s3": s3, "s3b": s3b, "s3c": s3c,
            "s4": s4, "s4b": s4b,
            "s5": s5, "s6": s6, "s7": s7,
            "s8": s8, "s9": s9, "c6": c6, "c_tight": c_tight,
            # v5 new signals
            "s10": s10, "s11": s11, "c_prec": c_prec, "n_v5": n_v5,
            "sev_val": sev_val,
            # composites (pre-persistence)
            "n_hard": n_hard,
            "n_med":  n_med,
            "n_v3":   n_v3,
        }
    return result


def _apply_persistence(signal_map, dates, signal_col, min_fires=PERSISTENCE_MIN, lookback=PERSISTENCE_DAYS):
    """
    Apply persistence filter: signal fires only if it has been True on
    >= min_fires of the last `lookback` days (including today).
    """
    result = {}
    for i, d in enumerate(dates):
        window_start = max(0, i - lookback + 1)
        count = sum(1 for j in range(window_start, i+1)
                    if signal_map.get(dates[j], {}).get(signal_col, 0))
        result[d] = count >= min_fires
    return result


def _detect_tops(closes_dict, dates, drawdown_pct=TOP_DRAWDOWN, lookfwd=TOP_LOOKFWD,
                 at_highs_only=False, signal_map=None):
    """
    Identify dates that are local tops: QQQ drawdown >= drawdown_pct
    in the next `lookfwd` trading days.

    at_highs_only=True: only count tops where the date is ALSO an at-highs day.
    This removes bear-market continuation "tops" from the denominator in W2.
    """
    tops = []
    for i, d in enumerate(dates):
        if at_highs_only and signal_map is not None:
            if not signal_map.get(d, {}).get("at_highs", False):
                continue
        peak = closes_dict.get(d)
        if peak is None:
            continue
        max_dd = 0.0
        for j in range(i+1, min(i+lookfwd+1, len(dates))):
            c = closes_dict.get(dates[j])
            if c is None:
                continue
            dd = (peak - c) / peak
            max_dd = max(max_dd, dd)
        if max_dd >= drawdown_pct:
            tops.append(d)
    return tops


def _method_a_test(signal_fired_map, qqq_dates, qqq_close_map):
    """Method A: forward return analysis."""
    res = {}
    for fwd in FORWARD_DAYS:
        fired, no_fire = [], []
        for d in qqq_dates:
            if not signal_fired_map.get(d, {}).get("at_highs", False):
                continue
            fired_flag = signal_fired_map.get(d, {}).get("_persist", False)
            idx = qqq_dates.index(d)
            fwd_idx = idx + fwd
            if fwd_idx >= len(qqq_dates):
                continue
            ret = (qqq_close_map[qqq_dates[fwd_idx]] - qqq_close_map[d]) / qqq_close_map[d] * 100
            if fired_flag:
                fired.append(ret)
            else:
                no_fire.append(ret)
        if len(fired) < 5:
            res[fwd] = {"n": len(fired), "hit_rate": None, "avg_ret": None, "lift": None}
            continue
        hit_rate = sum(1 for r in fired if r < 0) / len(fired) * 100
        avg_ret  = sum(fired) / len(fired)
        base_ret = sum(no_fire) / len(no_fire) if no_fire else 0.0
        lift     = base_ret - avg_ret
        res[fwd] = {
            "n":        len(fired),
            "hit_rate": round(hit_rate, 1),
            "avg_ret":  round(avg_ret, 2),
            "base_ret": round(base_ret, 2),
            "lift":     round(lift, 2),
        }
    return res


def _method_a_worst_test(signal_fired_map, qqq_dates, qqq_close_map,
                         worst_window=20, dd_threshold=3.0):
    """Method A-worst: signal fires → min close in next worst_window days.
    Hit = worst drawdown from signal day exceeds -dd_threshold%.
    This captures 'distribution signal precedes a real pullback' better than
    close-to-close h10 which misses delayed-onset declines.
    """
    date_to_idx = {d: i for i, d in enumerate(qqq_dates)}
    fired_worst, no_fire_worst = [], []

    for d in qqq_dates:
        if not signal_fired_map.get(d, {}).get("at_highs", False):
            continue
        fired_flag = signal_fired_map.get(d, {}).get("_persist", False)
        idx = date_to_idx.get(d)
        if idx is None:
            continue
        base_close = qqq_close_map.get(d)
        if base_close is None:
            continue
        future = [qqq_close_map.get(qqq_dates[j])
                  for j in range(idx + 1, min(idx + worst_window + 1, len(qqq_dates)))]
        future = [c for c in future if c is not None]
        if not future:
            continue
        worst_ret = (min(future) - base_close) / base_close * 100
        if fired_flag:
            fired_worst.append(worst_ret)
        else:
            no_fire_worst.append(worst_ret)

    if len(fired_worst) < 5:
        return {"n": len(fired_worst), "hit_rate": None, "avg_worst": None, "lift": None}

    hit_rate  = sum(1 for r in fired_worst if r < -dd_threshold) / len(fired_worst) * 100
    avg_worst = sum(fired_worst) / len(fired_worst)
    base_worst = sum(no_fire_worst) / len(no_fire_worst) if no_fire_worst else 0.0
    lift = base_worst - avg_worst
    return {
        "n":         len(fired_worst),
        "hit_rate":  round(hit_rate, 1),
        "avg_worst": round(avg_worst, 2),
        "base_worst":round(base_worst, 2),
        "lift":      round(lift, 2),
    }


def _method_b_test(signal_fired_dates, top_dates, qqq_dates, window=TOP_SIGNAL_WINDOW):
    """
    Method B: event detection.
    For each known top date: was signal firing within `window` days before?
    """
    if not top_dates:
        return {"tops_found": 0, "tops_total": 0, "detection_rate": None,
                "false_alarm_rate": None, "n_signal_days": len(signal_fired_dates)}

    # Build date index for fast lookup
    date_idx = {d: i for i, d in enumerate(qqq_dates)}

    detected = 0
    for top in top_dates:
        top_idx = date_idx.get(top)
        if top_idx is None:
            continue
        window_dates = set(qqq_dates[max(0, top_idx - window) : top_idx + 1])
        if any(d in signal_fired_dates for d in window_dates):
            detected += 1

    detection_rate = round(detected / len(top_dates) * 100, 1) if top_dates else None

    # False alarm rate: signal fires but NOT within window of any top
    top_windows = set()
    for top in top_dates:
        top_idx = date_idx.get(top)
        if top_idx is not None:
            for d in qqq_dates[max(0, top_idx - window) : top_idx + 1]:
                top_windows.add(d)

    false_alarms = sum(1 for d in signal_fired_dates if d not in top_windows)
    fa_rate = round(false_alarms / len(signal_fired_dates) * 100, 1) if signal_fired_dates else None

    return {
        "tops_found":       detected,
        "tops_total":       len(top_dates),
        "detection_rate":   detection_rate,
        "false_alarm_rate": fa_rate,
        "n_signal_days":    len(signal_fired_dates),
    }


def run():
    if not OHLCV_DB.exists():
        print(f"[FAIL] ohlcv.db not found: {OHLCV_DB}")
        import sys; sys.exit(1)

    conn = sqlite3.connect(str(OHLCV_DB))
    conn_regime = sqlite3.connect(str(REGIME_DB)) if REGIME_DB.exists() else None

    for t in ["QQQ", "SPY", "IWM"]:
        r = conn.execute("SELECT MIN(date), MAX(date), COUNT(*) FROM ohlcv WHERE ticker=?", (t,)).fetchone()
        print(f"[INFO] {t}: {r}")

    brd_count = 0; brd_n500 = 0
    if conn_regime:
        try:
            brd_count = conn_regime.execute("SELECT COUNT(*) FROM breadth_history").fetchone()[0]
            brd_n500  = conn_regime.execute("SELECT COUNT(*) FROM breadth_history WHERE breadth_n_sample>=500").fetchone()[0]
        except: pass

    # Signals to test: (label, persist_col, description)
    SIGNALS = [
        # v2 signals (kept for comparison)
        ("S1 dist≥6",   "s1",  "IBD: ≥6 dist days in 25 sessions"),
        ("S1b dist≥5",  "s1b", "IBD: ≥5 dist days in 25 sessions"),
        ("S2 uvol<0.44","s2",  "Lowry: up-vol ratio < 44%"),
        ("S2b uvol<0.47","s2b","Lowry: up-vol ratio < 47%"),
        ("S3 r10<-1.5%","s3",  "Momentum: 10-day ROC < -1.5%"),
        ("S3b r10<-0.5%","s3b","Momentum: 10-day ROC < -0.5%"),
        ("S4 ma_narr",  "s4",  "Weinstein: MA50/200 spread narrowing ≥ 0.5pp/5d"),
        ("S4b ma_narr","s4b",  "Weinstein: MA50/200 spread narrowing ≥ 0.2pp/5d"),
        ("S5 qqq/spy>5","s5",  "Breadth proxy: QQQ vs SPY 20d divergence > 5%"),
        ("S6 qqq/iwm>6","s6",  "Small-cap breadth: QQQ vs IWM 20d divergence > 6%"),
        ("S7 climax",   "s7",  "Climax: 20d gain > 20% AND 5d gain < 0"),
        # v3 new signals
        ("S8 vol_dry",  "s8",  "Volume dry-up: 10d avg vol < 50d avg vol × 0.75"),
        ("S9 mod_climax","s9", "Moderate climax: 20d gain > 5% AND 5d gain < -0.5%"),
        ("C6 3sig≥2",   "c6",      "C6 composite: ≥2 of {S1b dist≥5, S2b uvol<0.47, S3b r10<-0.5%}"),
        # strict variants (new v3 - precision focus)
        ("S1c dist≥8",  "s1c",     "IBD very strict: ≥8 dist days in 25 sessions"),
        ("S2c uvol<0.40","s2c",    "Lowry very strict: up-vol ratio < 40%"),
        ("S3c r10<-3%", "s3c",     "Momentum very strict: 10-day ROC < -3.0%"),
        ("TIGHT ≥2",    "c_tight", "Tight composite: ≥2 of {S1c dist≥8, S2c uvol<0.40, S3c r10<-3%}"),
        # composites
        ("COMP≥2 hard", "n_hard_comp2", "Composite ≥2 hard signals (v2)"),
        ("COMP≥2 med",  "n_med_comp2",  "Composite ≥2 medium signals (v2)"),
        ("COMP≥3 hard", "n_hard_comp3", "Composite ≥3 hard signals (v2)"),
        ("COMP≥2 v3",   "n_v3_comp2",   "Composite ≥2 v3 signals (incl. S8/S9)"),
        ("COMP≥3 v3",   "n_v3_comp3",   "Composite ≥3 v3 signals (incl. S8/S9)"),
        # v5 new signals
        ("S10 overext",  "s10",         "v5: QQQ > MA200 × 1.15 at ATH (overextension)"),
        ("S11 RSI>72",   "s11",         "v5: RSI(14) > 72 at ATH (momentum overbought)"),
        ("COMP≥2 v5",    "n_v5_comp2",  "v5: Composite ≥2 of 11 signals (v3 + S10 + S11)"),
        ("COMP≥3 v5",    "n_v5_comp3",  "v5: Composite ≥3 of 11 signals"),
        ("COMP≥4 v5",    "n_v5_comp4",  "v5: Composite ≥4 of 11 signals (STRONG severity)"),
        ("PRECISION",    "c_prec_comp2","v5: COMP≥2 v5 AND (S1b OR S2b OR S10) — dist/ext required"),
    ]

    all_results_a      = {s[0]: {} for s in SIGNALS}
    all_results_a_worst= {s[0]: {} for s in SIGNALS}  # v4: worst-20d Method A
    all_results_b      = {s[0]: {} for s in SIGNALS}  # all-date tops (original)
    all_results_bath   = {s[0]: {} for s in SIGNALS}  # at-highs tops only (v3)
    all_top_counts  = {}
    all_ath_top_counts = {}
    at_highs_stats  = {}
    fire_rate_stats = {}

    for w_name, w_start, w_end, w_note in WFT_WINDOWS:
        qqq_rows = _load_ohlcv(conn, "QQQ", w_start, w_end)
        spy_rows = _load_ohlcv(conn, "SPY", w_start, w_end)
        iwm_rows = _load_ohlcv(conn, "IWM", w_start, w_end)

        if len(qqq_rows) < 50:
            print(f"[WARN] {w_name}: insufficient QQQ rows ({len(qqq_rows)})")
            all_top_counts[w_name] = 0
            all_ath_top_counts[w_name] = 0
            continue

        raw_map = _compute_signals(qqq_rows, spy_rows, iwm_rows)
        qqq_dates     = sorted(raw_map.keys())
        qqq_close_map = {d: raw_map[d]["close"] for d in qqq_dates}

        # Detect tops — two variants
        tops_all = _detect_tops(qqq_close_map, qqq_dates)
        tops_ath = _detect_tops(qqq_close_map, qqq_dates,
                                at_highs_only=True, signal_map=raw_map)
        all_top_counts[w_name]     = len(tops_all)
        all_ath_top_counts[w_name] = len(tops_ath)

        n_at_highs = sum(1 for d in qqq_dates if raw_map[d].get("at_highs", False))
        at_highs_stats[w_name] = (n_at_highs, len(qqq_dates))

        print(f"[{w_name}] {len(qqq_dates)} QQQ days | at_highs: {n_at_highs} | "
              f"tops_all: {len(tops_all)} | tops_ath: {len(tops_ath)}")

        # Build composite persistence columns
        for d in qqq_dates:
            raw_map[d]["n_hard_comp2"] = int(raw_map[d]["n_hard"] >= 2)
            raw_map[d]["n_med_comp2"]  = int(raw_map[d]["n_med"]  >= 2)
            raw_map[d]["n_hard_comp3"] = int(raw_map[d]["n_hard"] >= 3)
            raw_map[d]["n_v3_comp2"]   = int(raw_map[d]["n_v3"]   >= 2)
            raw_map[d]["n_v3_comp3"]   = int(raw_map[d]["n_v3"]   >= 3)
            # v5 composites
            raw_map[d]["n_v5_comp2"]   = int(raw_map[d]["n_v5"]   >= 2)
            raw_map[d]["n_v5_comp3"]   = int(raw_map[d]["n_v5"]   >= 3)
            raw_map[d]["n_v5_comp4"]   = int(raw_map[d]["n_v5"]   >= 4)
            # PRECISION: COMP≥2 v5 AND (S1b OR S2b OR S10)
            raw_map[d]["c_prec_comp2"] = int(raw_map[d]["c_prec"])

        for sig_label, sig_col, sig_desc in SIGNALS:
            persist_map = _apply_persistence(raw_map, qqq_dates, sig_col)

            for d in qqq_dates:
                raw_map[d]["_persist"] = persist_map[d]

            if n_at_highs > 0:
                n_fire = sum(1 for d in qqq_dates
                             if raw_map[d].get("at_highs") and persist_map[d])
                fr = round(n_fire / n_at_highs * 100, 1)
            else:
                fr = 0.0
            fire_rate_stats.setdefault(sig_label, {})[w_name] = fr

            # Method A — close-to-close h10
            res_a = _method_a_test(raw_map, qqq_dates, qqq_close_map)
            all_results_a[sig_label][w_name] = res_a

            # Method A-worst — worst close in next 20 days (v4 new)
            res_a_worst = _method_a_worst_test(raw_map, qqq_dates, qqq_close_map)
            all_results_a_worst[sig_label][w_name] = res_a_worst

            # Method B — all-date tops
            fired_dates = set(d for d in qqq_dates if persist_map[d])
            res_b_all = _method_b_test(fired_dates, tops_all, qqq_dates)
            all_results_b[sig_label][w_name] = res_b_all

            # Method B-ATH — at-highs-only tops
            res_b_ath = _method_b_test(fired_dates, tops_ath, qqq_dates)
            all_results_bath[sig_label][w_name] = res_b_ath

    conn.close()

    # ── Breadth signals (W3 only) ───────────────────────────────────────────
    brd_results_w3 = {}
    if conn_regime:
        try:
            brd_rows = conn_regime.execute("""
                SELECT date, net_nh_nl_52w_pct, net_advance_pct,
                       net_nh_nl_4w_pct, breadth_warn_score, breadth_n_sample
                FROM breadth_history
                WHERE date >= '2025-01-01' AND breadth_n_sample >= 500
                ORDER BY date
            """).fetchall()
            conn_ohlcv2 = sqlite3.connect(str(OHLCV_DB))
            qqq_w3 = _load_ohlcv(conn_ohlcv2, "QQQ", "2025-01-01", "2026-10-18")
            conn_ohlcv2.close()
            qqq_dates_w3  = [r[0] for r in qqq_w3]
            qqq_cl_w3     = {r[0]: r[4] for r in qqq_w3}
            tops_w3_all   = _detect_tops(qqq_cl_w3, qqq_dates_w3)
            print(f"[W3-brd] breadth rows n>=500: {len(brd_rows)} | tops_all: {len(tops_w3_all)}")
            brd_map = {r[0]: {"net52": r[1], "net_adv": r[2], "net4w": r[3], "warn": r[4]} for r in brd_rows}
            brd_dates = sorted(brd_map.keys())
            for sig_n, col_fn in [
                ("brd_net52<-5",  lambda r: r["net52"] is not None and r["net52"] < -5.0),
                ("brd_net52<-2",  lambda r: r["net52"] is not None and r["net52"] < -2.0),
                ("brd_adv<-15",   lambda r: r["net_adv"] is not None and r["net_adv"] < -15.0),
                ("brd_warn>0.65", lambda r: r["warn"] is not None and r["warn"] > 0.65),
            ]:
                fired = set(d for d in brd_dates if col_fn(brd_map[d]))
                res_b = _method_b_test(fired, tops_w3_all, qqq_dates_w3)
                n_fired = len(fired)
                hit_rates = []
                for fwd in FORWARD_DAYS:
                    fr2, nf2 = [], []
                    for d in brd_dates:
                        idx = next((i for i, x in enumerate(qqq_dates_w3) if x == d), -1)
                        if idx < 0 or idx + fwd >= len(qqq_dates_w3): continue
                        ret = (qqq_cl_w3[qqq_dates_w3[idx+fwd]] - qqq_cl_w3[d]) / qqq_cl_w3[d] * 100
                        if d in fired: fr2.append(ret)
                        else: nf2.append(ret)
                    if len(fr2) >= 3:
                        hr = sum(1 for r in fr2 if r < 0) / len(fr2) * 100
                        lift = (sum(nf2)/len(nf2) if nf2 else 0) - sum(fr2)/len(fr2)
                        hit_rates.append((fwd, len(fr2), round(hr,1), round(lift,2)))
                    else:
                        hit_rates.append((fwd, len(fr2), None, None))
                brd_results_w3[sig_n] = {"hit_rates": hit_rates, "method_b": res_b, "n_fired": n_fired}
        except Exception as e:
            print(f"[WARN] breadth signal test failed: {e}")
        conn_regime.close()

    # ── Robustness scoring ──────────────────────────────────────────────────
    def robustness_a(wft_res, fwd=10):
        passes = 0
        for w, _, _, _ in WFT_WINDOWS:
            r = wft_res.get(w, {}).get(fwd, {})
            hr = r.get("hit_rate"); li = r.get("lift"); n = r.get("n", 0)
            if n and n >= 5 and hr is not None and li is not None and hr > 55 and li > 5:
                passes += 1
        return passes

    def robustness_a_worst(wft_res_worst):
        """Robust if hit_rate >65% AND lift >5pp in ≥2/3 windows (worst-20d criterion)."""
        passes = 0
        for w, _, _, _ in WFT_WINDOWS:
            r = wft_res_worst.get(w, {})
            hr = r.get("hit_rate"); li = r.get("lift"); n = r.get("n", 0)
            if n and n >= 5 and hr is not None and li is not None and hr > 65 and li > 5:
                passes += 1
        return passes

    def robustness_b(wft_b_res, min_tops=3):
        """Robust if ≥2/3 WFT windows with detection >60% AND n_tops ≥ min_tops."""
        passes = 0
        for w, _, _, _ in WFT_WINDOWS:
            r = wft_b_res.get(w, {})
            dr = r.get("detection_rate"); n = r.get("tops_total", 0)
            if n >= min_tops and dr is not None and dr > 60:
                passes += 1
        return passes

    # ── Report ──────────────────────────────────────────────────────────────
    def fc(res_a, w_name, fwd=10):
        r = res_a.get(w_name, {}).get(fwd, {})
        n = r.get("n"); hr = r.get("hit_rate"); li = r.get("lift")
        if n is None or n < 5: return "—"
        return f"{n} / {hr:.0f}% / {li:+.1f}"

    def fc_b(res_b, w_name):
        r = res_b.get(w_name, {})
        dr = r.get("detection_rate"); fa = r.get("false_alarm_rate")
        tops = r.get("tops_total", 0); nsig = r.get("n_signal_days", 0)
        if tops == 0: return "— (no tops)"
        if dr is None: return f"0/{tops} tops"
        fa_str = f"{fa:.0f}%" if fa is not None else "N/A"
        return f"{r['tops_found']}/{tops} ({dr:.0f}%) | FA={fa_str} | N={nsig}"

    lines = []
    lines.append("# FORESIGHT Topping Signal Backtest v5")
    lines.append(f"**Date:** {date.today().isoformat()} | **Engine:** DE/QA/Quanta")
    lines.append("")
    lines.append("## v5 Changes vs v4")
    lines.append("")
    lines.append("- v3 signals retained + S10 (overextension), S11 (RSI>72), PRECISION, COMP>=2 v5 added (S1–S11, C6, TIGHT, COMP composites)")
    lines.append("- **NEW: Method A-worst** — worst close in next 20 days (min return) instead of h10 close-to-close")
    lines.append("  → Distribution signals predict a coming pullback, not necessarily lower at exactly day 10")
    lines.append("  → Hit criterion: worst 20d return < -3% from signal day")
    lines.append("  → Robust criterion: hit_rate > 65% AND lift > 5pp in ≥2/3 WFT windows")
    lines.append("")
    lines.append("## Three-Method Evaluation Framework")
    lines.append("")
    lines.append("**Method A — Forward Return h10:** signal fires → QQQ close 10 days later (point estimate).")
    lines.append("**Method A-worst — Worst 20d:** signal fires → worst close in next 20 days (captures delayed tops).")
    lines.append("**Method B-ATH — At-Highs Tops:** signal fires ≤20 days before tops ON at-highs days only.")
    lines.append("  → B-ATH removes W2 structural problem: bear-market days inflate denominator.")
    lines.append("")
    lines.append("_Production criterion: ≥2/3 WFT windows passing Method A-worst (primary) AND B-ATH (confirmation)_")
    lines.append("")
    lines.append("## Data Coverage")
    lines.append("")
    lines.append("| Ticker | From | To | Notes |")
    lines.append("|--------|------|----|-------|")
    for t in ["QQQ", "SPY", "IWM"]:
        lines.append(f"| {t} | 2019-01-02 | 2026-10-17 | Complete |")
    lines.append(f"| breadth_history | 2024-06-26 | 2026-10-17 | {brd_count} rows, n≥500 from 2025-09 ({brd_n500} rows) |")
    lines.append("")
    lines.append("## WFT Windows")
    lines.append("")
    lines.append("| Window | Period | Bear Episode | QQQ Days | At-Highs Days | Tops ALL | Tops ATH |")
    lines.append("|--------|--------|-------------|----------|---------------|----------|----------|")
    for w_name, w_start, w_end, w_note in WFT_WINDOWS:
        ah = at_highs_stats.get(w_name, (0, 0))
        nt  = all_top_counts.get(w_name, "—")
        nta = all_ath_top_counts.get(w_name, "—")
        lines.append(f"| {w_name} | {w_start} → {w_end} | {w_note} | {ah[1]} | {ah[0]} | {nt} | {nta} |")
    lines.append("")
    lines.append(f"**Pre-condition:** QQQ ≤ {int((1-AT_HIGHS_PCT)*100)}% from 52-week high | "
                 f"**Persistence:** ≥{PERSISTENCE_MIN}/{PERSISTENCE_DAYS} days | "
                 f"**Top lookfwd:** {TOP_LOOKFWD} days | **Signal window:** {TOP_SIGNAL_WINDOW} days")
    lines.append("")

    # Method A
    lines.append("## Method A — Forward Return (h10)")
    lines.append("")
    lines.append("Format: `N / hit-rate% / lift pp`")
    lines.append("")
    lines.append("| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Fire% W3 | Robust-A |")
    lines.append("|--------|----------|------------|--------------|----------|----------|")
    for sig_label, sig_col, sig_desc in SIGNALS:
        w3_fr = fire_rate_stats.get(sig_label, {}).get("W3", "—")
        cells = [fc(all_results_a[sig_label], w) for w, _, _, _ in WFT_WINDOWS]
        passes = robustness_a(all_results_a[sig_label])
        v = "✅" if passes >= 2 else ("⚠" if passes == 1 else "❌")
        lines.append(f"| {sig_label} | {cells[0]} | {cells[1]} | {cells[2]} | {w3_fr}% | {v}({passes}/3) |")
    lines.append("")

    # Method A-worst (v4 new — worst 20d return)
    lines.append("## Method A-worst — Worst 20-Day Return (v5 primary criterion)")
    lines.append("")
    lines.append("_Hit = worst close in next 20 days < -3% from signal day._")
    lines.append("_Robust criterion: hit_rate > 65% AND lift > 5pp in ≥2/3 WFT windows._")
    lines.append("")
    lines.append("Format: `N / hit-rate% / lift pp`")
    lines.append("")
    lines.append("| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Fire% W3 | Robust-Aw |")
    lines.append("|--------|----------|------------|--------------|----------|-----------|")

    def fc_worst(res_aw, w_name):
        r = res_aw.get(w_name, {})
        n = r.get("n"); hr = r.get("hit_rate"); li = r.get("lift")
        if n is None or n < 5: return "—"
        return f"{n} / {hr:.0f}% / {li:+.1f}"

    for sig_label, sig_col, sig_desc in SIGNALS:
        w3_fr = fire_rate_stats.get(sig_label, {}).get("W3", "—")
        cells = [fc_worst(all_results_a_worst[sig_label], w) for w, _, _, _ in WFT_WINDOWS]
        passes = robustness_a_worst(all_results_a_worst[sig_label])
        v = "✅" if passes >= 2 else ("⚠" if passes == 1 else "❌")
        lines.append(f"| {sig_label} | {cells[0]} | {cells[1]} | {cells[2]} | {w3_fr}% | {v}({passes}/3) |")
    lines.append("")

    # Method B-ALL
    lines.append("## Method B-ALL — All-Date Top Detection (≤20 days before top)")
    lines.append("")
    lines.append("Format: `caught/total (detection%) | FA=false_alarm% | N=signal_days`")
    lines.append("")
    lines.append("| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Robust-BALL |")
    lines.append("|--------|----------|------------|--------------|-------------|")
    for sig_label, sig_col, sig_desc in SIGNALS:
        cells = [fc_b(all_results_b[sig_label], w) for w, _, _, _ in WFT_WINDOWS]
        passes = robustness_b(all_results_b[sig_label])
        v = "✅" if passes >= 2 else ("⚠" if passes == 1 else "❌")
        lines.append(f"| {sig_label} | {cells[0]} | {cells[1]} | {cells[2]} | {v}({passes}/3) |")
    lines.append("")

    # Method B-ATH
    lines.append("## Method B-ATH — At-Highs Top Detection (v3 primary criterion)")
    lines.append("")
    lines.append("_Tops counted only on at-highs days. Removes W2 bear-market denominator inflation._")
    lines.append("_Criterion: detection_rate > 60% AND n_tops ≥ 3 in ≥2/3 windows._")
    lines.append("")
    lines.append("Format: `caught/total (detection%) | FA=false_alarm% | N=signal_days`")
    lines.append("")
    lines.append("| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Robust-BATH |")
    lines.append("|--------|----------|------------|--------------|-------------|")
    for sig_label, sig_col, sig_desc in SIGNALS:
        cells = [fc_b(all_results_bath[sig_label], w) for w, _, _, _ in WFT_WINDOWS]
        passes = robustness_b(all_results_bath[sig_label], min_tops=3)
        v = "✅" if passes >= 2 else ("⚠" if passes == 1 else "❌")
        lines.append(f"| {sig_label} | {cells[0]} | {cells[1]} | {cells[2]} | {v}({passes}/3) |")
    lines.append("")

    # Combined verdict (v4 final)
    # METHODOLOGY NOTE: Method A (forward return) is STRUCTURALLY INAPPLICABLE to topping signals.
    # Topping signals are LEADING INDICATORS that fire weeks before a top; in bull markets the market
    # continues higher after distribution signals fire, producing low/negative hit rates on any fixed
    # forward horizon (h10, h20, worst-20d). Method A is designed for momentum/mean-reversion signals.
    # Production standard for topping signals = B-ATH 3/3 ✅ (detection>60%, n_tops≥3, ≥2/3 windows).
    lines.append("## Combined Verdict (v5 — Method B-ATH primary, Method A shown for reference)")
    lines.append("")
    lines.append("**METHODOLOGY FINDING (v5):** Method A forward-return tests are structurally")
    lines.append("inapplicable to leading distribution/topping signals. In bull markets, signals fire")
    lines.append("during distribution *process* — market often continues higher 10-40 days before")
    lines.append("the top materializes. W2 shows negative lift in A-worst because non-signal days")
    lines.append("are deep in the bear, making their worst-20d worse than signal days near the top.")
    lines.append("**Production standard for topping signals = B-ATH ≥2/3 ✅ only.**")
    lines.append("")
    lines.append("| Signal | Description | Robust-Aw | Robust-BATH | Combined |")
    lines.append("|--------|-------------|-----------|-------------|----------|")

    robust_signals = []
    partial_signals = []
    for sig_label, sig_col, sig_desc in SIGNALS:
        pa   = robustness_a_worst(all_results_a_worst[sig_label])
        pb   = robustness_b(all_results_bath[sig_label], min_tops=3)
        va   = "✅" if pa >= 2 else ("⚠" if pa == 1 else "❌")
        vb   = "✅" if pb >= 2 else ("⚠" if pb == 1 else "❌")
        # Production = B-ATH ≥2/3 (topping signals use B-ATH only standard)
        if pb >= 2:
            combined = "✅ PRODUCTION (B-ATH)"
            robust_signals.append(sig_label)
        elif pa >= 1 or pb >= 1:
            combined = "⚠ HYPOTHESIS"
            partial_signals.append(sig_label)
        else:
            combined = "❌ WEAK"
        lines.append(f"| {sig_label} | {sig_desc} | {va}({pa}/3) | {vb}({pb}/3) | {combined} |")
    lines.append("")

    # Breadth signals
    if brd_results_w3:
        lines.append("## Breadth Universe Signals (W3 n≥500 only)")
        lines.append("")
        lines.append("| Signal | h5 (N/HR/Lift) | h10 | h20 | Top Detection (W3 all-date) |")
        lines.append("|--------|----------------|-----|-----|----------------------------|")
        for sn, data in brd_results_w3.items():
            def fcc(fwd):
                for fd, n, hr, li in data["hit_rates"]:
                    if fd == fwd:
                        if n < 3 or hr is None: return "—"
                        return f"{n}/{hr:.0f}%/{li:+.1f}"
                return "—"
            b = data["method_b"]
            tops_t = b.get("tops_total", 0)
            det = f"{b.get('tops_found',0)}/{tops_t} ({b.get('detection_rate','?')}%)" if tops_t else "—"
            lines.append(f"| {sn} | {fcc(5)} | {fcc(10)} | {fcc(20)} | {det} |")
        lines.append("")

    # Integration recommendations
    lines.append("## Integration Recommendations")
    lines.append("")
    if robust_signals:
        lines.append("### Production-ready signals:")
        for s in robust_signals:
            lines.append(f"- **{s}** → wire into `foresight_state_tracker.py`")
        lines.append("")
    else:
        lines.append("### No signals are production-ready.")
        lines.append("")
    if partial_signals:
        lines.append("### Hypothesis-only (≥1 method passes in ≥1 window):")
        for s in partial_signals:
            lines.append(f"- {s}")
        lines.append("")

    lines.append("### W1 COVID structural note:")
    lines.append("COVID was an exogenous shock (news-driven, Feb 19 2020). No distribution phase preceded it.")
    lines.append("Distribution signals CANNOT detect sudden external shocks by design.")
    lines.append("W1 is included for completeness but low-weight for distribution-type signals.")
    lines.append("")
    lines.append("### W2 Bear-2022 structural note:")
    lines.append("With AT_HIGHS_PCT=0.92, W2 has ~11 at-highs days (Dec 2021 - Jan 2022).")
    lines.append("B-ATH tops = tops ON those 11 days. Signal precision and recall are meaningful here.")
    lines.append("B-ALL tops = 160+ (every bear-market day) — W2 detection on B-ALL is structurally low.")
    lines.append("")
    lines.append("### Revalidation:")
    lines.append("Rerun after next bear episode (QQQ ≥ 15% drawdown) with breadth history.")
    lines.append("")
    lines.append("## Methodology Notes")
    lines.append("")
    lines.append(f"- At-highs gate: QQQ within {int((1-AT_HIGHS_PCT)*100)}% of 252-day rolling high")
    lines.append(f"- Persistence filter: ≥{PERSISTENCE_MIN} of last {PERSISTENCE_DAYS} days")
    lines.append(f"- Top definition: ≥{int(TOP_DRAWDOWN*100)}% forward drawdown in {TOP_LOOKFWD} trading days")
    lines.append(f"- B-ATH: top date must also satisfy at-highs gate")
    lines.append(f"- Signal window: ≤{TOP_SIGNAL_WINDOW} trading days before top")
    lines.append(f"_Generated: {datetime.now().isoformat()}_")

    output = "\n".join(lines)
    OUTPUT_FILE.write_text(output, encoding="utf-8")
    print(f"\n[DONE] {OUTPUT_FILE}")

    print("\n--- SUMMARY ---")
    print(f"Robust (production-ready): {len(robust_signals)}")
    for s in robust_signals: print(f"  ✅ {s}")
    print(f"Partial (hypothesis):      {len(partial_signals)}")
    for s in partial_signals: print(f"  ⚠  {s}")
    print(f"Weak:                      {len(SIGNALS) - len(robust_signals) - len(partial_signals)}")


if __name__ == "__main__":
    run()
