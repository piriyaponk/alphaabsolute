"""
A06 — Leadership Curator: Minervini SEPA 5-gate screen.
Reads RS universe (latest.json) + fundamentals_summary (ohlcv.db) + OHLCV.
Outputs data/leadership/top30_watchlist.json and data/leadership/top10_active.json.

Gate logic:
  1. RS Gate:          rs_pct_3m > 70 AND rs_pct_6m > 70
  2. Fundamental Gate: eps_yoy_pct > 25 AND rev_yoy_pct > 25  (tri-state: -1=unknown=skip)
  3. Quality Gate:     gm_trend != "Contracting"               (tri-state: None=unknown=skip)
  4. Technical Gate:   pct_from_52w_high > -20% AND adtv_6m > $15M
  5. Stage Gate:       Minervini SEPA 8 conditions S1-S8 (ALL must pass)

Top 30 Watchlist : tickers where known_gates_passed >= 4
Top 10 Active    : tickers where all 5 gates pass (or unknown-skipped to 4), max 10,
                   ranked by rs_mom_1m_3m desc; "setup_confirmed": false (A08 updates later)

Architecture notes:
  - 52W high/low uses adjusted close (not raw high/low) -- avoids close<low anomaly (~41,960 rows)
  - S8 threshold = 1.20 (BOA-005 DEC-013, 2026-05-24: raised from 10% to 20%)
  - S2 requires 221 bars (200 for MA200 + 21 for trend offset); if <221 -> S2=FAIL
  - gate_eps=-1 / gate_rev=-1 = UNKNOWN; gate_gm=-1 if gm_trend is None = UNKNOWN
  - gates_passed counts only known (non -1) passes; denominator is always 5
  - HOT theme bonus: REJECTED (BOA backtest 2026-05-23); RS threshold stays at 70th
  - ADTV uses close*volume (adjusted close x volume REAL); float-volume error < $1 vs $15M threshold
"""

import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

sys.stdout.reconfigure(line_buffering=True)

ROOT    = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "ohlcv.db"
RS_PATH = ROOT / "data" / "rs_universe" / "latest.json"
OUT_DIR = ROOT / "data" / "leadership"

OUT_DIR.mkdir(parents=True, exist_ok=True)

TODAY_STR = date.today().isoformat()

# Constants
RS_3M_MIN        = 70.0
RS_6M_MIN        = 70.0
EPS_MIN_PCT      = 25.0
REV_MIN_PCT      = 25.0
ADTV_MIN_USD     = 15_000_000
PCT_FROM_52W_MIN = -0.20
S4_TOLERANCE     = 0.97     # MA150 >= MA200 * 0.97  (BOA backtest DEC-013)
S6_TOLERANCE     = 0.95     # price >= MA50 * 0.95   (BOA backtest DEC-013)
S8_THRESHOLD     = 1.20     # price >= 52W_low * 1.20 (BOA-005 DEC-013)
MIN_BARS_S2      = 221      # MA200 (200) + 21 trading-day trend offset
MIN_BARS_MA      = 200
MIN_BARS_ADTV    = 63
TOP30_GATE_MIN   = 4


def _load_rs_universe() -> dict:
    if not RS_PATH.exists():
        raise RuntimeError(f"RS universe missing: {RS_PATH}. Run A03 first.")
    data = json.loads(RS_PATH.read_text(encoding="utf-8"))
    universe = data.get("universe", {})
    if not universe:
        raise RuntimeError("RS universe/latest.json has empty 'universe' dict.")
    print(f"[A06] RS universe loaded: {len(universe)} tickers")
    return universe


def _load_fundamentals() -> dict:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT ticker, eps_yoy_pct, rev_yoy_pct, gm_trend, gate_eps, gate_rev, gate_gm "
        "FROM fundamentals_summary"
    ).fetchall()
    conn.close()
    fund = {}
    for ticker, eps_yoy, rev_yoy, gm_trend, gate_eps, gate_rev, gate_gm in rows:
        fund[ticker] = {
            "eps_yoy_pct": eps_yoy,
            "rev_yoy_pct": rev_yoy,
            "gm_trend":    gm_trend,
            "gate_eps":    gate_eps if gate_eps is not None else -1,
            "gate_rev":    gate_rev if gate_rev is not None else -1,
            "gate_gm":     gate_gm  if gate_gm  is not None else -1,
        }
    print(f"[A06] Fundamentals loaded: {len(fund)} tickers")
    return fund


def _fetch_ohlcv_bulk(tickers: list) -> dict:
    """
    Bulk fetch OHLCV for given tickers (last ~252 bars, adjusted close).
    Filters: close > 0 AND high IS NOT NULL AND low IS NOT NULL.
    Uses composite index idx_ohlcv_ticker_date.
    Returns dict: ticker -> {"closes": [...newest first], "vols": [...newest first]}
    """
    if not tickers:
        return {}
    cutoff = (date.today() - timedelta(days=400)).isoformat()
    placeholders = ",".join("?" * len(tickers))
    sql = f"""
        SELECT ticker, close, volume
        FROM ohlcv
        WHERE ticker IN ({placeholders})
          AND date >= ?
          AND close > 0
          AND high IS NOT NULL
          AND low  IS NOT NULL
        ORDER BY ticker, date ASC
    """
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(sql, tickers + [cutoff]).fetchall()
    conn.close()

    buckets: dict = {}
    for ticker, close, volume in rows:
        if ticker not in buckets:
            buckets[ticker] = {"closes": [], "vols": []}
        buckets[ticker]["closes"].append(close)
        buckets[ticker]["vols"].append(volume if volume is not None else 0.0)

    out = {}
    for ticker, d in buckets.items():
        closes = d["closes"][-252:][::-1]   # newest first
        vols   = d["vols"][-252:][::-1]
        out[ticker] = {"closes": closes, "vols": vols}
    return out


def _compute_technicals(closes: list, vols: list) -> dict | None:
    """
    Compute MAs from adjusted close series (newest-first).
    Returns None if < MIN_BARS_MA bars.
    """
    n = len(closes)
    if n < MIN_BARS_MA:
        return None

    ma50  = mean(closes[:50])
    ma150 = mean(closes[:150]) if n >= 150 else None
    ma200 = mean(closes[:200])

    # S2: MA200 trend requires 221 bars
    ma200_21d = mean(closes[21:221]) if n >= MIN_BARS_S2 else None

    high_52w = max(closes[:252]) if n >= 252 else max(closes)
    low_52w  = min(closes[:252]) if n >= 252 else min(closes)

    adtv_bars = [c * v for c, v in zip(closes[:126], vols[:126]) if v > 0]
    adtv_6m   = mean(adtv_bars) if len(adtv_bars) >= MIN_BARS_ADTV else 0.0

    return {
        "ma50":      ma50,
        "ma150":     ma150,
        "ma200":     ma200,
        "ma200_21d": ma200_21d,
        "high_52w":  high_52w,
        "low_52w":   low_52w,
        "adtv_6m":   adtv_6m,
        "n_bars":    n,
    }


def _gate_fundamental(fund_row: dict | None) -> int:
    """
    Tri-state: 1=PASS, 0=FAIL, -1=UNKNOWN.
    PASS: both gate_eps=1 AND gate_rev=1.
    FAIL: either is 0 (confirmed failing).
    UNKNOWN: at least one is -1, none is 0.
    """
    if fund_row is None:
        return -1
    ge, gr = fund_row["gate_eps"], fund_row["gate_rev"]
    if ge == 1 and gr == 1:
        return 1
    if ge == 0 or gr == 0:
        return 0
    return -1


def _gate_quality(fund_row: dict | None) -> int:
    """
    Tri-state: gm_trend = None -> -1 (UNKNOWN, safe to skip per unknown-is-safe logic).
    gm_trend = "Contracting" -> 0 (FAIL). Otherwise -> 1 (PASS).
    """
    if fund_row is None:
        return -1
    gm = fund_row.get("gm_trend")
    if gm is None:
        return -1
    return 0 if gm == "Contracting" else 1


def _gate_technical(price: float, tech: dict) -> int:
    pct = (price - tech["high_52w"]) / tech["high_52w"]
    if pct < PCT_FROM_52W_MIN:
        return 0
    if tech["adtv_6m"] < ADTV_MIN_USD:
        return 0
    return 1


def _gate_stage(price: float, tech: dict) -> tuple:
    """
    Minervini SEPA S1-S8. Returns (1|0, [s1..s8]).
    S2 = False if <221 bars (ma200_21d is None).
    S3/S4/S5 = False if <150 bars (ma150 is None).
    S8 uses BOA-005 DEC-013 threshold of 1.20 (not 1.10).
    """
    ma50, ma150, ma200 = tech["ma50"], tech["ma150"], tech["ma200"]
    ma200_21d = tech["ma200_21d"]
    high_52w, low_52w = tech["high_52w"], tech["low_52w"]

    s1 = price > ma200
    s2 = (ma200 > ma200_21d)          if ma200_21d is not None else False
    s3 = (price > ma150)               if ma150     is not None else False
    s4 = (ma150 >= ma200 * S4_TOLERANCE) if ma150   is not None else False
    s5 = (ma50  > ma150)               if ma150     is not None else False
    s6 = price >= ma50 * S6_TOLERANCE
    s7 = price >= high_52w * 0.80
    s8 = price >= low_52w  * S8_THRESHOLD  # BOA-005 DEC-013

    return (1 if all([s1, s2, s3, s4, s5, s6, s7, s8]) else 0), [s1, s2, s3, s4, s5, s6, s7, s8]


def _count_known_passes(*gates) -> int:
    return sum(g == 1 for g in gates if g != -1)


def _has_known_failure(*gates) -> bool:
    return any(g == 0 for g in gates)


def run() -> None:
    print(f"[A06] Leadership Curator -- {TODAY_STR}")

    universe  = _load_rs_universe()
    fund_map  = _load_fundamentals()

    # Gate 1: RS prefilter
    rs_pass = {
        t: d for t, d in universe.items()
        if (d.get("rs_3m_pct") or 0) > RS_3M_MIN and (d.get("rs_6m_pct") or 0) > RS_6M_MIN
    }
    print(f"[A06] RS gate passed: {len(rs_pass)} / {len(universe)}")

    # ADTV prefilter (from pre-computed rs universe field -- no SQL needed)
    adtv_pass = {
        t: d for t, d in rs_pass.items()
        if d.get("adtv_6m_usd", 0) >= ADTV_MIN_USD
    }
    print(f"[A06] ADTV prefilter: {len(adtv_pass)} pass")

    # Bulk OHLCV fetch for MA computation
    ohlcv_map = _fetch_ohlcv_bulk(list(adtv_pass.keys()))
    print(f"[A06] OHLCV fetched for {len(ohlcv_map)} tickers")

    results = []
    for ticker, rs_data in adtv_pass.items():
        price = rs_data.get("price_last")
        if not price or price <= 0:
            continue

        ohlcv = ohlcv_map.get(ticker)
        if not ohlcv:
            continue

        tech = _compute_technicals(ohlcv["closes"], ohlcv["vols"])
        if tech is None:
            continue

        fund     = fund_map.get(ticker)
        g_rs     = 1
        g_fund   = _gate_fundamental(fund)
        g_qual   = _gate_quality(fund)
        g_tech   = _gate_technical(price, tech)
        g_stage, s_flags = _gate_stage(price, tech)

        known_passes  = _count_known_passes(g_rs, g_fund, g_qual, g_tech, g_stage)
        known_failure = _has_known_failure(g_rs, g_fund, g_qual, g_tech, g_stage)

        if known_passes < TOP30_GATE_MIN:
            continue

        results.append({
            "ticker":           ticker,
            "gates_passed":     known_passes,
            "gate_rs":          g_rs,
            "gate_fund":        g_fund,
            "gate_quality":     g_qual,
            "gate_technical":   g_tech,
            "gate_stage":       g_stage,
            "s_flags":          s_flags,
            "rs_pct_3m":        rs_data.get("rs_3m_pct"),
            "rs_pct_6m":        rs_data.get("rs_6m_pct"),
            "rs_mom_1m_3m":     rs_data.get("rs_mom_1m_3m", 0),
            "rs_composite":     rs_data.get("rs_composite_pct"),
            "price":            price,
            "adtv_6m_usd":      tech["adtv_6m"],
            "pct_from_52w_high": round((price - tech["high_52w"]) / tech["high_52w"] * 100, 2),
            "ma50":             round(tech["ma50"], 2),
            "ma200":            round(tech["ma200"], 2),
            "eps_yoy_pct":      fund["eps_yoy_pct"] if fund else None,
            "rev_yoy_pct":      fund["rev_yoy_pct"] if fund else None,
            "gm_trend":         fund["gm_trend"]    if fund else None,
            "phase":            rs_data.get("phase"),
            "inflection":       rs_data.get("inflection", False),
            "has_known_fail":   known_failure,
        })

    # Rank: gates_passed desc, then rs_mom_1m_3m desc
    results.sort(key=lambda x: (-x["gates_passed"], -(x["rs_mom_1m_3m"] or 0)))
    top30 = results[:30]

    # Top10 active: no known failure, stage gate passed, technical gate passed
    top10_pool = [
        t for t in top30
        if not t["has_known_fail"] and t["gate_stage"] == 1 and t["gate_technical"] == 1
    ]
    top10_pool.sort(key=lambda x: -(x["rs_mom_1m_3m"] or 0))
    top10 = top10_pool[:10]

    watchlist_out = {"date": TODAY_STR, "count": len(top30), "tickers": top30}
    active_out    = {
        "date": TODAY_STR, "count": len(top10), "setup_confirmed": False,
        "tickers": [{**t, "setup_confirmed": False} for t in top10],
    }

    (OUT_DIR / "top30_watchlist.json").write_text(
        json.dumps(watchlist_out, indent=2, default=str), encoding="utf-8"
    )
    (OUT_DIR / "top10_active.json").write_text(
        json.dumps(active_out, indent=2, default=str), encoding="utf-8"
    )

    print(f"[A06] Top30 watchlist: {len(top30)} tickers")
    print(f"[A06] Top10 active:    {len(top10)} tickers")
    if top30:
        preview = ", ".join(f"{t['ticker']}({t['gates_passed']}/5)" for t in top30[:5])
        print(f"[A06] Top candidates:  {preview}")


if __name__ == "__main__":
    run()
