"""
foresight_wft_v11.py  —  Size Modifier Optimization + Graduated Modifier Test
DE-team build, 2026-10-17.

Questions answered:
  Q1. Is 0.75 the optimal size modifier, or does 0.5/0.6/0.85 perform better?
  Q2. Does a GRADUATED modifier (sized by warn severity) beat a flat 0.75?
  Q3. What is the cost of each extra 5% size reduction (risk/reward tradeoff)?

Method: Walk-Forward Test (anchored expanding window)
  SEED=250 trading days (~1 year)
  STEP=45  trading days
  FWD=10   (already baked into timing_records.csv fwd2w column)

Graduated modifier formula:
  warn < 0.45  → size = 0.50  (high caution)
  warn 0.45-0.55 → size = 0.65 (moderate caution)
  warn > 0.55  → size = 0.75  (mild caution, current default)

Run: python -X utf8 scripts/pre_compute/foresight_wft_v11.py
"""

import csv, statistics
from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parents[2]
CSV_PATH = BASE_DIR / "data" / "regime" / "timing_records.csv"

SEED = 250
STEP = 45
DAYS_FLOOR = 1  # minimum days below MA20 before CAUTION fires

# Import threshold from single source of truth
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.pre_compute.foresight_constants import CAUTION_THRESHOLD as WARN_THRESHOLD, CAUTION_SCORE_FLOOR as _TIER_LOW

# ── Size modifier candidates to test ─────────────────────────────────────────
FIXED_MODIFIERS = [1.0, 0.85, 0.75, 0.65, 0.55, 0.50]


def _graduated_modifier(warn_val: float) -> float:
    """Graduated size modifier based on warn severity."""
    if warn_val >= 0.60:          return 0.50
    elif warn_val >= WARN_THRESHOLD: return 0.65
    elif warn_val >= _TIER_LOW:   return 0.75  # below CAUTION_THRESHOLD, for research only
    else:                         return 1.00  # not in CAUTION


def load_records():
    rows = list(csv.DictReader(open(str(CSV_PATH), encoding="utf-8")))
    records = []
    for r in rows:
        try:
            records.append({
                "date":    r["date"],
                "ma20d":   float(r["ma20d"]),
                "warn":    float(r["warn"]),
                "fwd2w":   float(r["fwd2w"]),
                "ma50d":   float(r.get("ma50d", 0) or 0),
            })
        except (ValueError, KeyError):
            pass
    return records


def _is_caution(rec: dict) -> bool:
    """Raw CAUTION signal: QQQ below MA20 AND warn >= threshold."""
    return rec["ma20d"] < 0 and rec["warn"] >= WARN_THRESHOLD


def _simulate_with_modifier(records: list, modifier_fn) -> dict:
    """
    Simulate portfolio using size modifier applied on CAUTION days.
    modifier_fn(warn) -> float (e.g. 0.75 when CAUTION, 1.0 otherwise)

    Returns: dict of per-day results and summary stats.
    """
    # Track compounded return
    # Assumption: on non-caution days = full exposure (1.0), always invested
    # On caution days: size = modifier, (1-modifier) in cash/low-vol
    # Return per day = fwd2w * size + 0 * (1-size)
    # = fwd2w * size  (cash return = 0 for simplicity)
    daily_returns = []
    n_caution = 0
    for rec in records:
        is_caut = _is_caution(rec)
        if is_caut:
            mod = modifier_fn(rec["warn"])
            n_caution += 1
        else:
            mod = 1.0
        # fwd2w is already a 10-day return fraction
        daily_returns.append(rec["fwd2w"] * mod)

    total_return = sum(daily_returns)
    n = len(daily_returns)
    std = statistics.stdev(daily_returns) if n > 1 else 0.001
    sharpe = (total_return / n * 252 / 10) / (std * (252 / 10) ** 0.5) if std > 0 else 0

    # Max drawdown from compounded NAV (nav *= (1+r) not nav += r)
    nav = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in daily_returns:
        nav *= (1 + r)
        if nav > peak:
            peak = nav
        dd = (nav - peak) / peak  # drawdown as fraction of peak
        if dd < max_dd:
            max_dd = dd

    return {
        "total_return_pct":   round(total_return * 100, 2),
        "sharpe":             round(sharpe, 3),
        "max_dd_pct":         round(max_dd * 100, 2),
        "n_caution_days":     n_caution,
        "pct_caution":        round(n_caution / n * 100, 1) if n > 0 else 0,
        "n_total":            n,
    }


def _wft_fold(records: list, train_end_idx: int, test_end_idx: int, modifier_fn) -> dict:
    """One WFT fold: train on [:train_end], test on [train_end:test_end]."""
    test = records[train_end_idx:test_end_idx]
    if not test:
        return None
    result = _simulate_with_modifier(test, modifier_fn)
    result["train_n"] = train_end_idx
    result["test_n"] = len(test)
    result["test_start"] = test[0]["date"]
    result["test_end"] = test[-1]["date"]
    return result


def run_wft_for_modifier(records: list, modifier_fn, label: str):
    """Run full WFT for one modifier function."""
    n = len(records)
    if n < SEED + STEP:
        print(f"  Insufficient data (n={n})")
        return None

    folds = []
    train_end = SEED
    while train_end + STEP <= n:
        test_end = min(train_end + STEP, n)
        fold = _wft_fold(records, train_end, test_end, modifier_fn)
        if fold:
            folds.append(fold)
        train_end += STEP

    if not folds:
        return None

    # Aggregate across folds
    total_rets = [f["total_return_pct"] for f in folds]
    sharpes    = [f["sharpe"] for f in folds]
    max_dds    = [f["max_dd_pct"] for f in folds]
    n_folds    = len(folds)
    positive_folds = sum(1 for r in total_rets if r > 0)

    out = {
        "label":           label,
        "n_folds":         n_folds,
        "positive_folds":  positive_folds,
        "avg_return":      round(statistics.mean(total_rets), 2),
        "avg_sharpe":      round(statistics.mean(sharpes), 3),
        "avg_max_dd":      round(statistics.mean(max_dds), 2),
        "worst_fold_ret":  round(min(total_rets), 2),
        "best_fold_ret":   round(max(total_rets), 2),
        "fold_results":    folds,
    }
    return out


def _modifier_fn_fixed(modifier: float):
    """Factory: returns a modifier_fn that returns `modifier` when CAUTION, 1.0 otherwise."""
    def fn(warn_val: float) -> float:
        # Called only when _is_caution is True (warn >= 0.45 already)
        return modifier
    return fn


def _modifier_fn_graduated(warn_val: float) -> float:
    return _graduated_modifier(warn_val)


def main():
    print("=" * 65)
    print("FORESIGHT WFT v11 — Size Modifier Optimization")
    print("=" * 65)

    records = load_records()
    if not records:
        print(f"[ERROR] No records in {CSV_PATH}")
        return

    n = len(records)
    print(f"Records: {n}  ({records[0]['date']} to {records[-1]['date']})")
    print(f"WFT: SEED={SEED}, STEP={STEP}, FWD=10d")
    print(f"CAUTION trigger: ma20d<0 AND warn>={WARN_THRESHOLD}")
    print()

    # ── Section 1: Fixed modifiers ────────────────────────────────────────────
    print("SECTION 1: Fixed Size Modifiers")
    print("-" * 65)
    print(f"{'Modifier':<12} {'Folds':<7} {'Pos%':<7} {'AvgRet%':<9} {'AvgSharpe':<11} {'AvgDD%':<9} {'WorstFold%':<11}")
    print("-" * 65)

    results = {}
    for mod in FIXED_MODIFIERS:
        label = f"SIZE={mod:.2f}" if mod < 1.0 else "BASELINE(1.0)"
        fn = _modifier_fn_fixed(mod)
        r = run_wft_for_modifier(records, fn, label)
        if r:
            results[mod] = r
            pos_pct = round(r["positive_folds"] / r["n_folds"] * 100, 0)
            print(f"  {label:<10} {r['n_folds']:<7} {pos_pct:<7.0f} {r['avg_return']:<9.2f} {r['avg_sharpe']:<11.3f} {r['avg_max_dd']:<9.2f} {r['worst_fold_ret']:<11.2f}")

    print()

    # ── Section 2: Graduated modifier ────────────────────────────────────────
    print("SECTION 2: Graduated Modifier (warn-based)")
    print("  warn>=0.60 → 0.50 | warn>=0.50 → 0.65 | warn>=0.45 → 0.75")
    print("-" * 65)

    r_grad = run_wft_for_modifier(records, _modifier_fn_graduated, "GRADUATED")
    if r_grad:
        pos_pct = round(r_grad["positive_folds"] / r_grad["n_folds"] * 100, 0)
        print(f"  {'GRADUATED':<10} {r_grad['n_folds']:<7} {pos_pct:<7.0f} {r_grad['avg_return']:<9.2f} {r_grad['avg_sharpe']:<11.3f} {r_grad['avg_max_dd']:<9.2f} {r_grad['worst_fold_ret']:<11.2f}")

    print()

    # ── Section 3: Marginal cost of size reduction ────────────────────────────
    print("SECTION 3: Marginal Cost Per 5% Size Reduction")
    print("-" * 65)
    baseline = results.get(1.0, {})
    if baseline:
        base_ret = baseline["avg_return"]
        base_dd  = baseline["avg_max_dd"]
        for mod in [0.85, 0.75, 0.65, 0.55, 0.50]:
            r = results.get(mod)
            if r:
                ret_cost  = r["avg_return"] - base_ret
                dd_benefit = r["avg_max_dd"] - base_dd  # negative = improvement
                print(f"  SIZE={mod:.2f}: AvgRet delta={ret_cost:+.2f}% | AvgDD delta={dd_benefit:+.2f}%  (neg DD = improvement)")
        print()

    # ── Section 4: Current production setting ────────────────────────────────
    print("SECTION 4: Production Recommendation")
    print("-" * 65)
    prod = results.get(0.75)
    base = results.get(1.0)
    if prod and base:
        ret_delta = prod["avg_return"] - base["avg_return"]
        dd_delta  = prod["avg_max_dd"] - base["avg_max_dd"]
        pos_pct_prod = round(prod["positive_folds"] / prod["n_folds"] * 100)
        pos_pct_base = round(base["positive_folds"] / base["n_folds"] * 100)
        print(f"  Current production: SIZE=0.75")
        print(f"  vs BASELINE: AvgRet {ret_delta:+.2f}% | AvgDD {dd_delta:+.2f}% | Pos folds {pos_pct_prod}% vs {pos_pct_base}%")

        # Find best modifier
        best_mod = max(results.keys(), key=lambda m: results[m]["avg_sharpe"])
        best = results[best_mod]
        print()
        print(f"  Best by avg_sharpe: SIZE={best_mod:.2f} → sharpe={best['avg_sharpe']:.3f}")
        if best_mod != 0.75:
            print(f"  → RECOMMENDATION: Consider SIZE={best_mod:.2f} (current=0.75)")
        else:
            print(f"  → CONFIRMED: SIZE=0.75 is optimal on avg_sharpe")

    # ── Section 5: Fold details for SIZE=0.75 ────────────────────────────────
    print()
    print("SECTION 5: Fold Details — SIZE=0.75 (current production)")
    print("-" * 65)
    if prod:
        print(f"  {'Test Range':<28} {'Ret%':<8} {'Sharpe':<8} {'DD%':<8} {'Caution%':<10}")
        print(f"  {'-'*24:<28} {'-'*6:<8} {'-'*6:<8} {'-'*6:<8} {'-'*8:<10}")
        for f in prod["fold_results"]:
            rng = f"{f['test_start']} – {f['test_end']}"
            print(f"  {rng:<28} {f['total_return_pct']:<8.2f} {f['sharpe']:<8.3f} {f['max_dd_pct']:<8.2f} {f['pct_caution']:<10.1f}")

    print()
    print("=" * 65)
    print("CAUTION: N=1 bull cycle (2025-2026). Hypothesis only.")
    print("Recalibrate when N>=3 distinct market cycles.")
    print("=" * 65)


if __name__ == "__main__":
    main()
