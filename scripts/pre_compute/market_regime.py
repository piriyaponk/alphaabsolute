"""
market_regime.py -- A01 Market Health Engine
Classifies daily market regime using breadth from ohlcv.db.
Writes data/regime/market_health.json + breadth_history SQLite table.
Run: python -X utf8 scripts/pre_compute/market_regime.py
"""
import sys, json, sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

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


def _compute_breadth(conn, today_str):
    """Read 201 calendar days of ohlcv, compute breadth for today."""
    since = (datetime.strptime(today_str, "%Y-%m-%d") - timedelta(days=201)).strftime("%Y-%m-%d")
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

    ab50 = ab200 = adv = dec = nh = nl2 = uv = dv = nt = 0
    for tkr, data in tickers.items():
        cc = [c for c in data["closes"] if c is not None]
        if not cc or data["dates"][-1] != today_str: continue
        n = len(cc)
        m50  = sum(cc[-50:])  / min(n, 50)  if n >= 20 else None
        m200 = sum(cc[-200:]) / min(n, 200) if n >= 50 else None
        tc = cc[-1]; pc = cc[-2] if n >= 2 else None
        tv = data["volumes"][-1] or 0
        nt += 1
        if m50  and tc > m50:  ab50  += 1
        if m200 and tc > m200: ab200 += 1
        if pc is not None:
            if tc > pc:   adv += 1; uv += tv
            elif tc < pc: dec += 1; dv += tv
        c63 = cc[-63:]
        if tc >= max(c63) * 0.99: nh += 1
        if tc <= min(c63) * 1.01: nl2 += 1
    p50  = round(ab50  / nt * 100, 1) if nt > 0 else 0.0
    p200 = round(ab200 / nt * 100, 1) if nt > 0 else 0.0
    return {"pct_above_50dma": p50, "pct_above_200dma": p200,
            "ad_advances": adv, "ad_declines": dec,
            "new_highs": nh, "new_lows": nl2,
            "up_volume": uv, "down_volume": dv,
            "up_volume_ratio_15d": upvr, "breadth_n_sample": nt}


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
    print(f"  [regime] Computing breadth for {today}...")
    breadth = _compute_breadth(conn, today)
    if not breadth:
        print("  [regime] No breadth data -- neutral defaults")
        breadth = {"pct_above_50dma": 0.0, "pct_above_200dma": 0.0,
                   "ad_advances": 0, "ad_declines": 0, "new_highs": 0, "new_lows": 0,
                   "up_volume": 0, "down_volume": 0, "up_volume_ratio_15d": 0.5, "breadth_n_sample": 0}
    scores = _score_regime(breadth)
    conn.execute(
        "INSERT OR REPLACE INTO breadth_history "
        "(date, pct_above_50dma, pct_above_200dma, ad_advances, ad_declines, "
        " net_advances, new_highs, new_lows, up_volume, down_volume, "
        " up_volume_ratio_15d, breadth_n_sample, mcclellan_oscillator, mcclellan_summation) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (today, breadth.get("pct_above_50dma"), breadth.get("pct_above_200dma"),
         breadth.get("ad_advances"), breadth.get("ad_declines"),
         breadth.get("ad_advances", 0) - breadth.get("ad_declines", 0),
         breadth.get("new_highs"), breadth.get("new_lows"),
         breadth.get("up_volume"), breadth.get("down_volume"),
         breadth.get("up_volume_ratio_15d"), breadth.get("breadth_n_sample"), None, None)
    )
    conn.commit()
    osc, summ = _compute_mcclellan(conn)
    if osc is not None:
        conn.execute("UPDATE breadth_history SET mcclellan_oscillator=?, mcclellan_summation=? WHERE date=?", (osc, summ, today))
        conn.commit()
        print(f"  [regime] McClellan osc={osc} summ={summ}")
    else:
        print("  [regime] McClellan: <39 rows, not computed")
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
    }
    OUT_FILE.write_text(json.dumps(health, indent=2), encoding="utf-8")
    print(f"  [regime] {scores['regime']} score={scores['effective_score']} cf={scores['cash_floor']:.0%} -> {OUT_FILE}")


if __name__ == "__main__":
    run()
