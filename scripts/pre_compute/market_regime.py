"""
market_regime.py -- A01 Market Health Engine
Classifies daily market regime using breadth from ohlcv.db.
Writes data/regime/market_health.json + breadth_history SQLite table.
Run: python -X utf8 scripts/pre_compute/market_regime.py
"""
import sys, json, sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

# FORESIGHT threshold — single source of truth
try:
    _pre = Path(__file__).resolve().parent
    if str(_pre) not in sys.path:
        sys.path.insert(0, str(_pre))
    from foresight_constants import (
        CAUTION_THRESHOLD as _FORESIGHT_CAUTION_THRESHOLD,
        ENTRY_QUALITY_QQQ_DIST_MIN as _ENTRY_QQQ_DIST_MIN,
        ENTRY_QUALITY_PCT50_LOW    as _ENTRY_PCT50_LOW,
        ENTRY_QUALITY_PCT50_HIGH   as _ENTRY_PCT50_HIGH,
    )
except ImportError:
    _FORESIGHT_CAUTION_THRESHOLD = 0.50
    _ENTRY_QQQ_DIST_MIN = 5.0
    _ENTRY_PCT50_LOW    = 35.0
    _ENTRY_PCT50_HIGH   = 50.0

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH  = BASE_DIR / "data" / "ohlcv.db"
OUT_DIR  = BASE_DIR / "data" / "regime"
OUT_FILE = OUT_DIR / "market_health.json"
MACRO_DB = BASE_DIR / "data" / "macro" / "macro_series.db"


def _init_breadth_table(conn):
    sql = (
        "CREATE TABLE IF NOT EXISTS breadth_history ("
        "    date                TEXT PRIMARY KEY,"
        "    pct_above_50dma     REAL,"
        "    pct_above_200dma    REAL,"
        "    ad_advances         INTEGER,"
        "    ad_declines         INTEGER,"
        "    net_advances        INTEGER,"
        "    new_highs           INTEGER,"
        "    new_lows            INTEGER,"
        "    up_volume           INTEGER,"
        "    down_volume         INTEGER,"
        "    up_volume_ratio_15d REAL,"
        "    breadth_n_sample    INTEGER,"
        "    mcclellan_oscillator REAL,"
        "    mcclellan_summation  REAL,"
        "    created_at TEXT DEFAULT (date('now'))"
        ")"
    )
    conn.execute(sql)
    # Add new columns if they don't exist (idempotent ALTER TABLE — SQLite has no IF NOT EXISTS)
    for _col_def in [
        "pct_above_5dma REAL",
        "nh13w_pct REAL",
        "nl13w_pct REAL",
        "breadth_warn_score REAL",
        "nh52w_pct REAL",
        "nl52w_pct REAL",
        "nh4w_pct REAL",
        "nl4w_pct REAL",
        "net_nh_nl_4w_pct REAL",
        "net_nh_nl_52w_pct REAL",
        "net_advance_pct REAL",
        "net_ma50_pct REAL",
        "net_upvol_pct REAL",
    ]:
        try:
            conn.execute(f"ALTER TABLE breadth_history ADD COLUMN {_col_def}")
        except Exception:
            pass  # column already exists
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ohlcv_date_close ON ohlcv(date, ticker, close)"
    )
    conn.commit()


def _score_factor_b(ratio):
    if ratio >= 0.62: return 20
    if ratio >= 0.57: return 16
    if ratio >= 0.52: return 12
    if ratio >= 0.47: return 7
    if ratio >= 0.42: return 3
    return 0


def _score_factor_f_g(macro_db_path):
    """Factors F+G from macro_series.db. Returns (f,g) each 0-5 pts."""
    factor_f = factor_g = 3
    if not macro_db_path.exists(): return factor_f, factor_g
    try:
        mc = sqlite3.connect(str(macro_db_path))
        mc.row_factory = sqlite3.Row
        r10 = mc.execute(
            "SELECT value FROM macro_series WHERE series_id=? ORDER BY date DESC LIMIT 1", ("DGS10",)
        ).fetchone()
        r2 = mc.execute(
            "SELECT value FROM macro_series WHERE series_id=? ORDER BY date DESC LIMIT 1", ("DGS2",)
        ).fetchone()
        if r10 and r2 and r10["value"] and r2["value"]:
            sprd = r10["value"] - r2["value"]
            factor_f = 5 if sprd > 0 else (3 if sprd >= -0.25 else 0)
        hy = mc.execute(
            "SELECT value FROM macro_series WHERE series_id=? ORDER BY date DESC LIMIT 1", ("BAMLH0A0HYM2",)
        ).fetchone()
        if hy and hy["value"]:
            factor_g = 5 if hy["value"] < 3.5 else (3 if hy["value"] <= 5.0 else 0)
        mc.close()
    except Exception as e: print(f"  [regime] macro_db: {e}")
    return factor_f, factor_g


def _compute_v12_dist(macro_db_path, breadth_warn, uvr, pct50):
    """v12 Real-Time Distribution Classifier (refined 2026-10-25).
    DIST = 0.10 <= T10Y2Y <= 0.30 AND breadth_warn >= 0.50 AND (uvr <= 0.47 OR pct50 <= 35.0)
    Curve floor 0.10 added: inverted curve (<0.10) = both backtest streaks were FAs
    (Fed responds to recession fear → QQQ bounces). Flat curve (0.10-0.30) = 4/5 correct.
    Returns: (dist_state: bool, curve_value: float|None)
    Backtest: fwd20d DIST=-1.80% vs NORM=+1.65%, p=0.0002, N=38 DIST days (2026-10-25).
    """
    curve = None
    if macro_db_path.exists():
        try:
            mc = sqlite3.connect(str(macro_db_path))
            r = mc.execute(
                "SELECT value FROM macro_series WHERE series_id='T10Y2Y' ORDER BY date DESC LIMIT 1"
            ).fetchone()
            mc.close()
            if r and r[0] is not None:
                curve = float(r[0])
        except Exception as e:
            print(f"  [regime] v12_dist T10Y2Y: {e}")
    if curve is None:
        return False, None
    dist = (
        curve >= 0.10          # exclude inverted curve: both inverted-curve streaks = FAs
        and curve <= 0.30
        and (breadth_warn or 0) >= 0.50
        and ((uvr or 1.0) <= 0.47 or (pct50 or 100) <= 35.0)
    )
    return dist, curve


def _compute_breadth(conn, today_str):
    """Compute cross-sectional breadth from ohlcv universe.

    Window: 380 calendar days (~271 trading days) — enough for correct MA200
    and 52W NH/NL (needs 252 trading days).  Previously 201 days which produced
    a ~143-day SMA mislabeled as MA200 (Performance fix 2026-10-18).

    Date tolerance: accept tickers whose last available date is within 3 calendar
    days of today_str.  This covers update lag where most tickers are 1-2 days
    behind the SPY/QQQ market clock (Pipeline fix 2026-10-18).
    """
    since = (datetime.strptime(today_str, "%Y-%m-%d") - timedelta(days=380)).strftime("%Y-%m-%d")
    min_acceptable = (datetime.strptime(today_str, "%Y-%m-%d") - timedelta(days=3)).strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT ticker, date, close, volume FROM ohlcv WHERE date >= ? ORDER BY ticker, date", (since,)
    ).fetchall()
    if not rows: return {}

    tickers = {}
    for row in rows:
        tkr, d, c, v = row[0], row[1], row[2], row[3]
        if tkr not in tickers: tickers[tkr] = {"dates": [], "closes": [], "volumes": []}
        tickers[tkr]["dates"].append(d)
        tickers[tkr]["closes"].append(c)
        tickers[tkr]["volumes"].append(v or 0)

    daily_up = {}; daily_dn = {}
    for tkr, data in tickers.items():
        for i in range(1, len(data["dates"])):
            ct = data["closes"][i]; cp = data["closes"][i-1]
            vt = data["volumes"][i] or 0; dt = data["dates"][i]
            if ct is None or cp is None: continue
            if ct > cp:   daily_up[dt] = daily_up.get(dt, 0) + vt
            elif ct < cp: daily_dn[dt] = daily_dn.get(dt, 0) + vt

    adts = sorted(set(daily_up) | set(daily_dn))
    adts = [d2 for d2 in adts if d2 <= today_str][-15:]
    if adts:
        tu = sum(daily_up.get(d2, 0) for d2 in adts)
        td = sum(daily_dn.get(d2, 0) for d2 in adts)
        upvr = round(tu / (tu + td), 4) if (tu + td) > 0 else 0.5
    else: upvr = 0.5

    ab50 = ab200 = ab5 = adv = dec = nt = 0
    nh4w = nl4w = nh52 = nl52 = nh13 = nl13 = 0
    uv = dv = 0
    for tkr, data in tickers.items():
        cc = [c for c in data["closes"] if c is not None]
        # Accept tickers updated within 3 calendar days (covers update lag + weekends)
        if not cc or data["dates"][-1] < min_acceptable: continue
        n = len(cc)
        m50  = sum(cc[-50:])  / min(n, 50)  if n >= 20  else None
        m200 = sum(cc[-200:]) / min(n, 200) if n >= 100 else None
        m5   = sum(cc[-5:])   / min(n, 5)   if n >= 5   else None
        tc = cc[-1]; pc = cc[-2] if n >= 2 else None
        tv = data["volumes"][-1] or 0
        nt += 1
        if m50  and tc > m50:  ab50  += 1
        if m200 and tc > m200: ab200 += 1
        if m5   and tc > m5:   ab5   += 1
        if pc is not None:
            if tc > pc:   adv += 1; uv += tv
            elif tc < pc: dec += 1; dv += tv
        # 4W NH/NL (20 trading days)
        if n >= 20:
            c20 = cc[-20:]
            if tc >= max(c20) * 0.99: nh4w += 1
            if tc <= min(c20) * 1.01: nl4w += 1
        # 13W NH/NL (65 trading days)
        if n >= 65:
            c65 = cc[-65:]
            if tc >= max(c65): nh13 += 1
            if tc <= min(c65): nl13 += 1
        # 52W NH/NL (252 trading days) — only when enough history
        if n >= 252:
            c252 = cc[-252:]
            if tc >= max(c252): nh52 += 1
            if tc <= min(c252): nl52 += 1
    p50   = round(ab50  / nt * 100, 1) if nt > 0 else 0.0
    p200  = round(ab200 / nt * 100, 1) if nt > 0 else 0.0
    p5    = round(ab5   / nt * 100, 1) if nt > 0 else 0.0
    nh13p = round(nh13  / nt * 100, 1) if nt > 0 else 0.0
    nl13p = round(nl13  / nt * 100, 1) if nt > 0 else 0.0
    nh52p = round(nh52  / nt * 100, 1) if nt > 0 else 0.0
    nl52p = round(nl52  / nt * 100, 1) if nt > 0 else 0.0
    nh4wp = round(nh4w  / nt * 100, 1) if nt > 0 else 0.0
    nl4wp = round(nl4w  / nt * 100, 1) if nt > 0 else 0.0
    # Derived gap signals: net = above minus below, centered at 0
    net_nh_nl_4w  = round(nh4wp - nl4wp,  1)
    net_nh_nl_52w = round(nh52p - nl52p,  1)
    net_advance   = round((adv - dec) / nt * 100, 1) if nt > 0 else 0.0
    net_ma50      = round(p50 * 2 - 100,  1)   # >0 = more above, <0 = more below
    net_upvol     = round(upvr * 200 - 100, 1)  # 50% ratio → 0, 60% → +20
    return {"pct_above_50dma": p50, "pct_above_200dma": p200,
            "pct_above_5dma": p5,
            "ad_advances": adv, "ad_declines": dec,
            "new_highs": nh4w, "new_lows": nl4w,
            "nh13w_pct": nh13p, "nl13w_pct": nl13p,
            "nh52w_pct": nh52p, "nl52w_pct": nl52p,
            "nh4w_pct":  nh4wp, "nl4w_pct":  nl4wp,
            "net_nh_nl_4w_pct":  net_nh_nl_4w,
            "net_nh_nl_52w_pct": net_nh_nl_52w,
            "net_advance_pct":   net_advance,
            "net_ma50_pct":      net_ma50,
            "net_upvol_pct":     net_upvol,
            "up_volume": uv, "down_volume": dv,
            "up_volume_ratio_15d": upvr, "breadth_n_sample": nt}


def _compute_breadth_warn(conn, breadth, today_str):
    """Compute BREADTH_WARN composite (0-1) and positioning label.

    Higher score = more deteriorated breadth = more overowned.
    Regime-conditional: most relevant in Distribution/Markdown.

    Components and weights:
      VBD_MA  (PMA50 - UV15D%)  w=0.24 -- breadth/volume divergence
      PMA50   (inverted)        w=0.19 -- stocks above 50DMA
      PMA5_D5 (inverted delta)  w=0.15 -- 5-day change in pct above 5DMA
      PMA5    (inverted)        w=0.10 -- stocks above 5DMA
      PMA50_D5(inverted delta)  w=0.10 -- 5-day change in pct above 50DMA
      NHNL13W (inverted ratio)  w=0.22 -- NH vs NL 13-week balance
    """
    pma50  = breadth.get("pct_above_50dma", 50.0)
    pma5   = breadth.get("pct_above_5dma",  50.0)
    uv15d  = breadth.get("up_volume_ratio_15d", 0.5)  # 0-1 scale
    n_samp = breadth.get("breadth_n_sample", 0)
    # Gate NH/NL on sample size — small universe produces fabricated signals
    # n_samp < 100: exclude NH/NL entirely (QA fix 2026-10-18)
    if n_samp >= 100:
        nh13w = breadth.get("nh13w_pct", 50.0)
        nl13w = breadth.get("nl13w_pct",  5.0)
        _nhnl_available = True
    else:
        nh13w = nl13w = None
        _nhnl_available = False

    # 5-day deltas from breadth_history (today already inserted -- exclude it)
    pma50_5d_ago = None
    pma5_5d_ago  = None
    try:
        hist_rows = conn.execute(
            "SELECT pct_above_50dma, pct_above_5dma FROM breadth_history "
            "WHERE date < ? AND pct_above_50dma IS NOT NULL "
            "ORDER BY date DESC LIMIT 7",
            (today_str,)
        ).fetchall()
        if len(hist_rows) >= 5:
            pma50_5d_ago = hist_rows[4][0]
            pma5_5d_ago  = hist_rows[4][1]
    except Exception as e:
        print(f"  [regime] breadth_warn deltas: {e}")

    pma50_d5 = (pma50 - pma50_5d_ago) if pma50_5d_ago is not None else 0.0
    pma5_d5  = (pma5  - pma5_5d_ago)  if pma5_5d_ago  is not None else 0.0

    # Normalize each component — higher = more deteriorated
    uv15d_pct = uv15d * 100.0
    vbd_ma    = pma50 - uv15d_pct       # positive = breadth ahead of volume

    c_vbd   = min(1.0, max(0.0, (vbd_ma - (-30.0)) / 60.0))
    c_p50   = min(1.0, max(0.0, (100.0 - pma50) / 100.0))
    c_p5d5  = min(1.0, max(0.0, (-pma5_d5 + 10.0) / 20.0))
    c_p5    = min(1.0, max(0.0, (100.0 - pma5) / 100.0))
    c_p50d5 = min(1.0, max(0.0, (-pma50_d5 + 10.0) / 20.0))
    if _nhnl_available:
        nhnl   = nh13w / (nh13w + nl13w + 0.001)
        c_nhnl = min(1.0, max(0.0, 1.0 - nhnl))
    else:
        c_nhnl = None  # None = not available, excluded from average

    # Weighted average; renormalize when NH/NL unavailable
    if c_nhnl is not None:
        warn_score = round(
            0.24 * c_vbd + 0.19 * c_p50 + 0.15 * c_p5d5 +
            0.10 * c_p5  + 0.10 * c_p50d5 + 0.22 * c_nhnl,
            4
        )
    else:
        # Renormalize remaining weights (total = 0.78) to sum to 1.0
        warn_score = round(
            (0.24 * c_vbd + 0.19 * c_p50 + 0.15 * c_p5d5 +
             0.10 * c_p5  + 0.10 * c_p50d5) / 0.78,
            4
        )

    # 90-day rolling percentile vs historical breadth_warn_score
    pctl = 50.0
    try:
        hist_scores = conn.execute(
            "SELECT breadth_warn_score FROM breadth_history "
            "WHERE breadth_warn_score IS NOT NULL AND date < ? "
            "ORDER BY date DESC LIMIT 90",
            (today_str,)
        ).fetchall()
        scores_list = [r[0] for r in hist_scores if r[0] is not None]
        if len(scores_list) >= 10:
            pctl = round(sum(1 for s in scores_list if s <= warn_score) / len(scores_list) * 100, 1)
    except Exception as e:
        print(f"  [regime] breadth_warn pctl: {e}")

    if pctl > 90:   pos = "EXTREMELY_OVEROWNED"
    elif pctl > 75: pos = "OVEROWNED"
    elif pctl > 60: pos = "MILD_OVEROWNED"
    elif pctl > 40: pos = "NEUTRAL"
    elif pctl > 25: pos = "MILD_UNDEROWNED"
    elif pctl > 10: pos = "UNDEROWNED"
    else:           pos = "EXTREMELY_UNDEROWNED"

    note = f"BREADTH_WARN={warn_score:.3f} at {pctl:.0f}th pctl -- {pos}"
    return {
        "breadth_warn_score":  warn_score,
        "breadth_positioning": pos,
        "breadth_warn_pctl":   pctl,
        "breadth_note":        note,
    }


TIMING_TABLES_PATH = BASE_DIR / "data" / "regime" / "timing_tables.json"

def _load_timing_tables():
    try:
        return json.loads(TIMING_TABLES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None

def _bin_lookup(val, bins_dict):
    """Find which bin label val falls into. bins_dict = {label: [lo, hi]}"""
    for lbl, (lo, hi) in bins_dict.items():
        if lo == -999:
            if val < hi: return lbl
        elif hi == 999:
            if val >= lo: return lbl
        else:
            if lo <= val < hi: return lbl
    return None

def _compute_foresight(breadth, qqq_dd, conn):
    """
    Look up P(next 2W QQQ return > 0%) from pre-computed timing tables.
    Uses TOPPING signal (MA distance x BREADTH_WARN) and
    BOTTOMING signal (DD x BREADTH_OVERSOLD) — regime-conditional selection.
    Returns dict with foresight fields for market_health.json.
    """
    result = {
        "foresight_p2w": None, "foresight_label": "INSUFFICIENT_DATA",
        "foresight_signal": "UNKNOWN", "foresight_topping_p": None,
        "foresight_bottoming_p": None, "foresight_note": "",
        # v6 ACTIVATE signal: conditional edge validated, 3/4 folds, T1=0.0
        "foresight_caution": False,
        "foresight_days_below_ma20": None,   # None = not yet computed (QA fix 2026-10-18)
        "foresight_topping_days_above_ma20": 0,  # initialized here to avoid missing key
        "foresight_size_modifier": 1.0,
        # First-class float fields (Issue 9 fix): eliminates string parsing fragility
        "foresight_warn":      None,
        "foresight_dd6m":      None,
        "foresight_ma20_dist": None,
    }
    tables = _load_timing_tables()
    if not tables:
        result["foresight_note"] = "timing_tables.json not found"
        return result

    bins = tables.get("bin_definitions", {})
    ma20_bins  = {k: v for k, v in bins.get("ma20_bins", {}).items()}
    warn_bins  = {k: v for k, v in bins.get("warn_bins", {}).items()}
    dd_bins    = {k: v for k, v in bins.get("dd_bins", {}).items()}
    os_bins    = {k: v for k, v in bins.get("os_bins", {}).items()}

    # Compute QQQ MA20 distance + consecutive days below MA20 + QQQ vs 200DMA
    ma20_dist = None
    qqq_dist_200dma = None
    days_below_ma20 = 0
    try:
        rows = conn.execute(
            "SELECT date, close FROM ohlcv WHERE ticker='QQQ' AND close IS NOT NULL ORDER BY date DESC LIMIT 210"
        ).fetchall()
        closes = [r[1] for r in rows]
        if len(closes) >= 10:
            ma20 = sum(closes[:20]) / min(20, len(closes))
            ma20_dist = (closes[0] - ma20) / ma20 * 100
            # Count consecutive days QQQ was below its 20-day MA
            if ma20_dist < 0:
                for i, c in enumerate(closes):
                    ma_i = sum(closes[i:i+20]) / min(20, len(closes) - i)
                    if c < ma_i:
                        days_below_ma20 += 1
                    else:
                        break
            # Count consecutive days QQQ was ABOVE its 20-day MA (topping context)
            _days_above = 0
            if ma20_dist > 0:
                for i, c in enumerate(closes):
                    ma_i = sum(closes[i:i+20]) / min(20, len(closes) - i)
                    if c > ma_i:
                        _days_above += 1
                    else:
                        break
            result["foresight_topping_days_above_ma20"] = _days_above
        if len(closes) >= 200:
            ma200 = sum(closes[:200]) / 200
            qqq_dist_200dma = round((closes[0] - ma200) / ma200 * 100, 2)
    except Exception:
        pass

    # Use pre-computed breadth_warn_score from _compute_breadth_warn()
    # CRITICAL: do NOT recompute bwarn inline — formula divergence causes wrong timing table bins
    # (QA fix 2026-10-18: the inline 4-component formula differed from the 6-component canonical one)
    pma50 = breadth.get("pct_above_50dma", 50.0)
    uv    = breadth.get("up_volume_ratio_15d", 0.5) * 100
    n_samp = breadth.get("breadth_n_sample", 0)
    bwarn_precomp = breadth.get("breadth_warn_score")
    if bwarn_precomp is not None:
        bwarn = bwarn_precomp
    else:
        # Fallback only when breadth_warn_score not yet in dict (first run before INSERT)
        vbd   = pma50 - uv
        vbd_n = max(0.0, min(1.0, (vbd + 30) / 60.0))
        bwarn = min(1.0, max(0.0, 0.24*vbd_n + 0.19*(100-pma50)/100 + 0.35*(1-min(uv/100,1))))
    # BREADTH_OVERSOLD composite (for bottoming signal — separate formula)
    if n_samp >= 100:
        nh    = breadth.get("nh13w_pct", 50.0)
        nl    = breadth.get("nl13w_pct", 5.0)
        nhnl  = nh / (nh + nl + 0.001)
        bos   = min(1.0, max(0.0, (100-pma50)/100*0.40 + (1-min(uv/100,1))*0.35 + (1-nhnl)*0.25))
    else:
        bos   = min(1.0, max(0.0, (100-pma50)/100*0.57 + (1-min(uv/100,1))*0.43))

    dd6m = qqq_dd.get("dd_6m", 0.0)

    # TOPPING lookup (active when DD > -7%, i.e. price near highs)
    top_p = None
    if ma20_dist is not None:
        ma_lbl   = _bin_lookup(ma20_dist, ma20_bins)
        warn_lbl = _bin_lookup(bwarn, warn_bins)
        if ma_lbl and warn_lbl:
            cell = tables.get("topping_ma20_warn", {}).get(ma_lbl, {}).get(warn_lbl, {})
            top_p = cell.get("p2w")

    # BOTTOMING lookup (active when DD <= -3%)
    bot_p = None
    dd_lbl = _bin_lookup(dd6m, dd_bins)
    os_lbl = _bin_lookup(bos, os_bins)
    if dd_lbl and os_lbl:
        cell = tables.get("bottoming_dd6m_os", {}).get(dd_lbl, {}).get(os_lbl, {})
        bot_p = cell.get("p2w")

    result["foresight_topping_p"]   = top_p
    result["foresight_bottoming_p"] = bot_p

    # Select primary signal based on DD zone
    if dd6m <= -7.0:
        primary_p = bot_p
        signal    = "BOTTOMING"
    elif dd6m >= -3.0:
        primary_p = top_p
        signal    = "TOPPING"
    else:  # transition zone -3% to -7%: blend
        if top_p is not None and bot_p is not None:
            primary_p = round((top_p + bot_p) / 2, 1)
        else:
            primary_p = bot_p or top_p
        signal = "TRANSITION"

    def lbl(p):
        if p is None: return "INSUFFICIENT_DATA"
        if p > 75: return "STRONG BUY"
        if p > 65: return "BUY"
        if p > 55: return "MILD BUY"
        if p > 45: return "NEUTRAL"
        if p > 35: return "MILD RISK"
        if p > 25: return "RISK"
        return "EXTREME RISK"

    result["foresight_p2w"]    = primary_p
    result["foresight_label"]  = lbl(primary_p)
    result["foresight_signal"] = signal
    result["foresight_note"]   = (
        f"{signal}: MA20_DIST={ma20_dist:.1f}% WARN={bwarn:.3f} OS={bos:.3f} DD6M={dd6m:.1f}%"
        if ma20_dist is not None else f"{signal}: WARN={bwarn:.3f} OS={bos:.3f} DD6M={dd6m:.1f}%"
    )
    # First-class float fields (Issue 9 fix): read by foresight_state_tracker directly
    result["foresight_warn"]      = round(bwarn, 4)
    result["foresight_dd6m"]      = round(dd6m, 2) if dd6m is not None else None
    result["foresight_ma20_dist"] = round(ma20_dist, 2) if ma20_dist is not None else None

    # v6 ACTIVATE: foresight_caution = below MA20 + high warn + early in correction (days ≤ 10)
    # Validated: cond_edge +30.1pp, T1=0.0, 3/4 folds — BOA-v6 2026-10-17
    # Threshold raised 0.45→0.50 (DA-quant 2026-10-17) — see foresight_constants.py
    # Wire: 75% size modifier on all NEW entries when caution=True
    caution = (
        ma20_dist is not None
        and ma20_dist < 0
        and bwarn >= _FORESIGHT_CAUTION_THRESHOLD
        and days_below_ma20 <= 10
    )
    result["foresight_caution"]          = caution
    result["foresight_days_below_ma20"]  = days_below_ma20
    result["foresight_size_modifier"]    = 0.75 if caution else 1.0
    result["foresight_qqq_dist_200dma"]  = qqq_dist_200dma

    # Entry quality gate (DA-quant 2026-10-17, revised Round 7)
    # WAIT:   BOTH qqq_dist ≤5% AND pma50 ≤35%  (N=39, 51.3% pos, +1.02%)
    # HIGH:   at least one condition bad OR pma50 35-50% (broadly stressed but not both-bad)
    #         single-condition bad: qqq_bad only = 85.7% pos; pma_bad only = 77.8% pos
    # NORMAL: neither condition bad (pma50 > 50%)
    # AND logic confirmed by QuanTA (N=87 CAUTION days, Round 7 2026-10-17)
    # Recalibrate at N≥25 new observations after next correction cycle
    if caution:
        qqq_bad = (qqq_dist_200dma is None or qqq_dist_200dma <= _ENTRY_QQQ_DIST_MIN)
        pma_bad = pma50 <= _ENTRY_PCT50_LOW
        if qqq_bad and pma_bad:
            entry_quality = "WAIT"
        elif pma50 <= _ENTRY_PCT50_HIGH:
            entry_quality = "HIGH"
        else:
            entry_quality = "NORMAL"
    else:
        entry_quality = None  # None = caution not active; consumers should check foresight_caution first
    result["foresight_caution_entry_quality"] = entry_quality
    # WAIT suppresses entries entirely (Day-1 WAIT: 0% pos, avg=-2.47%, N=5)
    # Override size_modifier to 0.0 so downstream consumers cannot deploy at 75%
    if entry_quality == "WAIT":
        result["foresight_size_modifier"] = 0.0

    if caution:
        result["foresight_note"] += (
            f" | CAUTION: day {days_below_ma20}/10, size_modifier=0.75, entry_quality={entry_quality}"
        )
    return result


def _compute_qqq_dd(conn):
    """QQQ drawdown from 1M/3M/6M/52W rolling highs + 10-day ROC + COMP≥2 v3 topping signals."""
    result = {"dd_1m": 0.0, "dd_3m": 0.0, "dd_6m": 0.0, "dd_52w": 0.0, "roc_10d": None,
              "foresight_topping_comp2v3": 0.0}
    try:
        rows = conn.execute(
            "SELECT date, close, volume FROM ohlcv WHERE ticker='QQQ' ORDER BY date DESC LIMIT 252"
        ).fetchall()
        rows = [(r[0], r[1], r[2]) for r in rows if r[1] is not None]
        if len(rows) < 2:
            return result
        closes  = [r[1] for r in rows]
        volumes = [r[2] or 0 for r in rows]
        current = closes[0]
        def dd(window):
            subset = closes[:window]
            if not subset:
                return 0.0
            return round((current - max(subset)) / max(subset) * 100.0, 2)
        result["dd_1m"]  = dd(21)
        result["dd_3m"]  = dd(63)
        result["dd_6m"]  = dd(126)
        result["dd_52w"] = dd(252)
        # 10-day ROC for FORESIGHT topping C6 signal
        if len(closes) >= 11:
            result["roc_10d"] = round((closes[0] / closes[10] - 1.0) * 100.0, 2)

        # COMP≥2 v3 topping composite — backtest-validated B-ATH 3/3 WFT windows (2026-10-18)
        # Sub-signals derived from QQQ price/volume history (no breadth data needed)
        # Signals fire at index 0 (today, most recent). History order: closes[0]=today, closes[1]=yesterday...
        high252 = max(closes[:252]) if len(closes) >= 252 else max(closes)
        at_highs = current >= high252 * 0.92  # within 8% of 52W high
        _c2v3 = 0.0
        if at_highs and len(closes) >= 21:
            # S4b: MA50/200 spread narrowing ≥ 0.2pp/5d (Weinstein stage analysis)
            def _ma(n, offset=0):
                sl = closes[offset:offset+n]
                return sum(sl)/len(sl) if len(sl) == n else None
            ma50_now  = _ma(50, 0);  ma200_now  = _ma(200, 0)
            ma50_5d   = _ma(50, 5);  ma200_5d   = _ma(200, 5)
            s4b = 0
            if ma50_now and ma200_now and ma50_5d and ma200_5d and ma200_now > 0 and ma200_5d > 0:
                spread_now  = (ma50_now - ma200_now) / ma200_now * 100
                spread_5d   = (ma50_5d  - ma200_5d)  / ma200_5d  * 100
                s4b = 1 if (spread_now - spread_5d) < -0.2 else 0

            # S5: QQQ vs SPY 20d divergence > 5% (QQQ outperforming narrowly vs broad market)
            s5 = 0
            try:
                spy_rows = conn.execute(
                    "SELECT close FROM ohlcv WHERE ticker='SPY' ORDER BY date DESC LIMIT 21"
                ).fetchall()
                spy_cl = [r[0] for r in spy_rows if r[0] is not None]
                if len(spy_cl) >= 21:
                    qqq_20d = (closes[0] / closes[20] - 1.0) * 100
                    spy_20d = (spy_cl[0] / spy_cl[20] - 1.0) * 100
                    s5 = 1 if (qqq_20d - spy_20d) > 5.0 else 0
            except Exception:
                pass

            # S6: QQQ vs IWM 20d divergence > 6% (small-cap underperformance)
            s6 = 0
            try:
                iwm_rows = conn.execute(
                    "SELECT close FROM ohlcv WHERE ticker='IWM' ORDER BY date DESC LIMIT 21"
                ).fetchall()
                iwm_cl = [r[0] for r in iwm_rows if r[0] is not None]
                if len(iwm_cl) >= 21 and len(closes) >= 21:
                    qqq_20d = (closes[0] / closes[20] - 1.0) * 100
                    iwm_20d = (iwm_cl[0] / iwm_cl[20] - 1.0) * 100
                    s6 = 1 if (qqq_20d - iwm_20d) > 6.0 else 0
            except Exception:
                pass

            # S7: Climax exhaustion (20d gain > 20% AND 5d gain < 0)
            s7 = 0
            if len(closes) >= 21:
                r20 = (closes[0] / closes[20] - 1.0) * 100 if closes[20] else None
                r5  = (closes[0] / closes[5]  - 1.0) * 100 if len(closes) >= 6 and closes[5] else None
                s7  = 1 if (r20 is not None and r5 is not None and r20 > 20.0 and r5 < 0) else 0

            # S8: Volume dry-up (10d avg vol < 50d avg vol × 0.75)
            s8 = 0
            if len(volumes) >= 50:
                v10 = sum(volumes[:10]) / 10
                v50 = sum(volumes[:50]) / 50
                s8  = 1 if (v50 > 0 and v10 < v50 * 0.75) else 0

            # S9: Moderate climax (20d gain > 5% AND 5d gain < -0.5%)
            s9 = 0
            if len(closes) >= 21:
                r20 = (closes[0] / closes[20] - 1.0) * 100 if closes[20] else None
                r5  = (closes[0] / closes[5]  - 1.0) * 100 if len(closes) >= 6 and closes[5] else None
                s9  = 1 if (r20 is not None and r5 is not None and r20 > 5.0 and r5 < -0.5) else 0

            # S10 (v5 NEW): QQQ overextension > 15% above MA200
            # RATIONALE: S10 filled the W1 gap in backtest v5 — COVID-type tops have distribution
            # building (S1b=1) but no price breakdown yet, so all other v3 signals are 0.
            # S10 fires alongside S1b to form COMP≥2, bringing W1 B-ATH from 78% → 100%.
            # BACKTEST: B-ATH 1/3 alone (HYPOTHESIS), but paired with v3 signals achieves 3/3.
            s10 = 0
            if ma200_now and ma200_now > 0:
                s10 = 1 if (closes[0] - ma200_now) / ma200_now > 0.15 else 0

            # S12 (v6 NEW): Stalling at highs — no new 10-day high while within 8% of 52W high
            # Plateau before rollover: price in ATH zone but no longer advancing.
            # BACKTEST v6: B-ATH W1=FAIL(22%), W2=PASS(90.9%), W3=PASS(64%) → PROD 2/3
            s12 = 0
            if at_highs and len(closes) >= 30:
                high10 = max(closes[0:10])
                high30 = max(closes[0:30])
                if high10 < high30 * 0.999:
                    s12 = 1

            # S13 (v6 NEW): Up-day volume deceleration at ATH
            # Avg volume on up-days (last 10 sessions) < avg up-day volume (sessions 11-30) × 0.80
            # Institutional buying drying up while price still near highs.
            # BACKTEST v6: B-ATH W1=PASS(77.8%), W2=PASS(90.9%), W3=FAIL(59%) → PROD 2/3
            # C9 = S12 OR S13 achieves B-ATH 3/3 (complementary windows)
            s13 = 0
            if at_highs and len(closes) >= 31 and len(volumes) >= 31:
                # closes/volumes are reverse-ordered: index 0=today, index j+1=day before index j
                up_recent = [volumes[j] for j in range(0, 10) if closes[j] > closes[j + 1]]
                up_prior  = [volumes[j] for j in range(10, 30) if closes[j] > closes[j + 1]]
                if len(up_recent) >= 3 and len(up_prior) >= 3:
                    uv_rec = sum(up_recent) / len(up_recent)
                    uv_pri = sum(up_prior) / len(up_prior)
                    if uv_pri > 0 and uv_rec < uv_pri * 0.80:
                        s13 = 1

            # C9 = S12 OR S13: covers all 3 WFT windows (B-ATH 3/3 analytically confirmed)
            c9_slow_or_vol = int(bool(s12 or s13))

            # S1b, S2b, S3b from market_health are not available here — set to 0 (computed in state_tracker)
            # n_v3 = s1b + s2b + s3b + s4b + s5 + s6 + s7 + s8 + s9
            # n_v5 = n_v3 + s10 + s11 (S11 RSI needs full price history — computed in state_tracker)
            # This function outputs n_v3_partial (6 signals: s4b+s5+s6+s7+s8+s9) + s10 + s12 + s13 separately
            # foresight_state_tracker assembles n_v5_full = s1b+s2b+s3b+n_v3_partial+s10+s11
            n_v3_partial = s4b + s5 + s6 + s7 + s8 + s9
            result["foresight_topping_comp2v3_partial"] = n_v3_partial
            result["foresight_topping_s10_overext"]     = s10
            result["foresight_topping_s12_stalling"]    = s12
            result["foresight_topping_s13_upvol_dec"]   = s13
            result["foresight_topping_c9_slow_or_vol"]  = c9_slow_or_vol
            # Also expose individual sub-signals for logging
            result["_comp2v3_s4b"] = s4b
            result["_comp2v3_s5"]  = s5
            result["_comp2v3_s6"]  = s6
            result["_comp2v3_s7"]  = s7
            result["_comp2v3_s8"]  = s8
            result["_comp2v3_s9"]  = s9
            result["_comp2v3_s10"] = s10
            result["_comp2v3_s12"] = s12
            result["_comp2v3_s13"] = s13

        return result
    except Exception as e:
        print(f"  [regime] QQQ DD: {e}")
        return result


def _score_regime(breadth):
    p50  = breadth.get("pct_above_50dma", 0.0)
    p200 = breadth.get("pct_above_200dma", 0.0)
    upvr = breadth.get("up_volume_ratio_15d", 0.5)
    adv  = breadth.get("ad_advances", 0)
    dec  = breadth.get("ad_declines", 0)

    fa = 12
    try:
        c2 = sqlite3.connect(str(DB_PATH)); c2.row_factory = sqlite3.Row
        for tkr2 in ("QQQ", "SPY"):
            rr = c2.execute("SELECT close FROM ohlcv WHERE ticker=? ORDER BY date DESC LIMIT 210", (tkr2,)).fetchall()
            if not rr: continue
            cl = [r["close"] for r in reversed(rr)]
            if len(cl) >= 200:
                m50 = sum(cl[-50:])/50; m200 = sum(cl[-200:])/200; pr = cl[-1]
                fa  = min(25, (10 if pr > m200 else 0) + (8 if pr > m50 else 0) + (7 if m50 > m200 else 0))
                break
        c2.close()
    except Exception as e: print(f"  [regime] FactorA: {e}")

    fb = _score_factor_b(upvr)
    fc = (8 if p50 > 60 else (4 if p50 > 50 else 0)) + (6 if p200 > 50 else 0) + (6 if adv > dec else (3 if adv == dec else 0))
    fe = 5
    rs_f = BASE_DIR / "data" / "rs_universe" / "latest.json"
    if rs_f.exists():
        try:
            rsd = json.loads(rs_f.read_text(encoding="utf-8"))
            fe  = min(10, max(5, sum(1 for e in rsd.get("top_10_leaders", []) if e.get("rs_composite_pct", 0) >= 90)))
        except Exception: pass
    ff, fg = _score_factor_f_g(MACRO_DB)
    eff = fa + fb + fc + fe + ff + fg

    qb200 = False
    try:
        c3 = sqlite3.connect(str(DB_PATH)); c3.row_factory = sqlite3.Row
        qr = c3.execute("SELECT close FROM ohlcv WHERE ticker=? ORDER BY date DESC LIMIT 210", ("QQQ",)).fetchall()
        c3.close()
        if len(qr) >= 200:
            qcl = [r["close"] for r in reversed(qr)]
            if qcl[-1] < sum(qcl[-200:]) / 200: qb200 = True
    except Exception: pass

    if eff < 35 or qb200:   regime = "Markdown"; cf = 0.75; md = 0.25
    elif eff < 50:          regime = "Distribution"; cf = 0.40; md = 0.60
    elif eff < 68:          regime = "Sideways"; cf = 0.20; md = 0.80
    else:                   regime = "Markup"; cf = 0.00; md = 1.00

    note = f"Score={eff:.0f} | A={fa} B={fb} C={fc} E={fe} F={ff} G={fg} | {p50:.1f}% >50DMA | {p200:.1f}% >200DMA | AD {adv}/{dec} | UpVolRatio={upvr:.2f}"
    if qb200: note += " | QQQ below 200DMA -> Markdown override"
    return {"regime": regime, "cash_floor": cf, "max_deployed": md, "effective_score": round(eff, 1),
            "factor_a": fa, "factor_b": fb, "factor_c": fc,
            "factor_e": fe, "factor_f": ff, "factor_g": fg, "regime_note": note}


def _compute_mcclellan(conn):
    rows = conn.execute(
        "SELECT ad_advances, ad_declines FROM breadth_history "
        "WHERE ad_advances IS NOT NULL AND ad_declines IS NOT NULL ORDER BY date ASC"
    ).fetchall()
    valid = [(r[0], r[1]) for r in rows if r[0] is not None and r[1] is not None]
    if len(valid) < 39: return None, None
    try:
        import pandas as _pd
        net = [r[0] - r[1] for r in valid]
        s   = _pd.Series(net)
        e19 = s.ewm(span=19, adjust=False).mean()
        e39 = s.ewm(span=39, adjust=False).mean()
        return round(float(e19.iloc[-1] - e39.iloc[-1]), 2), round(float((e19 - e39).sum()), 2)
    except Exception as e: print(f"  [regime] McClellan: {e}"); return None, None


def run():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    if not DB_PATH.exists(): print(f"  [regime] ohlcv.db not found -- skipping"); return
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    _init_breadth_table(conn)
    # Use SPY/QQQ as market clock — always updated on market days, reliable anchor
    # (Pipeline fix 2026-10-18: MAX(ohlcv) can return a sparse partial-day date with n=4)
    last_trade_row = conn.execute(
        "SELECT MAX(date) FROM ohlcv WHERE ticker IN ('SPY','QQQ')"
    ).fetchone()
    last_trade_date = last_trade_row[0] if last_trade_row and last_trade_row[0] else today
    breadth_date = last_trade_date  # compute breadth on last available data, write to today's record
    print(f"  [regime] Computing breadth for {today} (last market date: {breadth_date})...")
    breadth = _compute_breadth(conn, breadth_date)
    if not breadth:
        print("  [regime] No breadth data -- neutral defaults")
        breadth = {"pct_above_50dma": 0.0, "pct_above_200dma": 0.0,
                   "pct_above_5dma": 0.0,
                   "ad_advances": 0, "ad_declines": 0, "new_highs": 0, "new_lows": 0,
                   "nh13w_pct": 0.0, "nl13w_pct": 0.0,
                   "up_volume": 0, "down_volume": 0, "up_volume_ratio_15d": 0.5, "breadth_n_sample": 0}
    scores = _score_regime(breadth)
    conn.execute(
        "INSERT OR REPLACE INTO breadth_history "
        "(date, pct_above_50dma, pct_above_200dma, ad_advances, ad_declines, "
        " net_advances, new_highs, new_lows, up_volume, down_volume, "
        " up_volume_ratio_15d, breadth_n_sample, mcclellan_oscillator, mcclellan_summation,"
        " pct_above_5dma, nh13w_pct, nl13w_pct,"
        " nh52w_pct, nl52w_pct, nh4w_pct, nl4w_pct,"
        " net_nh_nl_4w_pct, net_nh_nl_52w_pct, net_advance_pct, net_ma50_pct, net_upvol_pct) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (today, breadth.get("pct_above_50dma"), breadth.get("pct_above_200dma"),
         breadth.get("ad_advances"), breadth.get("ad_declines"),
         breadth.get("ad_advances", 0) - breadth.get("ad_declines", 0),
         breadth.get("new_highs"), breadth.get("new_lows"),
         breadth.get("up_volume"), breadth.get("down_volume"),
         breadth.get("up_volume_ratio_15d"), breadth.get("breadth_n_sample"), None, None,
         breadth.get("pct_above_5dma"), breadth.get("nh13w_pct"), breadth.get("nl13w_pct"),
         breadth.get("nh52w_pct"), breadth.get("nl52w_pct"),
         breadth.get("nh4w_pct"),  breadth.get("nl4w_pct"),
         breadth.get("net_nh_nl_4w_pct"), breadth.get("net_nh_nl_52w_pct"),
         breadth.get("net_advance_pct"),  breadth.get("net_ma50_pct"), breadth.get("net_upvol_pct"))
    )
    conn.commit()
    osc, summ = _compute_mcclellan(conn)
    if osc is not None:
        conn.execute("UPDATE breadth_history SET mcclellan_oscillator=?, mcclellan_summation=? WHERE date=?", (osc, summ, today))
        conn.commit()
        print(f"  [regime] McClellan osc={osc} summ={summ}")
    else:
        print("  [regime] McClellan: <39 rows, not computed")
    # Compute BREADTH_WARN (reads history for deltas/percentile; today already in DB)
    warn   = _compute_breadth_warn(conn, breadth, breadth_date)
    conn.execute(
        "UPDATE breadth_history SET breadth_warn_score=? WHERE date=?",
        (warn["breadth_warn_score"], today)
    )
    conn.commit()
    # Pass warn score into breadth dict so _compute_foresight uses the canonical formula
    breadth["breadth_warn_score"] = warn["breadth_warn_score"]
    # v12 Real-Time Distribution Classifier (CIO override 2026-10-25, p=0.0002 fwd20d)
    v12_dist, v12_curve = _compute_v12_dist(
        MACRO_DB,
        warn["breadth_warn_score"],
        breadth.get("up_volume_ratio_15d"),
        breadth.get("pct_above_50dma"),
    )
    qqq_dd    = _compute_qqq_dd(conn)
    foresight = _compute_foresight(breadth, qqq_dd, conn)
    conn.close()
    health = {
        "date": today, "regime": scores["regime"],
        "cash_floor": scores["cash_floor"], "max_deployed": scores["max_deployed"],
        "effective_score": scores["effective_score"],
        "pct_above_50dma":  breadth.get("pct_above_50dma"),
        "pct_above_200dma": breadth.get("pct_above_200dma"),
        "ad_advances":      breadth.get("ad_advances"),
        "ad_declines":      breadth.get("ad_declines"),
        "up_volume_ratio_15d": breadth.get("up_volume_ratio_15d"),
        "new_highs":        breadth.get("new_highs"),
        "new_lows":         breadth.get("new_lows"),
        "breadth_n_sample": breadth.get("breadth_n_sample"),
        "mcclellan_oscillator": osc,
        "mcclellan_summation":  summ,
        "distribution_days": 0,
        "spy_td_signal": "Neutral", "qqq_td_signal": "Neutral",
        "leaders_ok": scores["regime"] in ("Markup", "Sideways"),
        "bigshot_ok": scores["regime"] in ("Markup",),
        "regime_note": scores["regime_note"],
        "factor_detail": {k: scores[k] for k in ["factor_a","factor_b","factor_c","factor_e","factor_f","factor_g"]},
        # --- new breadth signal fields ---
        "breadth_warn_score":   warn["breadth_warn_score"],
        "breadth_positioning":  warn["breadth_positioning"],
        "breadth_warn_pctl":    warn["breadth_warn_pctl"],
        "nh13w_pct":            breadth.get("nh13w_pct"),
        "nl13w_pct":            breadth.get("nl13w_pct"),
        "nh52w_pct":            breadth.get("nh52w_pct"),
        "nl52w_pct":            breadth.get("nl52w_pct"),
        "net_nh_nl_4w_pct":     breadth.get("net_nh_nl_4w_pct"),
        "net_nh_nl_52w_pct":    breadth.get("net_nh_nl_52w_pct"),
        "net_advance_pct":      breadth.get("net_advance_pct"),
        "net_ma50_pct":         breadth.get("net_ma50_pct"),
        "net_upvol_pct":        breadth.get("net_upvol_pct"),
        "qqq_dd_1m":            qqq_dd["dd_1m"],
        "qqq_dd_3m":            qqq_dd["dd_3m"],
        "qqq_dd_6m":            qqq_dd["dd_6m"],
        "qqq_dd_52w":           qqq_dd["dd_52w"],
        "qqq_roc_10d":          qqq_dd.get("roc_10d"),
        "foresight_topping_comp2v3_partial": qqq_dd.get("foresight_topping_comp2v3_partial", 0),
        "foresight_topping_s10_overext":     qqq_dd.get("foresight_topping_s10_overext", 0),
        "foresight_topping_s12_stalling":    qqq_dd.get("foresight_topping_s12_stalling", 0),
        "foresight_topping_s13_upvol_dec":   qqq_dd.get("foresight_topping_s13_upvol_dec", 0),
        "foresight_topping_c9_slow_or_vol":  qqq_dd.get("foresight_topping_c9_slow_or_vol", 0),
        "breadth_note":         warn["breadth_note"],
        # --- FORESIGHT probability fields ---
        "foresight_p2w":        foresight["foresight_p2w"],
        "foresight_label":      foresight["foresight_label"],
        "foresight_signal":     foresight["foresight_signal"],
        "foresight_topping_p":  foresight["foresight_topping_p"],
        "foresight_bottoming_p":foresight["foresight_bottoming_p"],
        "foresight_note":       foresight["foresight_note"],
        # v6 ACTIVATE fields — BOA-v6 2026-10-17
        "foresight_caution":              foresight["foresight_caution"],
        "foresight_days_below_ma20":     foresight["foresight_days_below_ma20"],
        "foresight_topping_days_above_ma20": foresight.get("foresight_topping_days_above_ma20", 0),
        "foresight_size_modifier":       foresight["foresight_size_modifier"],
        # first-class float fields (Issue 9 fix — wired to output 2026-10-17)
        "foresight_warn":            foresight["foresight_warn"],
        "foresight_dd6m":            foresight["foresight_dd6m"],
        "foresight_ma20_dist":       foresight["foresight_ma20_dist"],
        # entry quality gate (DA-quant 2026-10-17, HYPOTHESIS)
        "foresight_qqq_dist_200dma":          foresight["foresight_qqq_dist_200dma"],
        "foresight_caution_entry_quality":    foresight["foresight_caution_entry_quality"],
        # v12 Real-Time Distribution Classifier (2026-10-25, CIO override, p=0.0002)
        "v12_dist_state": v12_dist,
        "v12_curve":      v12_curve,
    }
    OUT_FILE.write_text(json.dumps(health, indent=2), encoding="utf-8")
    print(f"  [regime] {scores['regime']} score={scores['effective_score']} cf={scores['cash_floor']:.0%} -> {OUT_FILE}")
    print(f"  [regime] BREADTH_WARN={warn['breadth_warn_score']:.3f} ({warn['breadth_positioning']}) NH13W={breadth.get('nh13w_pct', 0.0):.1f}% DD_3M={qqq_dd['dd_3m']:.2f}% DD_6M={qqq_dd['dd_6m']:.2f}% DD_52W={qqq_dd['dd_52w']:.2f}%")
    p2w = foresight["foresight_p2w"]
    caution_str = f" | CAUTION day {foresight['foresight_days_below_ma20']}/10 → size×0.75" if foresight["foresight_caution"] else ""
    print(f"  [regime] FORESIGHT: {foresight['foresight_signal']} P(2W+)={p2w}% [{foresight['foresight_label']}]{caution_str}")


if __name__ == "__main__":
    run()
