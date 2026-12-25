"""AA-US universe, checked every week: S&P 500 members + US-listed stocks worth >= $5B today.

Same rule as the original list of 2026-08-31 (scripts/backtest/aa_us/universe_tickers.json).
Writes data/universe/aa_us/YYYY-MM-DD.json and never rewrites an old file, so the files are also a
true record of what could be bought at the time. v4_paper_trader.py reads the newest one.
Any failed check raises: the trader then keeps the last good list.

Usage: python scripts/pre_compute/aa_us_universe.py [--force]
"""
import csv
import io
import json
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
MAX_AGE = 7      # days; a new month also rebuilds, because the trader rebalances on its first weekday
OUT_DIR = ROOT / "data/universe/aa_us"
SEED = ROOT / "scripts/backtest/aa_us/universe_tickers.json"
MIN_CAP = 5e9
RAW = "https://raw.githubusercontent.com/"
SP500 = RAW + "datasets/s-and-p-500-companies/main/data/constituents.csv"
CAPS = RAW + "rreichel3/US-Stock-Symbols/main/{0}/{0}_full_tickers.json"
BENCH = {"SPY", "QQQ", "IWM"}
# Notes, preferreds, funds: the exchange list prints the parent company's market cap for them.
NOT_STOCK = re.compile(r"preferred|preference|warrant|\bnotes?\b|debenture|subordinated|\bbonds?\b|\brights?$|%"
                       r"|\bzones\b|\bstrats\b|tangible equity|\betf\b", re.I)


def get(url: str) -> requests.Response:
    for i in range(3):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == 2:
                raise
            time.sleep(3)


def last_bar(ticker: str) -> tuple[float, datetime] | None:
    """Last price and its date from Yahoo; None when Yahoo has no such ticker."""
    try:
        m = get(f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d").json()["chart"]["result"][0]["meta"]
        return float(m["regularMarketPrice"]), datetime.fromtimestamp(m["regularMarketTime"], timezone.utc)
    except requests.HTTPError as e:
        if e.response.status_code == 404:
            return None
        raise
    except (KeyError, IndexError, TypeError):
        return None


def build(prev: set[str]) -> dict:
    sp = {r["Symbol"].strip().replace(".", "-") for r in csv.DictReader(io.StringIO(get(SP500).text))}
    if not 490 <= len(sp) <= 515:
        raise RuntimeError(f"S&P 500 list has {len(sp)} names")

    cap, price, name = {}, {}, {}
    for ex in ("nasdaq", "nyse", "amex"):
        for r in get(CAPS.format(ex)).json():
            t = r["symbol"].strip()
            try:
                c, p = float(r["marketCap"] or 0), float(r["lastsale"].strip("$").replace(",", ""))
            except (ValueError, AttributeError):
                continue
            if c > 0 and p > 0 and re.fullmatch(r"[A-Z]{1,5}", t):
                cap[t], price[t], name[t] = c, p, r["name"]

    # Is the market-cap file recent? Compare its prices with Yahoo on the 25 largest S&P names.
    big25 = sorted(sp & set(cap), key=cap.get, reverse=True)[:25]
    off = [abs(b[0] / price[t] - 1) for t in big25 if (b := last_bar(t))]
    if len(off) < 20 or statistics.median(off) > 0.15:
        raise RuntimeError(f"market-cap file looks old: {len(off)} prices, median gap {statistics.median(off or [9]):.0%}")

    # The file lags by some days: near the line, move the cap to the latest price (a split shows as a big jump).
    near = [t for t, c in cap.items() if 0.4 * MIN_CAP < c < 2.5 * MIN_CAP]
    with ThreadPoolExecutor(12) as ex:
        for t, b in zip(near, ex.map(last_bar, near)):
            if b and 0.5 < b[0] / price[t] < 2:
                cap[t] *= b[0] / price[t]

    # A name already on the list stays a stock whatever its label says (ITUB is a "preferred" ADR).
    big = {t for t, c in cap.items() if c >= MIN_CAP and (t in prev or not NOT_STOCK.search(name[t]))}
    # The file has gaps (ET, ROKU). A gap is not a small company: keep the name while it still trades.
    fresh = datetime.now(timezone.utc) - timedelta(days=7)
    kept = {t for t in prev - set(cap) - sp - BENCH if (b := last_bar(t)) and b[1] > fresh}
    tickers = (sp | big | kept) - BENCH

    old = prev - BENCH
    if not 1000 <= len(tickers) <= 2000 or len(old & tickers) < 0.80 * len(old):
        raise RuntimeError(f"new list has {len(tickers)} names and keeps {len(old & tickers)} of {len(old)}")
    return {"rule": "S&P 500 members + US-listed stocks with market cap >= $5B on the build date",
            "price_gap_median": round(statistics.median(off), 4), "total": len(tickers), "sp500": len(sp),
            "kept_without_cap": sorted(kept), "added": sorted(tickers - old), "removed": sorted(old - tickers),
            "tickers": sorted(tickers)}


def main():
    today = datetime.now(timezone(timedelta(hours=7))).date()      # Bangkok, as in the trader
    out = OUT_DIR / f"{today}.json"
    past = sorted(OUT_DIR.glob("20??-??-??.json"))
    if past and "--force" not in sys.argv:
        last = date.fromisoformat(past[-1].stem)
        if (today - last).days < MAX_AGE and (last.year, last.month) == (today.year, today.month):
            print(f"[AA-US universe] {past[-1].name} is recent enough")
            return
    past = [p for p in past if p.name < out.name]
    prev = set(json.loads((past[-1] if past else SEED).read_text(encoding="utf-8"))["tickers"])
    d = {"built": str(today), "previous": past[-1].stem if past else "2026-08-31 list", **build(prev)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, indent=1), encoding="utf-8")
    print(f"[AA-US universe] {out.name}: {d['total']} names | +{len(d['added'])} -{len(d['removed'])} vs {d['previous']} "
          f"| kept without a market cap {len(d['kept_without_cap'])} | price gap {d['price_gap_median']:.1%}")


if __name__ == "__main__":
    main()
