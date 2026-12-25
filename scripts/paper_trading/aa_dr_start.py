"""
aa_dr_start.py -- start AA-DR on 1 December 2026 (CIO, 2026-12-25). Run once; not part of any workflow.

Replays every morning from START to today with aa_dr_trader.run_day(), the code that trades live. Each
morning sees only US closes and DR closes from before that day. One thing is not from that day: the list of
DRs is today's list. The state records the last replayed day in "rebuilt_until".

Needs a fresh dr_map.json (dr_refresh.py --force). Usage: python scripts/paper_trading/aa_dr_start.py
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/research"))
from scripts.ci.us_screens_refresh import fetch
from scripts.paper_trading.aa_dr_trader import BKK, DR_MAP, STATE, make_signals, new_state, run_day
from scripts.research.dr.dr_refresh import yahoo_bars

START = date(2026, 12, 1)


def main():
    if STATE.exists():
        sys.exit(f"{STATE.name} exists -- AA-DR has already started")
    dr_map = json.loads(DR_MAP.read_text(encoding="utf-8"))["map"]
    symbols = sorted(set(dr_map) | {"SPY", "IWM"})
    drs = sorted({s for m in dr_map.values() for s in m.get("traded_thb", {})})
    with ThreadPoolExecutor(12) as ex:
        us = {t: b for t, b in zip(symbols, ex.map(fetch, symbols)) if b is not None}
        dr_bars = {s: b or [] for s, b in zip(drs, ex.map(lambda s: yahoo_bars(s + ".BK"), drs))}
    print(f"US prices {len(us)}/{len(symbols)} | DR prices {sum(map(bool, dr_bars.values()))}/{len(drs)}")
    cal = us["SPY"]["c"].dropna().index
    px = pd.DataFrame({t: b["c"] for t, b in us.items()}).reindex(cal)
    vol = pd.DataFrame({t: b["v"] for t, b in us.items()}).reindex(cal)
    qqq, thb = dict((d, c) for d, c, _ in yahoo_bars("QQQ")), dict((d, c) for d, c, _ in yahoo_bars("THB=X"))

    st = new_state(str(START - timedelta(days=1)))      # so the first morning is a new month
    day, end = START, datetime.now(BKK).date()
    while day <= end:
        d = str(day)
        bars = {s: [b for b in rows if b[0] < d] for s, rows in dr_bars.items()}
        for m in dr_map.values():
            for s in m.get("traded_thb", {}):
                last = bars[s][-20:]
                m["traded_thb"][s] = round(sum(c * v for _, c, v in last) / len(last)) if last else 0
        known = [x for x in cal if x < d]
        sig = make_signals(px.loc[known], vol.loc[known], dr_map, datetime(day.year, day.month, day.day, 7, tzinfo=BKK))
        bench = qqq[max(x for x in qqq if x < d)] * thb[max(x for x in thb if x < d)]
        decided, trades = run_day(st, sig, bars, d, bench)
        if decided or trades:
            print(d, "| US close", sig["date"], "| ranked", sig["n_ranked"], "| pass", len(sig["passed"]),
                  "| IWM", "above" if sig["bull"] else "below", "MA200 | decided", decided, "|",
                  [(t["dr"], t["side"], t["date"], t["price"]) for t in trades])
        day += timedelta(days=1)

    st["inception_date"], st["rebuilt_until"] = str(START), str(end)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    print(f"NAV {st['nav']:,.0f} | cash {st['cash']:,.0f} | pending {st['pending'] and list(st['pending']['weights'])}")
    for s, p in sorted(st["positions"].items(), key=lambda x: -x[1]["shares"] * x[1]["price"]):
        print(f"{s:11s} {p['us']:6s} {p['shares'] * p['price'] / st['nav'] * 100:5.1f}% {(p['price'] / p['cost'] - 1) * 100:+6.1f}%")
    print("NAV by day", st["nav_history"])
    print("QQQ in baht", round((list(st["bench_history"].values())[-1] / st["bench_start"] - 1) * 100, 2))


if __name__ == "__main__":
    main()
