"""
fred_daily_update.py — Incremental FRED daily series update (Mon–Fri)
======================================================================
Fetches last 10 calendar days for 6 daily-frequency series.
Complements fred_backfill.py (Sunday full backfill).

Series: DGS10, DGS2, BAMLH0A0HYM2, DFII10, DTWEXBGS, DCOILWTICO

Run: python -X utf8 scripts/pre_compute/fred_daily_update.py
Runner wiring: day_filter=[0,1,2,3,4] (Mon-Fri)
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH  = BASE_DIR / "data" / "macro" / "macro_series.db"

sys.path.insert(0, str(BASE_DIR))

# Daily-frequency series only (not monthly CPI/PCE/FEDFUNDS)
_DAILY_SERIES = [
    ("DGS10",          "daily"),   # 10-year Treasury yield
    ("DGS2",           "daily"),   # 2-year Treasury yield
    ("BAMLH0A0HYM2",   "daily"),   # ICE BofA HY spread (stored as pct, e.g. 2.73 = 273bps)
    ("DFII10",         "daily"),   # 10-year real yield (TIPS-implied)
    ("DTWEXBGS",       "daily"),   # Broad nominal USD index (DXY proxy)
    ("DCOILWTICO",     "daily"),   # WTI crude oil spot price
]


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


def run() -> None:
    from scripts.utils.data_engine import _fred_series

    obs_start = (date.today() - timedelta(days=10)).isoformat()
    conn = _get_db()
    fetched_at = datetime.utcnow().isoformat()
    total_upserted = 0

    for series_id, frequency in _DAILY_SERIES:
        print(f"  [fred_daily] Fetching {series_id}...", end=" ", flush=True)
        rows = _fred_series(series_id, limit=20, observation_start=obs_start)
        if not rows:
            print("SKIP (no data or missing FRED_API_KEY)")
            continue

        valid = [
            (series_id, r["date"], float(r["value"]), frequency, fetched_at)
            for r in rows
            if r.get("value") not in (None, ".")
        ]

        if not valid:
            print("0 rows (all values were None or '.')")
            continue

        # ON CONFLICT: update value+frequency only — fetched_at preserved from first write
        conn.executemany(
            """
            INSERT INTO macro_series (series_id, date, value, frequency, fetched_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(series_id, date) DO UPDATE SET
                value     = excluded.value,
                frequency = excluded.frequency
            """,
            valid,
        )
        conn.commit()

        latest_date = max(r[1] for r in valid)
        print(f"{len(valid)} rows upserted (latest: {latest_date})")
        total_upserted += len(valid)

    conn.close()
    print(f"  [fred_daily] Done — {total_upserted} rows total")


if __name__ == "__main__":
    run()
