import sys
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from collections import defaultdict

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR  = Path(__file__).resolve().parents[2]
DB_MACRO  = BASE_DIR / "data" / "macro" / "macro_series.db"
DB_OHLCV  = BASE_DIR / "data" / "ohlcv.db"
OUT_JSON  = BASE_DIR / "data" / "macro" / "intermarket_narrative.json"
MODEL_VERSION = "v1.0"
sys.path.insert(0, str(BASE_DIR))

# IWF=iShares S&P500 Growth | IWD=iShares S&P500 Value | NOT IWM (size proxy)
_ETF_TICKERS      = ["SPY", "TLT", "GLD", "IWF", "IWD", "IWM", "SMH", "XLF", "XLE"]
_FRED_SERIES      = ["DGS10", "DGS2", "BAMLH0A0HYM2", "DFII10", "DTWEXBGS", "DCOILWTICO"]
_MIN_BARS         = 30
_LOOKBACK         = 65
_HY_STRESS_PCT    = 5.0    # 5.0 pct = 500bps -- market_regime.py convention
_HY_FAST_WID_PCT  = 0.5    # 0.5 pct = 50bps fast-widening in 5d
_DEAD_ZONE_ROC    = 1.0    # |ROC| < 1% for growth proxy
_DEAD_ZONE_YLD    = 0.05   # |delta| < 0.05ppt for DFII10
_GOLD_BOND_THRESH = 5.0    # +-5% -- UNCALIBRATED


def _get_macro_conn():
    from scripts.utils.db_connect import connect as db_connect
    DB_MACRO.parent.mkdir(parents=True, exist_ok=True)
    conn = db_connect(DB_MACRO)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS intermarket_daily ("
        "date TEXT PRIMARY KEY, quad_regime TEXT, narrative_primary TEXT,"
        "yield_spread_bps REAL, real_yield_pct REAL, hy_spread_bps REAL,"
        "dxy_roc_20d REAL, oil_roc_20d REAL,"
        "growth_vs_value TEXT, small_vs_large TEXT, semis_health TEXT,"
        "quad_confidence TEXT, rotation_summary TEXT, narrative_confidence TEXT,"
        "spy_close REAL, tlt_close REAL, gld_close REAL,"
        "iwf_close REAL, iwd_close REAL, iwm_close REAL,"
        "smh_close REAL, xlf_close REAL, xle_close REAL,"
        "model_version TEXT, computed_at TEXT)"
    )
    conn.commit()
    return conn


def _load_fred(days=_LOOKBACK):
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    result = {s: [] for s in _FRED_SERIES}
    if not DB_MACRO.exists():
        print("[intermarket] WARN: macro_series.db missing")
        return result
    try:
        from scripts.utils.db_connect import connect as db_connect
        conn = db_connect(DB_MACRO, read_only=True)
        for sid in _FRED_SERIES:
            rows = conn.execute(
                "SELECT date, value FROM macro_series WHERE series_id=? AND date>=? ORDER BY date",
                (sid, cutoff)).fetchall()
            result[sid] = [(r[0], r[1]) for r in rows if r[1] is not None]
        conn.close()
    except Exception as e:
        print(f"[intermarket] WARN FRED: {e}")
    return result


def _load_etf_closes(days=_LOOKBACK):
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    result = {t: [] for t in _ETF_TICKERS}
    if not DB_OHLCV.exists():
        print("[intermarket] WARN: ohlcv.db missing")
        return result
    try:
        from scripts.utils.db_connect import connect as db_connect
        conn = db_connect(DB_OHLCV, read_only=True)
        ph   = ",".join("?" * len(_ETF_TICKERS))
        rows = conn.execute(
            f"SELECT ticker, date, close FROM ohlcv WHERE ticker IN ({ph}) AND date>=? ORDER BY ticker, date",
            (*_ETF_TICKERS, cutoff)).fetchall()
        conn.close()
        grp = defaultdict(list)
        for ticker, dt, close in rows:
            if close is not None:
                grp[ticker].append((dt, float(close)))
        for t in _ETF_TICKERS:
            result[t] = grp[t]
    except Exception as e:
        print(f"[intermarket] WARN ETF: {e}")
    return result


def _latest(s): return s[-1][1] if s else None
def _roc_20d(s):
    if len(s) < 21: return None
    v0 = s[-22][1] if len(s) >= 22 else s[0][1]
    if not v0: return None
    return (s[-1][1] / v0 - 1) * 100
def _val_20d_ago(s): return (s[-22][1] if len(s) >= 22 else s[0][1]) if len(s) >= 2 else None
def _ratio_series(num, den):
    dm = {d: v for d, v in den}
    return [(dt, v / dm[dt]) for dt, v in num if dt in dm and dm[dt] != 0]
def _sma(s, n): return sum(v for _, v in s[-n:]) / n if len(s) >= n else None
def _ratio_vs_sma(ratio, n=50):
    if len(ratio) < _MIN_BARS: return "NOT_COMPUTED"
    sma = _sma(ratio, n)
    if not sma: return "NOT_COMPUTED"
    d = (ratio[-1][1] / sma - 1) * 100
    return "Leading" if d > 0.5 else ("Lagging" if d < -0.5 else "Neutral")


def _sig_yield_curve(dgs10, dgs2):
    NC = {"spread_bps": None, "direction": "NOT_COMPUTED", "implication": "NOT_COMPUTED", "shape": "NOT_COMPUTED"}
    if len(dgs10) < _MIN_BARS or len(dgs2) < _MIN_BARS: return NC
    v10, v2 = _latest(dgs10), _latest(dgs2)
    if v10 is None or v2 is None: return NC
    spread = (v10 - v2) * 100
    v10_20, v2_20 = _val_20d_ago(dgs10), _val_20d_ago(dgs2)
    dir_ = ("steepening" if spread > (v10_20 - v2_20)*100 else "flattening") if (v10_20 and v2_20) else "NOT_COMPUTED"
    shape = "Normal" if spread > 25 else ("Flat" if spread >= 0 else "Inverted")
    impl  = {"Normal": "Neutral", "Flat": "Caution", "Inverted": "Risk_Off"}[shape]
    return {"spread_bps": round(spread, 1), "direction": dir_, "implication": impl, "shape": shape}


def _sig_real_yield(dfii10):
    NC = {"value": None, "direction": "NOT_COMPUTED", "regime": "NOT_COMPUTED"}
    if len(dfii10) < _MIN_BARS: return NC
    v = _latest(dfii10)
    if v is None: return NC
    v20  = _val_20d_ago(dfii10)
    dir_ = ("rising" if v > v20 else "falling") if v20 is not None else "NOT_COMPUTED"
    reg  = "Supportive" if v < 0 else ("Neutral" if v <= 2.0 else "Headwind")
    return {"value": round(v, 2), "direction": dir_, "regime": reg}


def _sig_credit(hy):
    NC = {"hy_spread_bps": None, "stress": None, "fast_widening": None}
    if len(hy) < _MIN_BARS: return NC
    v = _latest(hy)
    if v is None: return NC
    stress = v > _HY_STRESS_PCT
    fw     = bool(len(hy) >= 6 and hy[-6][1] is not None and (v - hy[-6][1]) > _HY_FAST_WID_PCT)
    return {"hy_spread_bps": round(v * 100, 1), "stress": stress, "fast_widening": fw}


def _sig_dxy(dtwex):
    if len(dtwex) < 21: return "NOT_COMPUTED"
    roc = _roc_20d(dtwex)
    if roc is None: return "NOT_COMPUTED"
    return "Strong" if roc > 3.0 else ("Weak" if roc < -3.0 else "Neutral")


def _sig_oil(dcoil, spy):
    if len(dcoil) < 21 or len(spy) < 21: return "NOT_COMPUTED"
    o, s = _roc_20d(dcoil), _roc_20d(spy)
    if o is None or s is None: return "NOT_COMPUTED"
    if o > 0 and s > 0: return "Growth_Aligned"
    if o > 0 and s < 0: return "Stagflation_Signal"
    if o < 0 and s < 0: return "Falling_Demand"
    return "Neutral"


def _sig_gold_bond(gld, tlt):
    NC = {"pattern": "NOT_COMPUTED", "gold_20d_pct": None, "tlt_20d_pct": None, "flag": "GOLD_BOND_THRESHOLD_UNCALIBRATED"}
    if len(gld) < 21 or len(tlt) < 21: return NC
    gr, tr = _roc_20d(gld), _roc_20d(tlt)
    if gr is None or tr is None: return NC
    t = _GOLD_BOND_THRESH
    if gr > t and tr > t:       pat = "Safe_Haven"
    elif gr > t and tr < -t:    pat = "Inflation_Fear"
    elif gr < -t and tr > t:    pat = "Risk_On"
    else:                       pat = "Neutral"
    return {"pattern": pat, "gold_20d_pct": round(gr, 2), "tlt_20d_pct": round(tr, 2), "flag": "GOLD_BOND_THRESHOLD_UNCALIBRATED"}


def _sig_rotation(iwf, iwd, iwm, spy, smh):
    gv_r = _ratio_series(iwf, iwd)
    gv   = _ratio_vs_sma(gv_r, 50)
    gv_l = {"Leading": "Growth_Leading", "Lagging": "Value_Leading"}.get(gv, gv)
    sl_r = _ratio_series(iwm, spy)
    sl   = _ratio_vs_sma(sl_r, 50)
    sl_l = {"Leading": "Small_Leading", "Lagging": "Large_Leading"}.get(sl, sl)
    sm_r = _ratio_series(smh, spy)
    sm   = _ratio_vs_sma(sm_r, 50)
    sm_l = {"Leading": "Intact", "Lagging": "Deteriorating"}.get(sm, "Neutral" if sm == "Neutral" else sm)
    return {"growth_vs_value": gv_l, "small_vs_large": sl_l, "semis_health": sm_l}


def _classify_quad(iwf, iwd, dfii10):
    if len(iwf) < _MIN_BARS or len(iwd) < _MIN_BARS or len(dfii10) < _MIN_BARS:
        return "NOT_COMPUTED", "Low"
    gv_r  = _ratio_series(iwf, iwd)
    g_roc = _roc_20d(gv_r) if len(gv_r) >= 21 else None
    dv    = _latest(dfii10)
    d20   = _val_20d_ago(dfii10)
    if dv is None or d20 is None or g_roc is None:
        return "NOT_COMPUTED", "Low"
    i_delta = dv - d20
    # AND condition -- both axes must be in dead zone to call Sideways_Ambiguous
    if abs(g_roc) < _DEAD_ZONE_ROC and abs(i_delta) < _DEAD_ZONE_YLD:
        return "Sideways_Ambiguous", "Low"
    ga, iu = g_roc > 0, i_delta > 0
    if ga and not iu:    reg = "Goldilocks"
    elif ga and iu:      reg = "Overheating"
    elif not ga and iu:  reg = "Stagflation"
    else:                reg = "Recession_Risk"
    conf = "High" if (abs(g_roc) > 3.0 and abs(i_delta) > 0.1) else "Medium"
    return reg, conf


def _decode_narrative(credit, ry, quad_regime, gb, dfii10_rising):
    flags     = ["GOLD_BOND_THRESHOLD_UNCALIBRATED"]
    conflicts = []
    hs  = credit.get("stress")
    hf  = credit.get("fast_widening")
    hb  = credit.get("hy_spread_bps")
    rv  = ry.get("value")
    gbp = gb.get("pattern", "NOT_COMPUTED")
    if hs is None:
        return "NOT_COMPUTED", flags, conflicts
    if hs or hf:
        n = "Risk_Off"
        flags.append("HY_STRESS")
    elif rv is not None and rv < 0:
        n = "Peak_Inflation_Signal"
    elif rv is not None and rv > 2.0 and dfii10_rising:
        n = "Growth_Headwind"
    elif quad_regime == "Goldilocks":
        n = "Risk_On"
    elif quad_regime in ("Stagflation", "Overheating"):
        n = "Stagflation_Fear"
    else:
        n = "Neutral"
    if gbp == "Inflation_Fear" and hb is not None and hb < 350:
        conflicts.append("gold_bond=InflationFear but HY tight (<350bps)")
    if hs and quad_regime == "Goldilocks":
        conflicts.append("HY_STRESS but quad=Goldilocks -- credit/growth diverge")
    if gbp not in ("NOT_COMPUTED", "Neutral"):
        conflicts.append("gold_bond active but threshold uncalibrated -- cap confidence MEDIUM")
    return n, flags, conflicts


_IMPL = {
    "Risk_Off":              "Reduce exposure. HY stress = credit leads equity. Move to cash.",
    "Peak_Inflation_Signal": "Growth stocks favorable. Real yield falling = multiple expansion.",
    "Growth_Headwind":       "Reduce growth, increase quality/value. High real yield = multiple compression.",
    "Risk_On":               "Full deployment appropriate. AI/growth/semis leading.",
    "Stagflation_Fear":      "Rotate to energy/commodities. Avoid long-duration growth.",
    "Neutral":               "Selective. Regime unclear, focus on highest RS leaders only.",
    "NOT_COMPUTED":          "Insufficient data -- intermarket signals not yet available.",
}


def run():
    today       = date.today().isoformat()
    computed_at = datetime.now(timezone.utc).isoformat()
    print("[intermarket] Loading FRED and ETF data...", flush=True)
    fred = _load_fred()
    etf  = _load_etf_closes()
    dgs10  = fred["DGS10"];   dgs2  = fred["DGS2"];   hy    = fred["BAMLH0A0HYM2"]
    dfii10 = fred["DFII10"];  dtwex = fred["DTWEXBGS"]; dcoil = fred["DCOILWTICO"]
    spy = etf["SPY"]; tlt = etf["TLT"]; gld = etf["GLD"]
    iwf = etf["IWF"]; iwd = etf["IWD"]; iwm = etf["IWM"]
    smh = etf["SMH"]; xlf = etf["XLF"]; xle = etf["XLE"]
    all_s = [dgs10, dgs2, hy, dfii10, dtwex, dcoil, spy, tlt, gld, iwf, iwd, iwm, smh, xlf, xle]
    nc    = sum(1 for s in all_s if len(s) >= _MIN_BARS)
    compl = round(nc / len(all_s) * 100, 1)
    print(f"[intermarket] {nc}/{len(all_s)} series OK (>={_MIN_BARS} bars) = {compl}%")

    yc = _sig_yield_curve(dgs10, dgs2)
    ry = _sig_real_yield(dfii10)
    cr = _sig_credit(hy)
    dx = _sig_dxy(dtwex)
    ol = _sig_oil(dcoil, spy)
    gb = _sig_gold_bond(gld, tlt)
    ro = _sig_rotation(iwf, iwd, iwm, spy, smh)
    quad, qconf   = _classify_quad(iwf, iwd, dfii10)
    dfii10_rising = ry.get("direction") == "rising"
    narr, flags, conflicts = _decode_narrative(cr, ry, quad, gb, dfii10_rising)
    nconf   = "HIGH" if not conflicts else ("MEDIUM" if len(conflicts) == 1 else "LOW")
    rot_sum = (
        "Semis_Leading"   if ro.get("semis_health")    == "Intact"          else
        "Growth_Leading"  if ro.get("growth_vs_value") == "Growth_Leading"  else
        "Value_Leading"   if ro.get("growth_vs_value") == "Value_Leading"   else
        "Neutral"
    )
    out = {
        "date": today, "quad_regime": quad, "quad_confidence": qconf,
        "narrative_primary": narr, "narrative_confidence": nconf, "rotation_summary": rot_sum,
        "real_yield_pct": ry.get("value"), "yield_spread_bps": yc.get("spread_bps"),
        "yield_curve_shape": yc.get("shape", "NOT_COMPUTED"),
        "hy_spread_bps": cr.get("hy_spread_bps"), "hy_stress": cr.get("stress"),
        "dxy_regime": dx, "oil_signal": ol,
        "signals": {
            "yield_curve": {"spread_bps": yc.get("spread_bps"), "direction": yc.get("direction"), "implication": yc.get("implication")},
            "real_yield":  {"value": ry.get("value"), "direction": ry.get("direction"), "regime": ry.get("regime")},
            "credit":      {"hy_spread_bps": cr.get("hy_spread_bps"), "stress": cr.get("stress"), "fast_widening": cr.get("fast_widening")},
            "gold_bond":   {"pattern": gb.get("pattern"), "gold_20d_pct": gb.get("gold_20d_pct"), "tlt_20d_pct": gb.get("tlt_20d_pct")},
            "rotation":    ro,
        },
        "signal_conflicts": conflicts,
        "flags": flags,
        "portfolio_implication": _IMPL.get(narr, _IMPL["Neutral"]),
        "data_completeness_pct": compl,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[intermarket] Wrote {OUT_JSON.name}  quad={quad} ({qconf}) narr={narr}")
    try:
        conn = _get_macro_conn()
        conn.execute(
            "INSERT INTO intermarket_daily "
            "(date,quad_regime,narrative_primary,yield_spread_bps,real_yield_pct,hy_spread_bps,"
            "dxy_roc_20d,oil_roc_20d,growth_vs_value,small_vs_large,semis_health,"
            "quad_confidence,rotation_summary,narrative_confidence,"
            "spy_close,tlt_close,gld_close,iwf_close,iwd_close,iwm_close,"
            "smh_close,xlf_close,xle_close,model_version,computed_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(date) DO UPDATE SET "
            "quad_regime=excluded.quad_regime,narrative_primary=excluded.narrative_primary,"
            "yield_spread_bps=excluded.yield_spread_bps,real_yield_pct=excluded.real_yield_pct,"
            "hy_spread_bps=excluded.hy_spread_bps,dxy_roc_20d=excluded.dxy_roc_20d,"
            "oil_roc_20d=excluded.oil_roc_20d,growth_vs_value=excluded.growth_vs_value,"
            "small_vs_large=excluded.small_vs_large,semis_health=excluded.semis_health,"
            "quad_confidence=excluded.quad_confidence,rotation_summary=excluded.rotation_summary,"
            "narrative_confidence=excluded.narrative_confidence,"
            "spy_close=excluded.spy_close,tlt_close=excluded.tlt_close,gld_close=excluded.gld_close,"
            "iwf_close=excluded.iwf_close,iwd_close=excluded.iwd_close,iwm_close=excluded.iwm_close,"
            "smh_close=excluded.smh_close,xlf_close=excluded.xlf_close,xle_close=excluded.xle_close,"
            "model_version=excluded.model_version,computed_at=excluded.computed_at",
            (today, quad, narr,
             yc.get("spread_bps"), ry.get("value"), cr.get("hy_spread_bps"),
             _roc_20d(dtwex), _roc_20d(dcoil),
             ro.get("growth_vs_value"), ro.get("small_vs_large"), ro.get("semis_health"),
             qconf, rot_sum, nconf,
             _latest(spy), _latest(tlt), _latest(gld),
             _latest(iwf), _latest(iwd), _latest(iwm),
             _latest(smh), _latest(xlf), _latest(xle),
             MODEL_VERSION, computed_at))
        conn.commit()
        conn.close()
        print(f"[intermarket] DB row upserted for {today}")
    except Exception as e:
        print(f"[intermarket] WARN DB write: {e}")


if __name__ == "__main__":
    run()
