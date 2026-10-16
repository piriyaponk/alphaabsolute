"""
fundamentals_fetch.py -- Weekly incremental fundamentals refresh
=================================================================
Runs every Sunday (day_filter=[6]).
Reads RS >= 70th pct tickers from data/rs_universe/latest.json.
Refreshes any ticker whose fundamentals cache is >7 days old.
Adds capex_ttm column to fundamentals table if missing (idempotent).
"""
import sys
import json
import sqlite3
import time
from datetime import datetime, date, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH  = BASE_DIR / "data" / "ohlcv.db"

sys.path.insert(0, str(BASE_DIR))


def _ensure_capex_column(conn: sqlite3.Connection) -> None:
    """Idempotent migration: add capex_ttm column to fundamentals table."""
    try:
        conn.execute("ALTER TABLE fundamentals ADD COLUMN capex_ttm REAL")
        conn.commit()
        print("  [fund_fetch] Migration: added capex_ttm column")
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e):
            raise


def _get_stale_tickers(conn: sqlite3.Connection, candidates: list[str], max_age_days: int = 7) -> list[str]:
    """Return tickers from candidates whose cache is older than max_age_days."""
    cutoff = (date.today() - timedelta(days=max_age_days)).isoformat()
    result = []
    for tkr in candidates:
        row = conn.execute(
            "SELECT fetched_at FROM fundamentals WHERE ticker = ? ORDER BY period_date DESC LIMIT 1",
            (tkr,)
        ).fetchone()
        if row is None or (row[0] or "")[:10] < cutoff:
            result.append(tkr)
    return result


def _load_rs70_tickers() -> list[str]:
    """Load tickers with RS >= 70th percentile from latest.json."""
    latest_f = BASE_DIR / "data" / "rs_universe" / "latest.json"
    if not latest_f.exists():
        return []
    try:
        data = json.loads(latest_f.read_text(encoding="utf-8"))
        tickers = []
        for entry in data.get("stocks", []):
            rs_3m = entry.get("rs_3m_pct") or entry.get("rs_composite_pct") or 0
            if rs_3m >= 70:
                tickers.append(entry["ticker"])
        return tickers
    except Exception:
        return []


def run() -> None:
    from scripts.utils.data_engine import get_fundamentals

    if not DB_PATH.exists():
        print(f"  [fund_fetch] ohlcv.db not found -- skipping")
        return

    conn = sqlite3.connect(str(DB_PATH))
    _ensure_capex_column(conn)

    candidates = _load_rs70_tickers()
    if not candidates:
        print("  [fund_fetch] No RS>=70 tickers found in latest.json -- skipping")
        conn.close()
        return

    stale = _get_stale_tickers(conn, candidates)
    conn.close()

    total_candidates = len(candidates)
    total_stale      = len(stale)
    print(f"  [fund_fetch] RS>=70 tickers: {total_candidates} | need refresh: {total_stale}")

    if not stale:
        print("  [fund_fetch] All caches fresh -- nothing to do")
        return

    ok = 0; skipped = 0; failed = 0
    for i, tkr in enumerate(stale, 1):
        if i % 10 == 0:
            print(f"  [fund_fetch] Progress: {i}/{total_stale} | ok={ok} skipped={skipped} failed={failed}")
        try:
            result = get_fundamentals(tkr)
            if result and result.get("eps_history"):
                ok += 1
            else:
                skipped += 1
        except Exception as e:
            failed += 1
            if i <= 3:
                print(f"  [fund_fetch] {tkr}: {e}")
        time.sleep(0.1)

    print(f"  [fund_fetch] Done: ok={ok} skipped={skipped} failed={failed} / stale={total_stale}")


if __name__ == "__main__":
    run()