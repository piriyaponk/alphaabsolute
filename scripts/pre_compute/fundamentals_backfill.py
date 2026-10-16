"""
fundamentals_backfill.py -- One-time EDGAR fundamentals backfill
=================================================================
Fetches EDGAR fundamentals for all benchmark tickers.
Run ONCE manually after pipeline setup:
  python -X utf8 scripts/pre_compute/fundamentals_backfill.py

DO NOT add to runner. This is a one-time operation.
"""
import sys
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH  = BASE_DIR / "data" / "ohlcv.db"

sys.path.insert(0, str(BASE_DIR))


def _ensure_capex_column(conn):
    """Idempotent migration: add capex_ttm column to fundamentals table."""
    try:
        conn.execute("ALTER TABLE fundamentals ADD COLUMN capex_ttm REAL")
        conn.commit()
        print("  [backfill] Added capex_ttm column to fundamentals")
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e): raise


def run():
    from scripts.utils.data_engine import get_fundamentals

    # Try benchmark_tickers.json first, fall back to ohlcv ticker list
    bench_f = BASE_DIR / "data" / "rs_universe" / "benchmark_tickers.json"
    if bench_f.exists():
        try:
            data    = json.loads(bench_f.read_text(encoding="utf-8"))
            tickers = data.get("tickers", [])
        except Exception:
            tickers = []
    else:
        tickers = []

    if not tickers and DB_PATH.exists():
        conn2 = sqlite3.connect(str(DB_PATH))
        rows2 = conn2.execute("SELECT DISTINCT ticker FROM ohlcv").fetchall()
        conn2.close()
        tickers = [r[0] for r in rows2]

    if not tickers:
        print("  [backfill] No tickers found -- exiting")
        return

    if not DB_PATH.exists():
        print(f"  [backfill] ohlcv.db not found at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    _ensure_capex_column(conn)
    conn.close()

    total = len(tickers)
    print(f"  [backfill] Fetching fundamentals for {total} tickers...")

    ok = 0; skipped = 0; failed = 0
    for i, tkr in enumerate(tickers, 1):
        if i % 50 == 0:
            print(f"  [backfill] Progress: {i}/{total} | ok={ok} skipped={skipped} failed={failed}")
        try:
            result = get_fundamentals(tkr)
            if result and result.get("eps_history"):
                ok += 1
            else:
                skipped += 1
        except Exception as e:
            failed += 1
            if i <= 5:
                print(f"  [backfill] {tkr}: {e}")
        time.sleep(0.1)   # throttle to ~10 req/sec

    print(f"  [backfill] Done: ok={ok} skipped={skipped} failed={failed} / total={total}")


if __name__ == "__main__":
    run()