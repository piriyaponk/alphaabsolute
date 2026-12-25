"""
dr_refresh.py -- SET Depositary Receipts whose underlying is a US-listed stock

Source: set.or.th DR list (works from GitHub Actions; settrade.com answers 403 there).
SET's own underlying code is not always the US ticker (MICRON = MU, APPL = AppLovin) and can equal the
US ticker of another listing (BABA there is the Hong Kong share), so the US ticker is read from the
name SET prints, "MICRON TECHNOLOGY, INC. (MU)", and only US-listed common stocks are kept.

val = average THB traded per day over the DR's last 20 sessions (Yahoo). SET's own figure covers one day only.

daily.yml runs this every morning with --force; on the PC run() skips while the map is fresh, so the two
do not both rewrite the file. A failed download exits 1 and leaves the old map; the morning message
then reports its age.

Output: data/research/dr/dr_universe.json + dr_map.json
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/research/thai_pulse"))
from scripts.research.dr.dr_mapper import MAP_PATH, build_from_json
from update_index_membership import _make_set_session

LIST_URL   = "https://www.set.or.th/api/set/dr/list?lang=en&page=1&pageSize=2000"
US_EXCH    = re.compile(r"the nasdaq|new york")   # "Nasdaq Copenhagen" (Novo Nordisk B) is not a US listing
BKK        = timezone(timedelta(hours=7))
FRESH_DAYS = 25
MIN_ROWS   = 200     # 2026-12-25: about 330 DRs on US stocks


def us_rows(listed: list[dict]) -> list[dict]:
    """DR rows whose underlying is a US-listed common stock, keyed by the US ticker."""
    rows = []
    for x in listed:
        if (not US_EXCH.search((x.get("underlyingExchange") or "").lower())
                or x.get("underlyingClassName") != "Foreign Common Stock"):
            continue
        m = re.search(r"\(([^()]+)\)\s*$", x.get("underlyingName") or "")
        if not m:
            print(f"[DR] no US ticker in {x['symbol']}: {x.get('underlyingName')}")
            continue
        rows.append({"s": x["symbol"], "u": m.group(1).strip().upper(), "issuer": x.get("issuer", ""),
                     "ratio": x.get("conversionRatio"), "listed": (x.get("firstTradeDate") or "")[:10]})
    return rows


def yahoo_bars(symbol: str) -> list[tuple[str, float, float]] | None:
    """[(date, close, volume)] of one Yahoo symbol, last 3 months, oldest first. None if Yahoo has nothing."""
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=3mo"
    for _ in range(2):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            d = r.json()["chart"]["result"][0]
            q = d["indicators"]["quote"][0]
            return [(datetime.fromtimestamp(t, BKK).strftime("%Y-%m-%d"), c, v or 0)
                    for t, c, v in zip(d["timestamp"], q["close"], q["volume"]) if c]
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
            continue
    return None


def run(force: bool = False) -> dict:
    if not force and MAP_PATH.exists():
        built = json.loads(MAP_PATH.read_text(encoding="utf-8")).get("built_at", "")[:10]
        age = (datetime.now() - datetime.fromisoformat(built)).days if built else 9999
        if age < FRESH_DAYS:
            print(f"[DR] map is {age} days old -- skipped")
            return {"status": "skipped", "age_days": age}

    r = _make_set_session().get(LIST_URL, timeout=30, verify=False)
    r.raise_for_status()
    listed = r.json()["data"]
    rows = us_rows(listed)
    if len(rows) < MIN_ROWS:
        raise RuntimeError(f"[DR] only {len(rows)} US-stock DRs of {len(listed)} returned -- keeping the old map")
    with ThreadPoolExecutor(12) as ex:
        bars = list(ex.map(lambda x: yahoo_bars(x["s"] + ".BK"), rows))
    priced = sum(b is not None for b in bars)
    if priced < 0.8 * len(rows):
        raise RuntimeError(f"[DR] prices for only {priced}/{len(rows)} DRs -- keeping the old map")
    old = json.loads(MAP_PATH.read_text(encoding="utf-8"))["map"] if MAP_PATH.exists() else {}
    known = {s: v for m in old.values() for s, v in m.get("traded_thb", {}).items()}
    for x, b in zip(rows, bars):
        last = (b or [])[-20:]
        # A failed download is not "no trading": keep yesterday's figure.
        x["val"] = round(sum(c * v for _, c, v in last) / len(last)) if last else known.get(x["s"], 0)
    build_from_json(rows)
    print(f"[DR] {len(listed)} DRs listed, {len(rows)} on US stocks, {len({x['u'] for x in rows})} stocks")
    return {"status": "refreshed", "rows": len(rows)}


if __name__ == "__main__":
    print(run(force="--force" in sys.argv))
