"""
aa_dr_trader.py -- AlphaAbsolute-DR paper portfolio
====================================================
Same rules as AlphaAbsolute-US (System 4, v4_paper_trader.py), whose signal and sizing functions are
imported, not copied. Signals use the US stock; the portfolio holds its Depositary Receipt on SET, in THB.

  RS       ranked only among the US stocks that have a DR today (CIO, 2026-12-25) and trade >= $10M a day
  Gates    RS >= 80, price > MA200, volume trend, therapeutics block; top 15 by RS, vol-parity weights
  Regime   IWM vs MA200: 100% / 50% invested. Checked at each month's rebalance and after each week

What a DR changes:
  - The DR must trade >= DR_ADTV_MIN a day. Issuer order 80 > 01 > 23 > others (dr_mapper rule) applies
    among those that do.
  - The decision is made in the morning from the US close, before SET opens. Orders therefore wait in
    the state file and fill at the DR's next close, with 0.5% cost a side (DR price steps alone are ~0.5%).
  - No bar with volume = no fill; the order waits.

us_screens_refresh.py has every US price in memory and calls write_signals(). This script then trades.
State: data/paper_trading/dr_state.json. aa_dr_start.py made it once, replaying 1-25 Dec 2026 with this code.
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


def make_signals(px: pd.DataFrame, vol: pd.DataFrame, dr_map: dict, now: datetime) -> dict:
    """px/vol: US daily adjusted close and volume by date string, including SPY and IWM. now: Bangkok time."""
    if sum("traded_thb" in m for m in dr_map.values()) < len(dr_map) / 2:
        raise RuntimeError("[AA-DR] DR map has no traded values (dr_refresh.py has not run) -- no signals written")
    iwm = px["IWM"].dropna()
    bull = iwm > iwm.rolling(200, min_periods=150).mean()
    weeks = pd.to_datetime(iwm.index).isocalendar()
    week_ends = iwm.index[weeks["week"].ne(weeks["week"].shift(-1)).fillna(True).to_numpy(bool)]
    now_week = tuple(now.isocalendar()[:2])
    done = [d for d in week_ends if tuple(datetime.fromisoformat(d).isocalendar()[:2]) < now_week
            or now.weekday() >= 5]

    adtv = (px * vol).tail(63).mean() / 1e6
    liquid = [t for t in px if t in ("SPY", "IWM")
              or (t in dr_map and adtv[t] >= ADTV_MIN and pd.notna(px[t].iloc[-1]))]
    sig = compute_signals({t: (px[t].dropna(), vol[t].dropna()) for t in liquid}, px["SPY"].dropna())
    sig = sig.set_index("ticker")
    vt = 0.75 if bull.iloc[-1] else 0.95
    ok = sig[(sig["rs_pct"] >= RS_THRESH) & (sig["vs_ma200_pct"] >= 0) & (sig["vol_trend"] >= vt)
             & ~sig.index.isin(THERAPEUTICS_STAGE_BLOCK)].sort_values("rs_pct", ascending=False)
    passed, thin = [], []
    for t, r in ok.iterrows():
        dr = tradable_dr(dr_map[t])
        if dr is None:
            thin.append(t)
            continue
        passed.append({"ticker": t, "dr": dr, "dr_traded_thb": dr_map[t]["traded_thb"][dr],
                       "price": round(float(r["close"]), 2), "rs_pct": round(float(r["rs_pct"]), 1),
                       "beta": round(float(r["beta"]), 3), "realized_vol": round(float(r["realized_vol"]), 4)})
    return {"date": px.index[-1], "n_ranked": len(sig), "bull": bool(bull.iloc[-1]),
            "week_end": done[-1], "week_bull": bool(bull[done[-1]]), "passed": passed, "too_thin": thin,
            "rs": {t: round(float(v), 1) for t, v in sig["rs_pct"].items()}}


def write_signals(px: pd.DataFrame, vol: pd.DataFrame, dr_map: dict) -> dict:
    out = make_signals(px, vol, dr_map, datetime.now(BKK))
    SIGNALS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"[AA-DR] {out['date']}: {out['n_ranked']} DR stocks ranked; "
          f"{len(out['passed'])} pass, {len(out['too_thin'])} pass but their DR is too thin")
    return out


# ── Portfolio ────────────────────────────────────────────────────────────────

def rebalance_order(st: dict, sig: dict, today: str) -> dict:
    top = sig["passed"][:TOP_N]
    held = {p["us"]: dr for dr, p in st["positions"].items()}   # keep the DR already held: a swap only costs
    drs = [held.get(r["ticker"], r["dr"]) for r in top]
    w = vp_weights(pd.DataFrame(top), 1.0 if sig["bull"] else 0.5) if top else []
    return {"kind": "rebalance", "decided": today, "filled": [],
            "weights": {dr: round(float(x), 5) for dr, x in zip(drs, w)},
            "names": {dr: r["ticker"] for dr, r in zip(drs, top)}}


def decide(st: dict, sig: dict, today: str, weekday: int) -> str | None:
    """Set st['pending'] when a rebalance or an exposure change is due. Returns what was decided."""
    anchor = st["last_rebalance"] or st["inception_date"]
    if weekday < 5 and anchor[:7] < today[:7]:
        st["pending"] = rebalance_order(st, sig, today)
        st["last_rebalance"] = today
        st["exposure"] = 1.0 if sig["bull"] else 0.5
        return "rebalance"
    want = 1.0 if sig["week_bull"] else 0.5
    if st["exposure"] and sig["week_end"] >= st["last_rebalance"] and want != st["exposure"]:
        # An unfinished order list is replaced, not waited for: one DR that never trades must not
        # keep the portfolio fully invested.
        old = st["pending"]
        weights = (old["weights"] if old else
                   {s: p["shares"] * p["price"] / st["nav"] for s, p in st["positions"].items()})
        k = want / st["exposure"]
        k = min(k, 1 / (sum(weights.values()) or 1))
        st["pending"] = {"kind": "exposure", "decided": today, "filled": [],
                         "weights": {s: round(w * k, 5) for s, w in weights.items()},
                         "names": old["names"] if old else {s: p["us"] for s, p in st["positions"].items()}}
        st["exposure"] = want
        return "exposure"
    return None


def adjust_splits(st: dict, bars: dict):
    """Yahoo restates past closes after a split; shares and cost must follow."""
    for s, p in st["positions"].items():
        now = next((c for d, c, _ in bars.get(s) or [] if d == p["price_date"]), None)
        if now and not 0.8 < p["price"] / now < 1.25:
            k = p["price"] / now
            print(f"[AA-DR] {s}: price restated {p['price']} -> {now}, shares x{k:.4f}")
            p["shares"], p["cost"], p["price"] = p["shares"] * k, p["cost"] / k, now


def fill(st: dict, bars: dict) -> list[dict]:
    """Execute pending orders at the first close on or after the decision date.

    Sells go first. While a sell still waits for a bar, a buy that cash cannot cover waits too, and then
    fills no earlier than the sale that paid for it.
    """
    pend, trades = st["pending"], []
    if not pend:
        return trades
    pos = st["positions"]
    base = pend.setdefault("nav", st["nav"])     # one NAV for the whole order list, even if fills take days

    def first_close(s, since):
        return next(((d, c) for d, c, v in bars.get(s) or [] if d >= since and v > 0), None)

    def trade(s, day, close, delta):
        p = pos.get(s, {"us": pend["names"].get(s), "shares": 0.0, "cost": 0.0, "entry": day})
        if delta < 0:
            st["cash"] += -delta * close * (1 - COST_SIDE)
            trades.append({"date": day, "dr": s, "side": "sell", "price": close, "shares": round(-delta, 2),
                           "pnl_pct": round((close * (1 - COST_SIDE) / p["cost"] - 1) * 100, 2)})
        elif delta > 0:
            px = close * (1 + COST_SIDE)
            p["cost"] = round((p["shares"] * p["cost"] + delta * px) / (p["shares"] + delta), 4)
            st["cash"] -= delta * px
            trades.append({"date": day, "dr": s, "side": "buy", "price": close, "shares": round(delta, 2)})
        p["shares"] += delta
        p["price"], p["price_date"] = close, day
        pos[s] = p
        if p["shares"] * close <= 1:
            del pos[s]
        pend["filled"].append(s)

    todo = [s for s in {**pend["weights"], **pos} if s not in pend["filled"]]
    waiting_sell, buys = False, []
    for s in todo:
        due, target = first_close(s, pend["decided"]), pend["weights"].get(s, 0) * base
        have = pos[s]["shares"] if s in pos else 0.0
        if have * (due[1] if due else pos[s]["price"] if have else 0) <= target:
            buys.append((target, s))
        elif due:
            trade(s, *due, target / due[1] - have)
            pend["paid_from"] = max(pend.get("paid_from", ""), due[0])
        else:
            waiting_sell = True
    waiting_buy = False
    for target, s in sorted(buys):
        due = first_close(s, max(pend["decided"], pend.get("paid_from", "")))
        if due:
            delta = max(target / due[1] - (pos[s]["shares"] if s in pos else 0.0), 0.0)
            affordable = max(st["cash"], 0) / (due[1] * (1 + COST_SIDE))
            if delta <= affordable or not waiting_sell:
                trade(s, *due, min(delta, affordable))
                continue
        waiting_buy = True
    if not waiting_sell and not waiting_buy:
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


def new_state(inception: str) -> dict:
    return {"inception_date": inception, "inception_nav": START_NAV, "nav": START_NAV, "cash": START_NAV,
            "last_rebalance": "", "exposure": 0.0, "positions": {}, "pending": None,
            "bench_start": None, "nav_history": {}, "bench_history": {}, "trades": []}


def run_day(st: dict, sig: dict, bars: dict, today: str, bench: float | None) -> tuple[str | None, list[dict]]:
    """One morning: fill waiting orders, mark to market, then decide. bars must end before today."""
    adjust_splits(st, bars)
    trades = fill(st, bars)
    mark(st, bars)
    day = datetime.fromisoformat(today)
    age = (day - datetime.fromisoformat(sig["date"])).days
    # Old signals must not trade; the month's rebalance then happens on the next good day.
    decided = decide(st, sig, today, day.weekday()) if age <= MAX_SIGNAL_AGE else None
    if bench:
        if st["bench_start"] is None and st["positions"]:
            st["bench_start"] = bench
        if st["bench_start"]:
            st["bench_history"][today] = round(bench, 2)
    st["nav_history"][today] = st["nav"]
    st["updated"] = today
    return decided, trades


def main():
    now = datetime.now(BKK)
    today = now.strftime("%Y-%m-%d")
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else new_state(today)

    need = sorted(set(st["positions"]) | set((st["pending"] or {}).get("weights", {})))
    with ThreadPoolExecutor(8) as ex:
        raw = ex.map(lambda s: yahoo_bars(s + ".BK") or [], need)
        # Today's bar is not a close yet (DRs trade until 02:45), so a daytime re-run must not use it.
        bars = {s: [b for b in rows if b[0] < today] for s, rows in zip(need, raw)}
    no_price = [s for s in need if not bars[s]]
    sig = json.loads(SIGNALS.read_text(encoding="utf-8"))
    age = (now.date() - datetime.fromisoformat(sig["date"]).date()).days
    decided, trades = run_day(st, sig, bars, today, bench_thb())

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
