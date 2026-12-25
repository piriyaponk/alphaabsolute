"""
aa_dr_trader.py -- AlphaAbsolute-DR paper portfolio
====================================================
Same rules as AlphaAbsolute-US (System 4, v4_paper_trader.py), whose signal and sizing functions are
imported, not copied. Signals use the US stock; the portfolio holds its Depositary Receipt on SET, in THB.

  RS       ranked against every US stock trading >= $10M a day, then only names with a DR are kept
  Gates    RS >= 80, price > MA200, volume trend, therapeutics block; top 15 by RS, vol-parity weights
  Regime   IWM vs MA200: 100% / 50% invested. Checked at each month's rebalance and after each week

What a DR changes:
  - The DR must trade >= DR_ADTV_MIN a day. Issuer order 80 > 01 > 23 > others (dr_mapper rule) applies
    among those that do.
  - The decision is made in the morning from the US close, before SET opens. Orders therefore wait in
    the state file and fill at the DR's next close, with 0.5% cost a side (DR price steps alone are ~0.5%).
  - No bar with volume = no fill; the order waits.

us_screens_refresh.py has every US price in memory and calls write_signals(). This script then trades.
State: data/paper_trading/dr_state.json. The first trade is at the first month change after the state is made.
Usage: python scripts/paper_trading/aa_dr_trader.py
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/research"))
from scripts.paper_trading.v4_paper_trader import (
    ADTV_MIN, MIN_BARS, RS_THRESH, THERAPEUTICS_STAGE_BLOCK, TOP_N, compute_signals, tg_send, vp_weights)
from scripts.research.dr.dr_mapper import ISSUER_PRIORITY, _issuer_code
from scripts.research.dr.dr_refresh import yahoo_bars

STATE       = ROOT / "data/paper_trading/dr_state.json"
SIGNALS     = ROOT / "data/research/dr/aa_dr_signals.json"
DR_MAP      = ROOT / "data/research/dr/dr_map.json"
START_NAV   = 1_000_000.0    # THB
COST_SIDE   = 0.005
DR_ADTV_MIN = 500_000        # THB/day; a 10% position is then at most 20% of a day's trading (A10 rule)
MAX_SIGNAL_AGE = 5           # calendar days between the US close used and the decision
BKK = timezone(timedelta(hours=7))


# ── Signals (called by us_screens_refresh.py) ────────────────────────────────

def tradable_dr(info: dict) -> str | None:
    """The DR to hold: best issuer among those liquid enough, or None."""
    ok = [(ISSUER_PRIORITY.get(_issuer_code(s), 10), -v, s)
          for s, v in info.get("traded_thb", {}).items() if v >= DR_ADTV_MIN]
    return min(ok)[2] if ok else None


def write_signals(px: pd.DataFrame, vol: pd.DataFrame, dr_map: dict) -> dict:
    """px/vol: US daily adjusted close and volume by date string, including SPY and IWM."""
    iwm = px["IWM"].dropna()
    bull = iwm > iwm.rolling(200, min_periods=150).mean()
    weeks = pd.to_datetime(iwm.index).isocalendar()
    week_ends = iwm.index[(weeks["week"] != weeks["week"].shift(-1)).values]
    now_week = tuple(datetime.now(BKK).isocalendar()[:2])
    done = [d for d in week_ends if tuple(datetime.fromisoformat(d).isocalendar()[:2]) < now_week
            or datetime.now(BKK).weekday() >= 5]

    adtv = (px * vol).tail(63).mean() / 1e6
    liquid = [t for t in px if t in ("SPY", "IWM") or (adtv[t] >= ADTV_MIN and pd.notna(px[t].iloc[-1]))]
    sig = compute_signals({t: (px[t].dropna(), vol[t].dropna()) for t in liquid}, px["SPY"].dropna())
    sig = sig.set_index("ticker")
    vt = 0.75 if bull.iloc[-1] else 0.95
    in_map = sig[sig.index.isin(dr_map)]
    ok = in_map[(in_map["rs_pct"] >= RS_THRESH) & (in_map["vs_ma200_pct"] >= 0) & (in_map["vol_trend"] >= vt)
                & ~in_map.index.isin(THERAPEUTICS_STAGE_BLOCK)].sort_values("rs_pct", ascending=False)
    passed, thin = [], []
    for t, r in ok.iterrows():
        dr = tradable_dr(dr_map[t])
        if dr is None:
            thin.append(t)
            continue
        passed.append({"ticker": t, "dr": dr, "dr_traded_thb": dr_map[t]["traded_thb"][dr],
                       "price": round(float(r["close"]), 2), "rs_pct": round(float(r["rs_pct"]), 1),
                       "beta": round(float(r["beta"]), 3), "realized_vol": round(float(r["realized_vol"]), 4)})
    out = {"date": px.index[-1], "n_ranked": len(sig), "n_with_dr": len(in_map),
           "bull": bool(bull.iloc[-1]), "week_end": done[-1], "week_bull": bool(bull[done[-1]]),
           "passed": passed, "too_thin": thin}
    SIGNALS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"[AA-DR] {out['date']}: {len(in_map)} DR stocks ranked among {len(sig)}; "
          f"{len(passed)} pass, {len(thin)} pass but their DR is too thin")
    return out


# ── Portfolio ────────────────────────────────────────────────────────────────

def target_weights(sig: dict) -> dict:
    top = sig["passed"][:TOP_N]
    if not top:
        return {}
    w = vp_weights(pd.DataFrame(top), 1.0 if sig["bull"] else 0.5)
    return {r["dr"]: round(float(x), 5) for r, x in zip(top, w)}


def decide(st: dict, sig: dict, today: str, weekday: int) -> str | None:
    """Set st['pending'] when a rebalance or an exposure change is due. Returns what was decided."""
    anchor = st["last_rebalance"] or st["inception_date"]
    if weekday < 5 and anchor[:7] < today[:7]:
        st["pending"] = {"kind": "rebalance", "decided": today, "weights": target_weights(sig),
                         "names": {r["dr"]: r["ticker"] for r in sig["passed"][:TOP_N]}, "filled": []}
        st["last_rebalance"] = today
        st["exposure"] = 1.0 if sig["bull"] else 0.5
        return "rebalance"
    want = 1.0 if sig["week_bull"] else 0.5
    if st["positions"] and not st["pending"] and sig["week_end"] >= st["last_rebalance"] and want != st["exposure"]:
        k = want / st["exposure"]
        weights = {s: round(p["shares"] * p["price"] / st["nav"] * k, 5) for s, p in st["positions"].items()}
        total = sum(weights.values())
        if total > 1:
            weights = {s: w / total for s, w in weights.items()}
        st["pending"] = {"kind": "exposure", "decided": today, "weights": weights,
                         "names": {s: p["us"] for s, p in st["positions"].items()}, "filled": []}
        st["exposure"] = want
        return "exposure"
    return None


def fill(st: dict, bars: dict) -> list[dict]:
    """Execute pending orders at the first close on or after the decision date. Sells go first."""
    pend, trades = st["pending"], []
    if not pend:
        return trades
    pos = st["positions"]
    todo = [s for s in {**pend["weights"], **pos} if s not in pend["filled"]]
    due = {s: next(((d, c) for d, c, v in bars.get(s) or [] if d >= pend["decided"] and v > 0), None) for s in todo}
    base = pend.setdefault("nav", st["nav"])     # one NAV for the whole order list, even if fills take days
    orders = []
    for s in todo:
        if due[s]:
            have = pos.get(s, {}).get("shares", 0.0)
            orders.append((pend["weights"].get(s, 0) * base / due[s][1] - have, s))
    for delta, s in sorted(orders):              # negative (sell) first
        day, close = due[s]
        p = pos.get(s, {"us": pend["names"].get(s), "shares": 0.0, "cost": 0.0, "entry": day})
        if delta < 0:
            st["cash"] += -delta * close * (1 - COST_SIDE)
            trades.append({"date": day, "dr": s, "side": "sell", "price": close, "shares": round(-delta, 2),
                           "pnl_pct": round((close * (1 - COST_SIDE) / p["cost"] - 1) * 100, 2)})
        elif delta > 0:
            px = close * (1 + COST_SIDE)
            delta = min(delta, max(st["cash"], 0) / px)
            if delta > 0:
                p["cost"] = round((p["shares"] * p["cost"] + delta * px) / (p["shares"] + delta), 4)
                st["cash"] -= delta * px
                trades.append({"date": day, "dr": s, "side": "buy", "price": close, "shares": round(delta, 2)})
        p["shares"] = p["shares"] + delta
        p["price"], p["price_date"] = close, day
        if p["shares"] * close > 1:
            pos[s] = p
        else:
            pos.pop(s, None)
        pend["filled"].append(s)
    if len(orders) == len(todo):
        st["pending"] = None
    st["trades"] += trades
    return trades


def mark(st: dict, bars: dict):
    for s, p in st["positions"].items():
        if bars.get(s):
            p["price_date"], p["price"], _ = bars[s][-1]
    st["nav"] = round(st["cash"] + sum(p["shares"] * p["price"] for p in st["positions"].values()), 2)
    st["cash"] = round(st["cash"], 2)


def bench_thb() -> float | None:
    """QQQ in baht: the DR holder carries the currency too."""
    out = 1.0
    for sym in ("QQQ", "THB=X"):
        b = yahoo_bars(sym)
        if not b:
            return None
        out *= b[-1][1]
    return out


def main():
    now = datetime.now(BKK)
    today = now.strftime("%Y-%m-%d")
    st = (json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else
          {"inception_date": today, "inception_nav": START_NAV, "nav": START_NAV, "cash": START_NAV,
           "last_rebalance": "", "exposure": 0.0, "positions": {}, "pending": None,
           "bench_start": None, "nav_history": {}, "bench_history": {}, "trades": []})

    need = sorted(set(st["positions"]) | set((st["pending"] or {}).get("weights", {})))
    with ThreadPoolExecutor(8) as ex:
        raw = ex.map(lambda s: yahoo_bars(s + ".BK") or [], need)
        # Today's bar is not a close yet (DRs trade until 02:45), so a daytime re-run must not use it.
        bars = {s: [b for b in rows if b[0] < today] for s, rows in zip(need, raw)}
    no_price = [s for s in need if not bars[s]]
    trades = fill(st, bars)
    mark(st, bars)

    sig = json.loads(SIGNALS.read_text(encoding="utf-8"))
    age = (now.date() - datetime.fromisoformat(sig["date"]).date()).days
    # Old signals must not trade; the month's rebalance then happens on the next good day.
    decided = decide(st, sig, today, now.weekday()) if age <= MAX_SIGNAL_AGE else None

    bench = bench_thb()
    if bench:
        if st["bench_start"] is None and st["positions"]:
            st["bench_start"] = bench
        if st["bench_start"]:
            st["bench_history"][today] = round(bench, 2)
    st["nav_history"][today] = st["nav"]
    st["updated"] = today

    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    os.replace(tmp, STATE)

    if decided:
        p = st["pending"]
        head = "ปรับพอร์ตประจำเดือน" if decided == "rebalance" else "ปรับขนาดพอร์ต"
        tg_send("\n".join([f"[DR] AlphaAbsolute-DR {head} {today}", f"ลงทุน {sum(p['weights'].values()) * 100:.0f}%"
                           f" คำสั่งจะคิดราคาปิดของ DR วันทำการถัดไป", ""]
                          + [f"{p['names'][s]} → {s} {w * 100:.1f}%" for s, w in
                             sorted(p["weights"].items(), key=lambda x: -x[1])]))
    print(f"[AA-DR] NAV {st['nav']:,.0f} THB | {len(st['positions'])} positions | cash {st['cash']:,.0f} | "
          f"fills {len(trades)} | decided {decided} | signal age {age}d")
    if no_price or age > MAX_SIGNAL_AGE:
        sys.exit(f"[AA-DR] no price for {no_price}; signal date {sig['date']}")


if __name__ == "__main__":
    main()
