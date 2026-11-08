"""
Thai Consensus Scraper — SET100 analyst consensus from Settrade.com HTML scrape.
Callers: pre_market_runner.py (layer 3-Research, daily Mon-Fri, after thai_eri step)
Schema reads:
  data/research/thai_pulse/th_index_membership.json — SET100 ticker list
  data/research/thai_ohlcv.db — last close price (for implied TP calculation)
Schema writes:
  data/research/thai_eri.db        — broker_forecasts table
  data/research/thai_consensus_latest.json — daily snapshot
Data source:
  Settrade.com /th/equities/quote/{ticker}/analyst-consensus
  Extracts literal values from minified React JS bundle — no API key needed.
  Available: totalCoverage, recommendType, targetPricePercentChange,
             targetPriceChange, currentYearEps (FY1), nextYearEps (FY2).
  Rate: 2s/req (polite).
User instruction: "ก็ไปเอาจาก broker อื่น" (CIO 2026-11-08)
"""

import json
import re
import sqlite3
import time
from datetime import date
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

MEMBER_PATH = Path("data/research/thai_pulse/th_index_membership.json")
OHLCV_DB    = Path("data/research/thai_ohlcv.db")
ERI_DB      = Path("data/research/thai_eri.db")
OUTPUT_PATH = Path("data/research/thai_consensus_latest.json")

BASE_URL  = "https://www.settrade.com"
REQ_DELAY = 2.0
MAX_RETRY = 2


# ── Session ───────────────────────────────────────────────────────────────────

def _session() -> requests.Session:
    s = requests.Session()
    s.verify = False
    s.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "th,en;q=0.9",
        "Referer": "https://www.settrade.com/",
    })
    return s


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_set100() -> list[str]:
    d = json.loads(MEMBER_PATH.read_text(encoding="utf-8"))
    return [t.replace(".BK", "") for t in d.get("SET100", [])]


def _last_prices(tickers: list[str]) -> dict[str, float]:
    """Latest close price per ticker from thai_ohlcv.db."""
    if not OHLCV_DB.exists():
        return {}
    tickers_bk   = [f"{t}.BK" for t in tickers]
    placeholders = ",".join("?" * len(tickers_bk))
    conn = sqlite3.connect(OHLCV_DB)
    cur  = conn.cursor()
    cur.execute(
        f"SELECT ticker, close FROM thai_ohlcv "
        f"WHERE ticker IN ({placeholders}) AND close IS NOT NULL "
        f"AND date = (SELECT MAX(date) FROM thai_ohlcv WHERE ticker=thai_ohlcv.ticker)",
        tickers_bk,
    )
    rows = cur.fetchall()
    conn.close()
    return {r[0].replace(".BK", ""): float(r[1]) for r in rows}


def _fetch_page(ticker: str, s: requests.Session) -> str | None:
    url = f"{BASE_URL}/th/equities/quote/{ticker}/analyst-consensus"
    for attempt in range(MAX_RETRY + 1):
        try:
            r = s.get(url, timeout=20)
            if r.status_code == 200 and len(r.text) > 1000:
                return r.text
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            return None
        except Exception as e:
            if attempt < MAX_RETRY:
                time.sleep(3)
                continue
            print(f"[consensus] {ticker}: {e}")
            return None
    return None


def _parse_html(ticker: str, html: str, last_price: float | None, today_str: str) -> dict | None:
    """
    Extract consensus literals from Settrade's minified React bundle.
    Fields available as JS object literals (not short variable assignments):
      totalCoverage, recommendType, targetPricePercentChange,
      targetPriceChange, currentYearEps, nextYearEps.
    """
    m_cov = re.search(r"totalCoverage:(\d+)", html)
    m_rec = re.search(r'recommendType:"([^"]+)"', html)
    if not m_rec:
        return None   # consensus direction is mandatory; coverage count is optional

    analyst_count = int(m_cov.group(1)) if m_cov else 0
    consensus     = m_rec.group(1).upper()   # "buy" → "BUY"

    m_tp_pct = re.search(r"targetPricePercentChange:([\d.]+)", html)
    m_tp_chg = re.search(r"targetPriceChange:([\d.]+)", html)
    tp_pct  = float(m_tp_pct.group(1)) if m_tp_pct else None
    tp_chg  = float(m_tp_chg.group(1)) if m_tp_chg else None

    # Implied TP: current price + absolute change is more reliable than %
    implied_tp = None
    if last_price and tp_chg:
        implied_tp = round(last_price + tp_chg, 2)
    elif last_price and tp_pct:
        implied_tp = round(last_price * (1 + tp_pct / 100), 2)

    m_fy1 = re.search(r"currentYearEps:([\d.]+)", html)
    m_fy2 = re.search(r"nextYearEps:([\d.]+)", html)
    eps_fy1 = float(m_fy1.group(1)) if m_fy1 else None
    eps_fy2 = float(m_fy2.group(1)) if m_fy2 else None

    return {
        "ticker":        ticker,
        "fetch_date":    today_str,
        "consensus":     consensus,
        "analyst_count": analyst_count,
        "tp_pct_upside": tp_pct,
        "implied_tp":    implied_tp,
        "last_price":    last_price,
        "eps_fy1":       eps_fy1,
        "eps_fy2":       eps_fy2,
    }


def _write_db(rows: list[dict], today_str: str) -> None:
    if not ERI_DB.exists():
        print("[consensus] thai_eri.db not found — run thai_eri first")
        return
    conn = sqlite3.connect(ERI_DB)
    # Check if notes column exists, add if missing
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(broker_forecasts)")
    cols = {row[1] for row in cur.fetchall()}
    if "notes" not in cols:
        conn.execute("ALTER TABLE broker_forecasts ADD COLUMN notes TEXT")
        conn.commit()
    for r in rows:
        notes = json.dumps({
            "tp_pct_upside": r["tp_pct_upside"],
            "implied_tp":    r["implied_tp"],
            "eps_fy1":       r["eps_fy1"],
            "eps_fy2":       r["eps_fy2"],
        })
        conn.execute("""
            INSERT OR REPLACE INTO broker_forecasts
            (ticker, source, fetch_date, rating, target_price, analyst, broker, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            r["ticker"],
            "settrade_consensus",
            today_str,
            r["consensus"],
            r["implied_tp"],
            str(r["analyst_count"]),
            "settrade",
            notes,
        ))
    conn.commit()
    conn.close()


# ── Main ──────────────────────────────────────────────────────────────────────

def run() -> dict:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    tickers   = _load_set100()
    today_str = date.today().isoformat()
    s         = _session()
    prices    = _last_prices(tickers)

    results: list[dict] = []
    covered = skipped = 0

    print(f"[consensus] Scraping Settrade consensus for {len(tickers)} SET100 tickers...")

    for i, ticker in enumerate(tickers):
        html = _fetch_page(ticker, s)
        if html:
            parsed = _parse_html(ticker, html, prices.get(ticker), today_str)
            if parsed:
                results.append(parsed)
                covered += 1
            else:
                skipped += 1
        else:
            skipped += 1

        if (i + 1) % 10 == 0:
            print(f"[consensus] {i+1}/{len(tickers)} | covered={covered}")

        time.sleep(REQ_DELAY)

    _write_db(results, today_str)

    buy_list  = [r["ticker"] for r in results if r["consensus"] == "BUY"]
    hold_list = [r["ticker"] for r in results if r["consensus"] == "HOLD"]
    sell_list = [r["ticker"] for r in results if r["consensus"] == "SELL"]

    output = {
        "date":         today_str,
        "total_set100": len(tickers),
        "covered":      covered,
        "skipped":      skipped,
        "coverage_pct": round(covered / max(len(tickers), 1) * 100, 1),
        "tickers": sorted(
            [
                {
                    "ticker":        r["ticker"],
                    "consensus":     r["consensus"],
                    "analyst_count": r["analyst_count"],
                    "tp_pct_upside": r["tp_pct_upside"],
                    "implied_tp":    r["implied_tp"],
                    "last_price":    r["last_price"],
                    "eps_fy1":       r["eps_fy1"],
                    "eps_fy2":       r["eps_fy2"],
                }
                for r in results
            ],
            key=lambda x: x["ticker"],
        ),
        "summary": {
            "buy_majority":  buy_list,
            "hold_majority": hold_list,
            "sell_majority": sell_list,
        },
    }

    OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[consensus] Covered {covered}/{len(tickers)} ({output['coverage_pct']}%) | "
        f"BUY={len(buy_list)} HOLD={len(hold_list)} SELL={len(sell_list)}"
    )
    print(f"[consensus] Written: {OUTPUT_PATH}")
    return {
        "status":       "ok",
        "covered":      covered,
        "skipped":      skipped,
        "coverage_pct": output["coverage_pct"],
    }


if __name__ == "__main__":
    result = run()
    print("[consensus] Done:", result)
