"""
build_timing_tables.py  —  Production timing table builder (FORESIGHT v2)
scripts/pre_compute/build_timing_tables.py

Builds regime-conditional probability tables from ohlcv.db.
Saves: data/regime/timing_tables.json

Changes from scratchpad version (v1 → v2):
  - Sub-regime per record: EXTENDED / NORMAL / CORRECTION (QQQ vs MA50)
  - Regime-conditional tables stored alongside global tables
  - TABLE_DUPLICATION_DETECTED metadata (dd6m == dd52w in bull market)
  - Row-level records saved to data/regime/timing_records.csv (for WFT)
  - All bin definitions documented in meta

Run: python -X utf8 scripts/pre_compute/build_timing_tables.py
Runner: manual only (re-run when new ohlcv.db data arrives, ~monthly)
"""

import sqlite3, statistics, json, csv
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path(__file__).resolve().parents[2]
DB       = BASE_DIR / "data" / "ohlcv.db"
OUT      = BASE_DIR / "data" / "regime" / "timing_tables.json"
OUT_CSV  = BASE_DIR / "data" / "regime" / "timing_records.csv"
FWD      = 10   # forward days (FWD=10 = 2 trading weeks)

# ── Bin definitions ──────────────────────────────────────────────────────────
# Must match foresight_wft*.py and market_regime.py exactly.
MA_BINS   = [("<0%",      (-999, 0   )),
             ("0-2%",     (0,    2   )),
             ("2-5%",     (2,    5   )),
             ("5-10%",    (5,    10  )),
             (">10%",     (10,   999 ))]
WARN_BINS = [("LOW",      (0,    0.30)),
             ("MODERATE", (0.30, 0.50)),
             ("HIGH",     (0.50, 0.70)),
             ("EXTREME",  (0.70, 999 ))]
DD_BINS   = [("0to-3%",   (-3,   0   )),
             ("-3to-7%",  (-7,   -3  )),
             ("-7to-12%", (-12,  -7  )),
             ("-12to-20%",(-20,  -12 )),
             ("<-20%",    (-999, -20 ))]
OS_BINS   = [("LOW",      (0,    0.30)),
             ("MODERATE", (0.30, 0.50)),
             ("HIGH",     (0.50, 0.70)),
             ("EXTREME",  (0.70, 999 ))]

# Sub-regime thresholds (QQQ distance from MA50)
# EXTENDED:   price > +5% above MA50   (bull running hot)
# NORMAL:     price 0% to +5% above MA50 (healthy bull)
# CORRECTION: price < 0% of MA50       (intra-bull pullback)
SUBREG_EXTENDED   =  5.0
SUBREG_CORRECTION =  0.0


def in_bin(v, lo, hi):
    if v is None: return False
    if lo == -999: return v < hi
    if hi == 999:  return v >= lo
    return lo <= v < hi


def label(p):
    if p is None: return "INSUFFICIENT_DATA"
    if p > 75: return "STRONG_BUY"
    if p > 65: return "BUY"
    if p > 55: return "MILD_BUY"
    if p > 45: return "NEUTRAL"
    if p > 35: return "MILD_RISK"
    if p > 25: return "RISK"
    return "EXTREME_RISK"


def build_table(records_subset, row_key, row_bins, col_key, col_bins, min_n=5):
    tbl = {}
    for rl, (rlo, rhi) in row_bins:
        tbl[rl] = {}
        for cl, (clo, chi) in col_bins:
            vals = [r["fwd2w"] for r in records_subset
                    if in_bin(r[row_key], rlo, rhi) and in_bin(r[col_key], clo, chi)]
            n = len(vals)
            if n >= min_n:
                p   = round(sum(1 for v in vals if v > 0) / n * 100, 1)
                med = round(statistics.median(vals) * 100, 2)
                artifact = (p == 100.0 or p == 0.0)
                tbl[rl][cl] = {
                    "p2w": p, "n": n, "median": med,
                    "label": label(p), "artifact": artifact,
                }
            else:
                tbl[rl][cl] = {"p2w": None, "n": n, "median": None,
                               "label": "INSUFFICIENT_DATA", "artifact": False}
    return tbl


def subreg(ma50d):
    """Classify QQQ sub-regime from MA50 distance."""
    if ma50d is None: return "UNKNOWN"
    if ma50d >= SUBREG_EXTENDED:   return "EXTENDED"
    if ma50d >= SUBREG_CORRECTION: return "NORMAL"
    return "CORRECTION"


# ── Load data ────────────────────────────────────────────────────────────────
print("Loading ohlcv.db...")
conn  = sqlite3.connect(str(DB))
rows  = conn.execute(
    "SELECT ticker, date, close, volume FROM ohlcv "
    "WHERE close IS NOT NULL AND date >= '2021-01-01' ORDER BY ticker, date"
).fetchall()
conn.close()

by_ticker = defaultdict(lambda: {"dates": [], "closes": [], "volumes": []})
for tkr, dt, cl, vol in rows:
    by_ticker[tkr]["dates"].append(dt)
    by_ticker[tkr]["closes"].append(cl)
    by_ticker[tkr]["volumes"].append(vol or 0)

all_dates   = sorted(set(r[1] for r in rows if r[1] >= "2022-01-01"))
date_to_idx = {d: i for i, d in enumerate(all_dates)}
ticker_date_idx = {
    tkr: {d: i for i, d in enumerate(data["dates"])}
    for tkr, data in by_ticker.items()
}

daily_up_vol = defaultdict(float)
daily_dn_vol = defaultdict(float)
for tkr, data in by_ticker.items():
    for i in range(1, len(data["dates"])):
        dt2 = data["dates"][i]
        if dt2 < "2021-06-01": continue
        ct, cp = data["closes"][i], data["closes"][i - 1]
        if ct is None or cp is None: continue
        vt = data["volumes"][i]
        if ct > cp:   daily_up_vol[dt2] += vt
        elif ct < cp: daily_dn_vol[dt2] += vt

print("Computing breadth per date (~10-30s)...")
daily_breadth = {}
for dt2 in all_dates:
    idx_now = date_to_idx[dt2]
    last15  = all_dates[max(0, idx_now - 14):idx_now + 1]
    tu = sum(daily_up_vol.get(d2, 0) for d2 in last15)
    td = sum(daily_dn_vol.get(d2, 0) for d2 in last15)
    uv15d = tu / (tu + td) if (tu + td) > 0 else 0.5
    ab50 = nh13w = nl13w = nt = 0
    for tkr, data in by_ticker.items():
        idx = ticker_date_idx[tkr].get(dt2)
        if idx is None or idx < 50: continue
        cc = data["closes"]
        c  = cc[idx]
        if c is None: continue
        seg50 = [x for x in cc[max(0, idx - 49):idx + 1] if x is not None]
        if len(seg50) < 20: continue
        ma50 = sum(seg50) / len(seg50)
        seg63 = [x for x in cc[max(0, idx - 62):idx + 1] if x is not None]
        if len(seg63) >= 10:
            if c >= max(seg63) * 0.999: nh13w += 1
            elif c <= min(seg63) * 1.001: nl13w += 1
        if c > ma50: ab50 += 1
        nt += 1
    if nt < 50: continue
    daily_breadth[dt2] = {
        "pma50": ab50 / nt * 100, "uv15d": uv15d,
        "nh13w": nh13w, "nl13w": nl13w,
    }


def sma(c, n):
    v = [x for x in c[-n:] if x is not None]
    return sum(v) / len(v) if len(v) >= n // 2 else None


def ddw(c, w):
    s = [x for x in c[-w:] if x is not None]
    return (c[-1] - max(s)) / max(s) * 100 if s else None


def oversold(b):
    pma50 = b["pma50"]; uv = b["uv15d"] * 100
    nhnl  = b["nh13w"] / (b["nh13w"] + b["nl13w"] + 0.001)
    return min(1, max(0,
        (100 - pma50) / 100 * 0.40 +
        (1 - min(uv / 100, 1)) * 0.35 +
        (1 - nhnl) * 0.25
    ))


def warn(b):
    pma50 = b["pma50"]; uv = b["uv15d"] * 100
    nhnl  = b["nh13w"] / (b["nh13w"] + b["nl13w"] + 0.001)
    vbd   = pma50 - uv; vn = max(0, min(1, (vbd + 30) / 60))
    return min(1, max(0,
        0.24 * vn + 0.19 * (100 - pma50) / 100 +
        0.22 * (1 - nhnl) + 0.35 * (1 - min(uv / 100, 1))
    ))


qqq    = by_ticker["QQQ"]
qdates = qqq["dates"]
qcl    = qqq["closes"]

records = []
for i in range(252, len(qdates) - FWD):
    dt2 = qdates[i]
    if dt2 not in daily_breadth: continue
    c = qcl[i]
    if c is None: continue
    cl   = qcl[:i + 1]
    ma20 = sma(cl, 20);  ma50 = sma(cl, 50);  ma200 = sma(cl, 200)
    if not ma20 or not ma50: continue
    b = daily_breadth[dt2]
    ma20d = (c - ma20) / ma20 * 100
    ma50d = (c - ma50) / ma50 * 100
    dd6m  = ddw(cl, 126)
    # prior_10d_return: momentum direction entering this signal zone
    p10d  = None
    if i >= 10 and qcl[i - 10] is not None:
        p10d = (c - qcl[i - 10]) / qcl[i - 10] * 100
    if p10d is not None and p10d > 2.0:    mdir = "RISING"
    elif p10d is not None and p10d < -2.0: mdir = "FALLING"
    else:                                  mdir = "FLAT"
    qqq_dist_200dma = round((c - ma200) / ma200 * 100, 3) if ma200 else None
    records.append({
        "date":             dt2,
        "ma20d":            ma20d,
        "ma50d":            ma50d,
        "dd3m":             ddw(cl, 63),
        "dd6m":             dd6m,
        "dd52w":            ddw(cl, 252),
        "warn":             warn(b),
        "oversold":         oversold(b),
        "fwd2w":            (qcl[i + FWD] - c) / c,
        "subreg":           subreg(ma50d),
        "prior_10d":        round(p10d, 3) if p10d is not None else None,
        "momentum_dir":     mdir,
        # Issue 13: regime stratification columns (pct breadth + qqq distance + up-vol)
        "pct_above_50dma":  round(b["pma50"], 2),
        "up_vol_ratio":     round(b["uv15d"], 4),
        "qqq_dist_200dma":  qqq_dist_200dma,
    })

N_total   = len(records)
base_rate = round(sum(1 for r in records if r["fwd2w"] > 0) / N_total * 100, 1)
print(f"Records: {N_total}  ({records[0]['date']} to {records[-1]['date']})  base={base_rate}%")

# Sub-regime counts
src = defaultdict(int)
for r in records: src[r["subreg"]] += 1
print(f"Sub-regimes: {dict(src)}")

# ── Check for dd6m == dd52w duplication ─────────────────────────────────────
identical_pairs = sum(
    1 for r in records
    if r["dd6m"] is not None and r["dd52w"] is not None
    and abs(r["dd6m"] - r["dd52w"]) < 0.001
)
duplication_detected = (identical_pairs / N_total > 0.95)
if duplication_detected:
    print(f"TABLE_DUPLICATION_DETECTED: dd6m == dd52w in {identical_pairs}/{N_total} records "
          f"(bull market characteristic — 6M high = 52W high)")

# ── Build tables ─────────────────────────────────────────────────────────────
# Global tables (all regimes combined — used by market_regime.py v1)
tbl_topping_ma20_warn = build_table(records, "ma20d", MA_BINS,  "warn",     WARN_BINS)
tbl_bottoming_dd6m_os = build_table(records, "dd6m",  DD_BINS,  "oversold", OS_BINS)

# Regime-conditional tables (v2)
reg_extended   = [r for r in records if r["subreg"] == "EXTENDED"]
reg_normal     = [r for r in records if r["subreg"] == "NORMAL"]
reg_correction = [r for r in records if r["subreg"] == "CORRECTION"]

print(f"Regime-conditional N: EXTENDED={len(reg_extended)} NORMAL={len(reg_normal)} CORRECTION={len(reg_correction)}")

tbl_topping_extended   = build_table(reg_extended,   "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)
tbl_topping_normal     = build_table(reg_normal,     "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)
tbl_topping_correction = build_table(reg_correction, "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)

tbl_bottoming_extended   = build_table(reg_extended,   "dd6m", DD_BINS, "oversold", OS_BINS, min_n=5)
tbl_bottoming_normal     = build_table(reg_normal,     "dd6m", DD_BINS, "oversold", OS_BINS, min_n=5)
tbl_bottoming_correction = build_table(reg_correction, "dd6m", DD_BINS, "oversold", OS_BINS, min_n=5)

# Momentum-conditional tables (v3 — fixes zone reversals)
mom_rising  = [r for r in records if r["momentum_dir"] == "RISING"]
mom_flat    = [r for r in records if r["momentum_dir"] == "FLAT"]
mom_falling = [r for r in records if r["momentum_dir"] == "FALLING"]
print(f"Momentum-conditional N: RISING={len(mom_rising)} FLAT={len(mom_flat)} FALLING={len(mom_falling)}")

tbl_topping_rising   = build_table(mom_rising,   "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)
tbl_topping_flat     = build_table(mom_flat,     "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)
tbl_topping_falling  = build_table(mom_falling,  "ma20d", MA_BINS, "warn", WARN_BINS, min_n=5)

# ── Write CSV (for WFT use) ──────────────────────────────────────────────────
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "date", "ma20d", "ma50d", "dd3m", "dd6m", "dd52w",
        "warn", "oversold", "fwd2w", "subreg", "prior_10d", "momentum_dir",
        "pct_above_50dma", "up_vol_ratio", "qqq_dist_200dma",
    ])
    writer.writeheader()
    for r in records:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in r.items()})
print(f"Records CSV -> {OUT_CSV}")

# ── Write JSON ────────────────────────────────────────────────────────────────
out = {
    "meta": {
        "n_records":             N_total,
        "base_rate":             base_rate,
        "fwd_days":              FWD,
        "date_range":            [records[0]["date"], records[-1]["date"]],
        "duplication_detected":  duplication_detected,
        "duplication_note":      "dd6m == dd52w in bull market (6M high = 52W high). "
                                 "dd52w table is structurally equivalent in current data.",
        "subreg_counts":         dict(src),
        "subreg_thresholds": {
            "EXTENDED":   f"QQQ > +{SUBREG_EXTENDED}% above MA50",
            "NORMAL":     f"QQQ 0% to +{SUBREG_EXTENDED}% above MA50",
            "CORRECTION": f"QQQ below MA50",
        },
        "momentum_thresholds": {
            "RISING":  "prior_10d_return > +2%",
            "FLAT":    "prior_10d_return -2% to +2%",
            "FALLING": "prior_10d_return < -2%",
        },
        "hypothesis_note":       "HYPOTHESIS — 1 bull cycle (2025-2026). "
                                 "N≥50 OOS per regime required before production use.",
        "version":               "v2-regime-conditional",
    },
    # Global tables (used by market_regime.py _compute_foresight)
    "topping_ma20_warn":  tbl_topping_ma20_warn,
    "bottoming_dd6m_os":  tbl_bottoming_dd6m_os,
    # Regime-conditional tables (used by foresight_wft_v2.py)
    "topping_ma20_warn_EXTENDED":   tbl_topping_extended,
    "topping_ma20_warn_NORMAL":     tbl_topping_normal,
    "topping_ma20_warn_CORRECTION": tbl_topping_correction,
    "bottoming_dd6m_os_EXTENDED":   tbl_bottoming_extended,
    "bottoming_dd6m_os_NORMAL":     tbl_bottoming_normal,
    "bottoming_dd6m_os_CORRECTION": tbl_bottoming_correction,
    # Momentum-conditional tables (v3 — fixes zone reversals)
    "topping_ma20_warn_RISING":   tbl_topping_rising,
    "topping_ma20_warn_FLAT":     tbl_topping_flat,
    "topping_ma20_warn_FALLING":  tbl_topping_falling,
    # Bin definitions (canonical reference)
    "bin_definitions": {
        "ma20_bins":  {k: list(v) for k, v in MA_BINS},
        "warn_bins":  {k: list(v) for k, v in WARN_BINS},
        "dd_bins":    {k: list(v) for k, v in DD_BINS},
        "os_bins":    {k: list(v) for k, v in OS_BINS},
    },
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(f"Timing tables JSON -> {OUT}")
print(f"Base rate: {base_rate}%  N={N_total}")
print(f"Sub-regime tables: EXTENDED(N={len(reg_extended)}) NORMAL(N={len(reg_normal)}) CORRECTION(N={len(reg_correction)})")


def run():
    """Runner entry point — re-executes this module as a subprocess so module-level code runs fresh."""
    import subprocess, sys
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(Path(__file__))],
        capture_output=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"build_timing_tables exited {result.returncode}")
