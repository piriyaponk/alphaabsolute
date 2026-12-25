"""
thai_sector_map.py -- official SET sector label for every stock in thai_ohlcv.db
===============================================================================
thai_ohlcv.db has no sector column. The labels go in data/research/thai_sector_map.json and not in the
DB, which is an 84 MB binary written by several workflows.

Source: set.or.th stock list. mai stocks have an industry group but no sector there, so they are
labelled "mai-<industry>" and are never mixed into a SET sector.
Renamed stocks are found through SET's oldSymbols. Stocks with no bar on the last session (delisted,
renamed, suspended) are listed apart, so the coverage figure is about stocks that still trade.
On a failed download the committed map stays as it is and the script exits 1.
"""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/research/thai_pulse"))
sys.path.insert(0, str(ROOT / "scripts/research"))
from entry_screen_db import latest_session_date
from update_index_membership import _make_set_session

DB  = ROOT / "data/research/thai_ohlcv.db"
OUT = ROOT / "data/research/thai_sector_map.json"
NOT_STOCKS = {"^SET.BK", "TDEX.BK"}   # index and index ETF


def label(row: dict) -> str | None:
    if row.get("sector"):
        return row["sector"]
    if row.get("industry"):
        return f"{row['market']}-{row['industry']}"
    return None


def main():
    r = _make_set_session().get("https://www.set.or.th/api/set/stock/list", timeout=30, verify=False)
    r.raise_for_status()
    stocks = [s for s in r.json()["securitySymbols"] if s.get("securityType") == "S"]
    listed = {old: s for s in stocks for old in (s.get("oldSymbols") or [])}
    listed.update({s["symbol"]: s for s in stocks})   # a current symbol wins over an old one
    if len(listed) < 500:
        sys.exit(f"[sector] only {len(listed)} listed stocks returned -- keeping the old map")

    con = sqlite3.connect(DB)
    last = dict(con.execute("SELECT ticker, MAX(date) FROM thai_ohlcv GROUP BY ticker ORDER BY ticker"))
    con.close()
    session = latest_session_date(DB)
    trading = [t for t, d in last.items() if d >= session and t not in NOT_STOCKS]
    inactive = [t for t, d in last.items() if d < session and t not in NOT_STOCKS]
    sectors = {t: label(listed.get(t.removesuffix(".BK"), {})) for t in trading + inactive}
    unlabelled = [t for t in trading if not sectors[t]]
    OUT.write_text(json.dumps(
        {"fetched": str(date.today()), "source": "set.or.th", "n_stocks": len(trading),
         "n_labelled": len(trading) - len(unlabelled), "unlabelled": unlabelled,
         "no_recent_price": inactive,
         "sectors": {t: s for t, s in sectors.items() if s}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[sector] {len(trading) - len(unlabelled)}/{len(trading)} trading stocks labelled; "
          f"none for: {unlabelled}; no recent price: {inactive}")


if __name__ == "__main__":
    main()
