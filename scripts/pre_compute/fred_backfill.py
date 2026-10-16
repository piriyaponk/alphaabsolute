"""
fred_backfill.py — Weekly FRED macro series backfill
=====================================================
Fetches 6 FRED series and stores all observations in
data/macro/macro_series.db (WAL-mode SQLite).

Series fetched:
  CPIAUCSL   — CPI All Urban Consumers (monthly)
  PCEPI      — PCE Price Index (monthly)
  FEDFUNDS   — Effective Federal Funds Rate (monthly)
  DGS10      — 10-Year Treasury Yield (daily)
  DGS2       — 2-Year Treasury Yield (daily)
  BAMLH0A0HYM2 — ICE BofA HY Spread (daily)

Run: python -X utf8 scripts/pre_compute/fred_backfill.py
Runner wiring: day_filter=[6] (Sundays only)
"""
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH  = BASE_DIR / "data" / "macro" / "macro_series.db"

# Series to fetch: (series_id, hint_frequency)
_SERIES = [
    ("CPIAUCSL",       None),        # auto-detect (monthly)
    ("PCEPI",          None),        # auto-detect (monthly)
    ("FEDFUNDS",       "monthly"),
    ("DGS10",          None),        # auto-detect (daily)
    ("DGS2",           None),        # auto-detect (daily)
    ("BAMLH0A0HYM2",  None),        # auto-detect (daily)
    ("DFII10",         None),        # 10-Year Real Yield (TIPS, daily)
    ("DTWEXBGS",       None),        # USD Broad DXY proxy (daily)
    ("DCOILWTICO",     None),        # WTI Crude Oil (daily)
    ("T5YIE",          None),        # 5-Year Breakeven Inflation (daily)
    ("GOLDAMGBD228NLBM", None),      # Gold AM Fix USD/troy oz (daily)
]

sys.path.insert(0, str(BASE_DIR))


def _get_db():
    from scripts.utils.db_connect import connect as db_connect
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = db_connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS macro_series (
            series_id  TEXT    NOT NULL,
            date       TEXT    NOT NULL,
            value      REAL,
            frequency  TEXT,
            fetched_at TEXT,
            PRIMARY KEY (series_id, date)
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_macro_date
        ON macro_series(date)
    """)
    conn.commit()
    return conn


def _detect_frequency(observations: list[dict]) -> str:
    """Determine monthly vs daily from date patterns."""
    if not observations:
        return "unknown"
    # Check if all dates are YYYY-MM-01 → monthly
    sample = observations[:min(20, len(observations))]
    if all(d["date"].endswith("-01") for d in sample):
        return "monthly"
    return "daily"


def run() -> None:
    from scripts.utils.data_engine import _fred_series

    conn = _get_db()
    fetched_at = datetime.utcnow().isoformat()

    total_upserted = 0
    for series_id, hint_freq in _SERIES:
        print(f"  [FRED] Fetching {series_id}...", end=" ", flush=True)
        obs = _fred_series(series_id, limit=10000, observation_start="1947-01-01")
        if not obs:
            print(f"SKIP (no data or missing FRED_API_KEY)")
            continue

        freq = hint_freq or _detect_frequency(obs)

        rows = [
            (series_id, o["date"], o["value"], freq, fetched_at)
            for o in obs
            if o.get("value") is not None
        ]

        conn.executemany(
            "INSERT INTO macro_series (series_id, date, value, frequency, fetched_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(series_id, date) DO UPDATE SET "
            "value=excluded.value, frequency=excluded.frequency",
            rows
        )
        conn.commit()

        if rows:
            dates = [r[1] for r in rows]
            print(f"{len(rows)} rows | {min(dates)} → {max(dates)}")
        else:
            print("0 rows (all values were None)")
        total_upserted += len(rows)

    conn.close()
    print(f"  [FRED] Done — {total_upserted} total rows upserted to {DB_PATH}")


if __name__ == "__main__":
    run()
