"""
us_screens_refresh.py -- US RS ranking, Minervini screen and sector RS, computed on GitHub Actions
==================================================================================================
Why: data/rs_universe/latest.json, the Minervini screen and the RS screen were produced only on the
CIO's PC. With the PC off, every US screen on CI ran on an old ranking (72 days old on 2026-12-25).

Downloads ~2 years of daily bars for the whole active universe (Yahoo, ~1 min for ~5,000 names), cuts
stocks and indexes at the same completed session, then writes:
  data/rs_universe/benchmark_distribution.json  same builder as rs_benchmark.py
  data/rs_universe/latest.json                  same percentile functions as rs_ranker.py
  data/research/us_screens_daily.json           Minervini + RS leaders + sector ETF RS
  data/research/dr/aa_dr_signals.json           AA-US rules on names with a DR (aa_dr_trader.py)

The two rs_universe files are for the rest of this CI run only and are NOT committed: the PC publishes
its own latest.json, and two writers on one file would conflict.

Exit 1 (writing nothing) if coverage is too low. The committed latest.json then stays in place and the
morning message reports it as old.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.paper_trading.aa_dr_trader import write_signals
from scripts.pre_compute import rs_ranker
from scripts.pre_compute.rs_benchmark import _build_breakpoints
from scripts.pre_compute.trend_template_screener import (
    ADTV_MIN_USD, RS_3M_MIN, RS_6M_MIN, _compute_technicals, _gate_stage, _gate_technical)

UNIVERSE = ROOT / "data/universe/ci_universe.json"       # weekly.yml
if not UNIVERSE.exists():
    UNIVERSE = ROOT / "data/universe/active_universe.json"
DR_MAP   = ROOT / "data/research/dr/dr_map.json"
US_STATE = ROOT / "data/paper_trading/state.json"
OUT      = ROOT / "data/research/us_screens_daily.json"

TF_DAYS = {"rs_1w": 5, "rs_2w": 10, "rs_1m": 21, "rs_3m": 63, "rs_6m": 126, "rs_12m": 252}
RS_LEADER_MIN = 95     # same cut as pulse_us_best_final.py; PULSE-US itself starts at 90
THREADS       = 16
MIN_COVERAGE  = 0.8    # share of the universe that must have a bar on the market date
SECTOR_ETFS = {
    "XLK": "Technology", "XLC": "Communication", "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples", "XLE": "Energy", "XLF": "Financials", "XLV": "Health Care",
    "XLI": "Industrials", "XLB": "Materials", "XLRE": "Real Estate", "XLU": "Utilities",
}


def fetch(ticker: str):
    """(adjusted close, volume) by date, or None. Two tries: Yahoo errors here are transient."""
    url = (f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker.replace('.', '-')}"
           f"?interval=1d&range=2y")
    for _ in range(2):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            d = r.json()["chart"]["result"][0]
            idx = (pd.to_datetime(d["timestamp"], unit="s", utc=True)
                   .tz_convert("America/New_York").strftime("%Y-%m-%d"))
            df = pd.DataFrame({"c": d["indicators"]["adjclose"][0]["adjclose"],
                               "v": d["indicators"]["quote"][0]["volume"]}, index=idx)
            return df[~df.index.duplicated(keep="last")]
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
            continue
    return None


def load_tickers() -> list[str]:
    tickers = set(json.loads(UNIVERSE.read_text(encoding="utf-8"))["tickers"])
    tickers |= set(json.loads(DR_MAP.read_text(encoding="utf-8"))["map"])
    tickers |= set(json.loads(US_STATE.read_text(encoding="utf-8")).get("positions", {}))
    return sorted(tickers - {"QQQ", "SPY", "IWM", ""})


def last_completed_session(dates: list[str], now_et: datetime) -> str:
    """Newest date whose US session has closed; an intraday bar is not a close."""
    if dates[-1] == now_et.strftime("%Y-%m-%d") and (now_et.hour, now_et.minute) < (16, 15):
        return dates[-2]
    return dates[-1]


def sector_rs(px: pd.DataFrame) -> list[dict]:
    rows = []
    for etf, name in SECTOR_ETFS.items():
        ex = {}
        for key, n in (("rs_1m", 21), ("rs_3m", 63)):
            ex[key] = round(((px[etf].iloc[-1] / px[etf].iloc[-1 - n])
                             / (px["SPY"].iloc[-1] / px["SPY"].iloc[-1 - n]) - 1) * 100, 1)
        rows.append({"sector": etf, "name": name, **ex})
    return rows


def main():
    tickers = load_tickers()
    symbols = tickers + ["QQQ", "SPY", "IWM"] + list(SECTOR_ETFS)
    with ThreadPoolExecutor(THREADS) as ex:
        bars = {t: b for t, b in zip(symbols, ex.map(fetch, symbols)) if b is not None}
    missing = [s for s in ["QQQ", "SPY", "IWM", *SECTOR_ETFS] if s not in bars]
    if missing:
        sys.exit(f"[us_screens] index/sector ETF data missing: {missing}")

    qqq_dates = list(bars["QQQ"]["c"].dropna().index)
    market_date = last_completed_session(qqq_dates, datetime.now(ZoneInfo("America/New_York")))
    calendar = [d for d in qqq_dates if d <= market_date]
    px  = pd.DataFrame({t: b["c"] for t, b in bars.items()}).reindex(calendar)
    vol = pd.DataFrame({t: b["v"] for t, b in bars.items()}).reindex(calendar)

    # Stocks and index must end on the same session (CLAUDE.md, RS Ranker rule).
    current = [t for t in tickers if t in px and pd.notna(px[t].iloc[-1])]
    print(f"[us_screens] market date {market_date}: {len(current)}/{len(tickers)} tickers current")
    if len(current) < MIN_COVERAGE * len(tickers):
        sys.exit("[us_screens] coverage too low -- nothing written")
    if "--check" in sys.argv:      # weekly.yml: only test that prices load for the list
        return
    if px[["SPY", "IWM", *SECTOR_ETFS]].iloc[-1].isna().any():
        sys.exit("[us_screens] an index or sector ETF has no bar on the market date -- nothing written")

    filled = px.ffill(limit=3)
    ratio = {}
    for tf, n in TF_DAYS.items():
        r = filled.iloc[-1] / filled.iloc[-1 - n]
        ratio[tf] = (r / r["QQQ"] - 1) * 100

    now = datetime.now(timezone.utc).isoformat()
    dist = {tf: _build_breakpoints(ratio[tf][current].dropna().tolist()) for tf in TF_DAYS}
    (rs_ranker.DATA_DIR / "benchmark_distribution.json").write_text(json.dumps(
        {"date": market_date, "computed_at": now, "benchmark_size": len(current),
         "distributions": dist, "index": "QQQ"}, indent=2), encoding="utf-8")

    raw, tech, price = {}, {}, {}
    for t in current:
        closes = px[t].dropna()
        if len(closes) < 25:
            continue
        vols = vol[t].reindex(closes.index).fillna(0)
        raw[t] = {tf: (round(float(ratio[tf][t]), 2) if pd.notna(ratio[tf][t]) else None)
                  for tf in TF_DAYS}
        price[t] = float(closes.iloc[-1])
        raw[t]["adtv"] = float((closes * vols).tail(126).mean())
        tech[t] = _compute_technicals(closes.tolist()[::-1][:252], vols.tolist()[::-1][:252])

    pcts = rs_ranker.rank_universe(raw)
    universe = {}
    for t in sorted(pcts, key=lambda t: -(pcts[t].get("rs_composite_pct") or 0)):
        p = pcts[t]
        universe[t] = {"ticker": t, **{f"{tf}_pct": p.get(f"{tf}_pct") for tf in TF_DAYS},
                       "rs_composite_pct": p.get("rs_composite_pct"), "rs_source": p["rs_source"],
                       "adtv_6m_usd": round(raw[t]["adtv"]), "price_last": round(price[t], 4)}
    (rs_ranker.DATA_DIR / "latest.json").write_text(json.dumps(
        {"date": market_date, "run_date": now[:10], "computed_at": now, "rs_source": "market",
         "index": "QQQ", "built_by": "scripts/ci/us_screens_refresh.py",
         "universe_count": len(universe), "universe": universe}), encoding="utf-8")

    def row(t):
        u = universe[t]
        return {"ticker": t, "price": round(price[t], 2), "rs_pct": u["rs_composite_pct"],
                "rs_3m_pct": u["rs_3m_pct"], "rs_6m_pct": u["rs_6m_pct"]}

    liquid = [t for t in universe if raw[t]["adtv"] >= ADTV_MIN_USD]
    minervini = [t for t in liquid if tech[t]
                 and (universe[t]["rs_3m_pct"] or 0) > RS_3M_MIN
                 and (universe[t]["rs_6m_pct"] or 0) > RS_6M_MIN
                 and _gate_technical(price[t], tech[t]) == 1
                 and _gate_stage(price[t], tech[t])[0] == 1]
    leaders = [t for t in liquid if (universe[t]["rs_composite_pct"] or 0) >= RS_LEADER_MIN]
    OUT.write_text(json.dumps(
        {"date": market_date, "computed_at": now, "n_universe": len(universe), "n_liquid": len(liquid),
         "minervini": [row(t) for t in minervini], "rs_leaders": [row(t) for t in leaders],
         "sectors": sector_rs(filled)}, indent=2), encoding="utf-8")
    print(f"[us_screens] liquid {len(liquid)} | Minervini {len(minervini)} | RS>={RS_LEADER_MIN} {len(leaders)}")
    cols = current + ["SPY", "IWM"]
    write_signals(px[cols], vol[cols], json.loads(DR_MAP.read_text(encoding="utf-8"))["map"])


if __name__ == "__main__":
    main()
