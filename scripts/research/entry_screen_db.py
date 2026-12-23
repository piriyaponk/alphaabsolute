"""
entry_screen_db.py — SQLite backend for thai_entry_screen_results
=================================================================
Replaces the 877MB CSV with two tables inside thai_ohlcv.db.

Schema:
  entry_screen_column_order (idx, col_name)  — ordered signal column registry
  entry_screen_signals (date, ticker, regime, n_cols, signals_packed)
    signals_packed = numpy.packbits(bool_array) — 8 booleans per byte
    n_cols         = number of signal columns at write time

Storage math (2613 columns, 39k rows):
  2613 bits = 327 bytes per row
  39k rows × 327 bytes = ~12.8 MB  (vs 877 MB CSV)

Why packed blob vs wide schema:
  - SQLite SQLITE_MAX_COLUMN defaults to 2000 — 2613 cols would fail CREATE TABLE
  - Packed blob: numpy.unpackbits() → full bool array → DataFrame in one vectorized step
  - Columnar access is fully preserved after decode (same as CSV path)
  - Backward compatible: new columns added later → old rows get False for those columns

Public API (drop-in replacements for pd.read_csv / df.to_csv):
  read_entry_screen(date=None, db_path=None)   → pd.DataFrame (wide, bool columns)
  write_entry_screen(df, db_path=None)          → upsert rows, returns int count
  get_max_date(db_path=None)                    → 'YYYY-MM-DD' or None
  get_row_count(db_path=None)                   → int
  get_column_count(db_path=None)                → int
  migrate_from_csv(csv_path, db_path=None)      → one-time import, returns row count
  init_tables(db_path=None)                     → CREATE IF NOT EXISTS
"""
import json
import sqlite3
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

ROOT    = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "research" / "thai_ohlcv.db"

_META_COLS = {"date", "ticker", "regime"}   # not stored as signals


# ── Connection ──────────────────────────────────────────────────────────────────
def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    p = Path(db_path) if db_path else DB_PATH
    conn = sqlite3.connect(str(p), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


# ── Schema ──────────────────────────────────────────────────────────────────────
def init_tables(db_path: Optional[Path] = None) -> None:
    conn = get_connection(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS entry_screen_column_order (
            idx      INTEGER PRIMARY KEY AUTOINCREMENT,
            col_name TEXT    NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS entry_screen_signals (
            date            TEXT    NOT NULL,
            ticker          TEXT    NOT NULL,
            regime          TEXT,
            n_cols          INTEGER NOT NULL,
            signals_packed  BLOB    NOT NULL,
            PRIMARY KEY (date, ticker)
        );
        CREATE INDEX IF NOT EXISTS idx_ess_date
            ON entry_screen_signals(date);
    """)
    conn.commit()
    conn.close()


# ── Column registry ─────────────────────────────────────────────────────────────
def _get_col_list(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT col_name FROM entry_screen_column_order ORDER BY idx"
    ).fetchall()
    return [r[0] for r in rows]


def _ensure_cols(conn: sqlite3.Connection, new_cols: list[str]) -> list[str]:
    """Register any new columns. Returns full ordered column list after insert."""
    conn.executemany(
        "INSERT OR IGNORE INTO entry_screen_column_order(col_name) VALUES(?)",
        [(c,) for c in new_cols]
    )
    return _get_col_list(conn)


# ── Pack / unpack ───────────────────────────────────────────────────────────────
def _pack(bool_array: np.ndarray) -> bytes:
    """Pack boolean array to bytes with numpy.packbits (big-endian bit order)."""
    return np.packbits(bool_array.astype(bool)).tobytes()


def _unpack(blob: bytes, n_cols: int, target_n: int) -> np.ndarray:
    """Unpack bytes → bool array of length target_n.
    n_cols: how many signals were stored in this blob.
    target_n: current total column count (may be larger if columns were added later).
    Old rows have n_cols < target_n → pad with False for new columns.
    """
    raw = np.unpackbits(np.frombuffer(blob, dtype=np.uint8))
    bits = raw[:n_cols]                       # trim padding bits within blob
    if len(bits) < target_n:
        # Columns added after this row was written → implicitly False
        bits = np.concatenate([bits, np.zeros(target_n - len(bits), dtype=np.uint8)])
    return bits[:target_n].astype(bool)


# ── Write (upsert) ──────────────────────────────────────────────────────────────
def write_entry_screen(df: pd.DataFrame,
                       db_path: Optional[Path] = None) -> int:
    """Upsert all rows from a wide DataFrame into SQLite.
    Signal columns: all columns except date, ticker, regime.
    Returns number of rows written.
    """
    if df.empty:
        return 0

    init_tables(db_path)
    conn = get_connection(db_path)

    # Signal columns in DataFrame order
    sig_cols = [c for c in df.columns if c not in _META_COLS]
    if not sig_cols:
        conn.close()
        return 0

    # Register columns and get canonical ordered list
    all_cols = _ensure_cols(conn, sig_cols)

    # Build index map: sig_col → position in all_cols
    all_col_idx = {c: i for i, c in enumerate(all_cols)}
    n_all = len(all_cols)

    # Reindex: build bool matrix aligned to canonical column order
    sig_arr = df[sig_cols].fillna(False).astype(bool).values  # (N, len(sig_cols))
    aligned = np.zeros((len(df), n_all), dtype=bool)
    for j, col in enumerate(sig_cols):
        aligned[:, all_col_idx[col]] = sig_arr[:, j]

    # Prepare rows
    dates   = df["date"].astype(str).str[:10].tolist()
    tickers = df["ticker"].astype(str).tolist()
    if "regime" in df.columns:
        regimes = df["regime"].fillna("").astype(str).tolist()
    else:
        regimes = [""] * len(df)

    rows = []
    for i in range(len(df)):
        blob = _pack(aligned[i])
        rows.append((dates[i], tickers[i], regimes[i], n_all, blob))

    conn.executemany(
        "INSERT OR REPLACE INTO entry_screen_signals"
        "(date, ticker, regime, n_cols, signals_packed) VALUES(?,?,?,?,?)",
        rows,
    )
    conn.commit()
    conn.close()
    return len(rows)


# ── Read ────────────────────────────────────────────────────────────────────────
def read_entry_screen(date: Optional[str] = None,
                      db_path: Optional[Path] = None) -> pd.DataFrame:
    """Read entry screen signals as a wide DataFrame.
    date: 'YYYY-MM-DD' for one day (fast point query); None for all rows.
    Returns DataFrame: date, ticker, regime, <signal_cols...> as bool.
    """
    init_tables(db_path)
    conn = get_connection(db_path)

    col_names = _get_col_list(conn)
    n_cols = len(col_names)

    if not col_names:
        conn.close()
        return pd.DataFrame()

    if date:
        rows = conn.execute(
            "SELECT date, ticker, regime, n_cols, signals_packed "
            "FROM entry_screen_signals WHERE date = ? ORDER BY ticker",
            (str(date)[:10],)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT date, ticker, regime, n_cols, signals_packed "
            "FROM entry_screen_signals ORDER BY date, ticker"
        ).fetchall()
    conn.close()

    if not rows:
        return pd.DataFrame()

    n_rows = len(rows)
    sig_matrix = np.zeros((n_rows, n_cols), dtype=bool)
    dates   = []
    tickers = []
    regimes = []

    for i, (d, t, r, nc, blob) in enumerate(rows):
        dates.append(d)
        tickers.append(t)
        regimes.append(r or "")
        sig_matrix[i] = _unpack(blob, nc, n_cols)

    result = pd.DataFrame(sig_matrix, columns=col_names)
    result.insert(0, "regime", regimes)
    result.insert(0, "ticker", tickers)
    result.insert(0, "date",   dates)
    result["date"] = pd.to_datetime(result["date"])
    return result


# ── Helpers ─────────────────────────────────────────────────────────────────────
def get_max_date(db_path: Optional[Path] = None) -> Optional[str]:
    init_tables(db_path)
    conn = get_connection(db_path)
    row = conn.execute("SELECT MAX(date) FROM entry_screen_signals").fetchone()
    conn.close()
    return row[0] if row and row[0] else None


# ── Real-session detection (non-session / partial dates) ────────────────────────
# Root cause (2026-12-23): on days SET is CLOSED (e.g. 2026-12-16) Yahoo still returns
# zero-volume filler bars for a handful of illiquid .BK tickers (5 of 226 that day).
# thai_ohlcv then holds a "date" with ~2% coverage; every rolling window that spans it
# is NaN for the other ~220 tickers (ADTV 126d -> NaN -> 0 eligible), so the entry
# screen wrote no rows for 126 trading days and thai_pulse_daily aborted as "stale".
# A date counts as a real session only if it has >= SESSION_MIN_RATIO of the typical
# ticker count of its neighbours.
SESSION_MIN_RATIO  = 0.5
SESSION_REF_WINDOW = 21     # trading dates (centered) used for the reference count


def real_session_mask(counts: pd.Series) -> pd.Series:
    """counts = rows per date (any order). True where the date is a real trading session."""
    counts = counts.sort_index()
    ref = counts.rolling(SESSION_REF_WINDOW, center=True, min_periods=1).median()
    return counts >= SESSION_MIN_RATIO * ref


def drop_non_session_dates(df: pd.DataFrame, date_col: str = "date") -> pd.DataFrame:
    """Remove bars that belong to non-session / partially-fetched dates from an OHLCV frame."""
    counts = df.groupby(date_col).size()
    ok = real_session_mask(counts)
    dropped = ok.index[~ok]
    if len(dropped):
        recent = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in dropped[-5:]]
        print(f"[session-filter] ignoring {len(dropped)} non-session/partial date(s) "
              f"(far fewer tickers than neighbouring days); latest: {recent}")
    return df[df[date_col].isin(ok.index[ok])]


def latest_session_date(db_path: Optional[Path] = None) -> Optional[str]:
    """Most recent date in thai_ohlcv that is a real trading session (not MAX(date))."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT date, COUNT(*) FROM thai_ohlcv GROUP BY date ORDER BY date DESC LIMIT 60"
    ).fetchall()
    conn.close()
    if not rows:
        return None
    counts = pd.Series({r[0]: r[1] for r in rows}).sort_index()
    ok = real_session_mask(counts)
    good = ok.index[ok]
    return str(good[-1]) if len(good) else None


def get_row_count(db_path: Optional[Path] = None) -> int:
    init_tables(db_path)
    conn = get_connection(db_path)
    n = conn.execute("SELECT COUNT(*) FROM entry_screen_signals").fetchone()[0]
    conn.close()
    return n


def get_column_count(db_path: Optional[Path] = None) -> int:
    init_tables(db_path)
    conn = get_connection(db_path)
    n = conn.execute("SELECT COUNT(*) FROM entry_screen_column_order").fetchone()[0]
    conn.close()
    return n


# ── Date completeness guard ─────────────────────────────────────────────────────
def validate_date_completeness(
    dates_written: list,
    db_path: Optional[Path] = None,
    min_coverage: float = 0.85,
) -> dict:
    """After a write, verify each date has enough rows vs expected ticker count.

    For each date in dates_written:
      - Query actual row count from entry_screen_signals
      - Compare against the maximum row count seen for any date in the DB
        (proxy for "full universe size" — avoids needing a separate universe list)
      - If actual < max_ever × min_coverage → flag as incomplete

    Returns dict with keys:
      ok          (bool)   — True if all dates pass
      results     (list)   — [{date, actual, expected, coverage, ok}]
      incomplete  (list)   — dates that failed the check
    """
    init_tables(db_path)
    conn = get_connection(db_path)

    # Use the MODE (most-common row count per date) as the expected universe size.
    # MAX would be distorted by rare large dates; MODE reflects the typical daily screen size.
    mode_row = conn.execute(
        "SELECT cnt FROM "
        "(SELECT COUNT(*) AS cnt FROM entry_screen_signals GROUP BY date) "
        "GROUP BY cnt ORDER BY COUNT(*) DESC LIMIT 1"
    ).fetchone()
    expected = mode_row[0] if mode_row else 1

    results = []
    incomplete = []
    for d in dates_written:
        d_str = str(d)[:10]
        actual = conn.execute(
            "SELECT COUNT(*) FROM entry_screen_signals WHERE date = ?", (d_str,)
        ).fetchone()[0]
        coverage = actual / expected
        passed = coverage >= min_coverage
        results.append({"date": d_str, "actual": actual, "expected": expected,
                         "coverage": round(coverage, 3), "ok": passed})
        if not passed:
            incomplete.append(d_str)

    conn.close()
    return {"ok": len(incomplete) == 0, "results": results, "incomplete": incomplete}


# ── DB integrity check ───────────────────────────────────────────────────────────
def check_integrity(db_path: Optional[Path] = None) -> dict:
    """Run PRAGMA integrity_check + size check on thai_ohlcv.db.

    Returns dict with keys:
      integrity_ok  (bool)
      integrity_msg (str)    — 'ok' on pass, or first error line
      size_bytes    (int)
      row_count     (int)
      col_count     (int)
      max_date      (str)
    """
    p = Path(db_path) if db_path else DB_PATH
    size_bytes = p.stat().st_size if p.exists() else 0

    conn = get_connection(db_path)
    result = conn.execute("PRAGMA integrity_check").fetchone()
    integrity_msg = result[0] if result else "no result"
    integrity_ok  = (integrity_msg == "ok")

    row_count = conn.execute("SELECT COUNT(*) FROM entry_screen_signals").fetchone()[0]
    col_count = conn.execute("SELECT COUNT(*) FROM entry_screen_column_order").fetchone()[0]
    max_date  = conn.execute("SELECT MAX(date) FROM entry_screen_signals").fetchone()[0]
    conn.close()

    return {
        "integrity_ok":  integrity_ok,
        "integrity_msg": integrity_msg,
        "size_bytes":    size_bytes,
        "row_count":     row_count,
        "col_count":     col_count,
        "max_date":      max_date,
    }


# ── Migration ───────────────────────────────────────────────────────────────────
def migrate_from_csv(csv_path: Path,
                     db_path: Optional[Path] = None,
                     chunk_size: int = 5000) -> int:
    """One-time import: read CSV → write to SQLite in chunks.
    Returns total rows written.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    init_tables(db_path)
    total = 0
    print(f"[migrate] Reading {csv_path.name} in chunks of {chunk_size}...")

    for chunk in pd.read_csv(csv_path, low_memory=False, chunksize=chunk_size):
        chunk["date"] = pd.to_datetime(chunk["date"]).dt.strftime("%Y-%m-%d")
        n = write_entry_screen(chunk, db_path)
        total += n
        print(f"  {total:>7,} rows written ...", end="\r")

    n_rows = get_row_count(db_path)
    n_cols = get_column_count(db_path)
    print(f"\n[migrate] Done — {total:,} rows | {n_cols} signal cols in SQLite")
    return total


# ── CLI ──────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"

    if cmd == "migrate":
        csv = ROOT / "data" / "research" / "thai_entry_screen_results.csv"
        migrate_from_csv(csv)

    elif cmd == "status":
        n_rows = get_row_count()
        n_cols = get_column_count()
        max_d  = get_max_date()
        print(f"entry_screen_signals: {n_rows:,} rows | {n_cols} signal cols | max_date={max_d}")

    elif cmd == "test":
        test_df = pd.DataFrame({
            "date":   ["2026-01-01", "2026-01-01"],
            "ticker": ["AAA.BK",      "BBB.BK"],
            "regime": ["bull",         "bear"],
            "sig_a":  [True,           False],
            "sig_b":  [False,          True],
            "sig_c":  [True,           True],
        })
        test_db = ROOT / "data" / "research" / "_test_entry_screen.db"
        test_db.unlink(missing_ok=True)
        n = write_entry_screen(test_df, test_db)
        out = read_entry_screen(db_path=test_db)
        assert len(out) == 2, f"Expected 2 rows, got {len(out)}"
        row_a = out[out["ticker"] == "AAA.BK"].iloc[0]
        assert row_a["sig_a"] == True
        assert row_a["sig_b"] == False
        assert row_a["sig_c"] == True
        row_b = out[out["ticker"] == "BBB.BK"].iloc[0]
        assert row_b["sig_a"] == False
        assert row_b["sig_b"] == True
        # Test column addition: write new column for one row
        test_df2 = pd.DataFrame({
            "date":   ["2026-01-02"],
            "ticker": ["CCC.BK"],
            "regime": ["bull"],
            "sig_a":  [True],
            "sig_d":  [True],   # new column not in original write
        })
        write_entry_screen(test_df2, test_db)
        out2 = read_entry_screen(db_path=test_db)
        # Old rows must have sig_d = False (column added after)
        assert out2[out2["ticker"] == "AAA.BK"].iloc[0]["sig_d"] == False
        assert out2[out2["ticker"] == "CCC.BK"].iloc[0]["sig_d"] == True
        test_db.unlink(missing_ok=True)
        print(f"[test] PASS — {n} rows written, pack/unpack correct, column extension correct")

    elif cmd == "verify":
        # Post-migration sanity check
        n_rows = get_row_count()
        n_cols = get_column_count()
        max_d  = get_max_date()
        print(f"[verify] {n_rows:,} rows | {n_cols} cols | max={max_d}")
        # Spot-check one row
        df = read_entry_screen(date=max_d)
        print(f"[verify] Read {len(df)} tickers for {max_d}")
        print(f"[verify] Columns: {list(df.columns[:5])} ...")
        sig_cols = [c for c in df.columns if c not in {"date", "ticker", "regime"}]
        true_rate = df[sig_cols].values.mean()
        print(f"[verify] Signal true rate: {true_rate:.1%}")
    elif cmd == "integrity":
        r = check_integrity()
        status = "✅ OK" if r["integrity_ok"] else f"❌ FAIL: {r['integrity_msg']}"
        size_mb = r["size_bytes"] / 1_048_576
        print(f"[integrity] {status}")
        print(f"  size:     {size_mb:.1f} MB")
        print(f"  rows:     {r['row_count']:,}")
        print(f"  cols:     {r['col_count']:,}")
        print(f"  max_date: {r['max_date']}")
        if not r["integrity_ok"]:
            sys.exit(1)

    else:
        print("Usage: entry_screen_db.py [migrate|status|test|verify|integrity]")
