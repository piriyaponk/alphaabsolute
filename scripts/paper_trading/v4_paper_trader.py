"""
v4_paper_trader.py — AlphaAbsolute SYSTEM v4.0 Paper Trading
=============================================================
v2: All risk-audit findings fixed (2026-09-02)
  - vol_trend = volume 20d/60d ratio (not price vol) [CRITICAL fix]
  - Transaction cost 0.15% applied to cost basis and exit proceeds
  - NAV recalculated from positions after rebalance
  - Total P&L = unrealized + cumulative realized
  - CAGR, Sharpe, Max Drawdown tracked and reported
  - Idempotency guard on realized_pnl
  - peak_nav tracked for drawdown
  - State backup before save

Modes:
  --mode daily      : update NAV + send Telegram (current holdings only)
  --mode rebalance  : full monthly rebalance + send Telegram
  --mode init       : initialize portfolio from scratch (run once)

State: data/paper_trading/state.json
"""
import sys, os, json, time, argparse, calendar, shutil, sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

os.chdir(Path(__file__).parent.parent.parent)

import pandas as pd
import numpy as np
import requests
import ssl
try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass
ssl._create_default_https_context = ssl._create_unverified_context

# ── CONFIG ────────────────────────────────────────────────────────────────────
STATE_FILE    = 'data/paper_trading/state.json'
STATE_BAK     = 'data/paper_trading/state.json.bak'
UNIVERSE_DIR  = 'data/universe/aa_us'   # dated lists, from aa_us_universe.py
UNIVERSE_SEED = 'scripts/backtest/aa_us/universe_tickers.json'   # list of 2026-08-31
START_NAV     = 1_000_000.0
COST_RT       = 0.0015       # 0.15% round-trip; half applied each side
COST_HALF     = COST_RT / 2  # 0.075% per side
RS_THRESH     = 80
ADTV_MIN      = 10.0         # $M
TOP_N         = 15
MIN_BARS      = 253          # trading days needed for the 252-day RS leg
HISTORY_DAYS  = 420          # calendar days fetched, comfortably more than MIN_BARS
BASE_CAP      = 0.18
BETA_CAP      = 0.12
FETCH_THREADS = 8
CANDIDATE_POOL = TOP_N * 5   # fetch ADTV for top-75 RS candidates
RF_ANNUAL     = 0.04375      # ~4.375% Fed Funds rate (update annually)
BKK           = timezone(timedelta(hours=7))
OHLCV_DB      = 'data/ohlcv.db'

# DEC-032 (BOA-025, 2026-10-01): Hard block — therapeutics-stage stocks
# Definition: companies whose PRIMARY valuation driver is Phase 2/3 clinical pipeline outcome.
# Excludes tools (TWST/TXG), approved commercial platforms (MRNA), diagnostics, medical devices.
# SIC backfill task (BOA-027) will replace this list with automated SIC classification.
THERAPEUTICS_STAGE_BLOCK = {
    'LQDA',   # Liquidia — Phase 3 pulmonary arterial hypertension (PDUFA 2026)
    'RVMD',   # Relay Therapeutics — Phase 2/3 oncology, clinical-stage
    'SYRE',   # Syros Pharmaceuticals — Phase 2 clinical stage
    'TVTX',   # Travere Therapeutics — rare kidney disease, Phase 3 pipeline primary driver
    'IBRX',   # ImmunityBio — Phase 3 immunotherapy, clinical-stage primary driver
}

TELEGRAM_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT  = os.environ.get('TELEGRAM_CHAT_ID', '')


# ── TIINGO EOD PRICE FETCH (daily mark-to-market) ─────────────────────────────
def fetch_tiingo_price(ticker):
    """Fetch last EOD close from Tiingo. Returns float or None."""
    key = os.environ.get('TIINGO_API_KEY', '')
    if not key:
        return None
    url = (f'https://api.tiingo.com/tiingo/daily/{ticker}/prices'
           f'?startDate=2026-08-01&token={key}')
    try:
        r = requests.get(url, headers={'Content-Type': 'application/json'},
                         verify=False, timeout=10)
        if r.status_code != 200:
            return None
        data = r.json()
        if not isinstance(data, list) or len(data) == 0:
            return None
        return float(data[-1]['adjClose'])
    except Exception:
        return None


# ── TRADINGVIEW US PRICE FETCH (sanity fallback) ─────────────────────────────
def fetch_tv_us_prices(tickers):
    """Fetch latest close prices from TradingView Scanner for US stocks.
    Returns dict {ticker: price}. Used as sanity-check fallback only.
    Unofficial API — same endpoint TV browser uses, no key, ~1 req/session."""
    if not tickers:
        return {}
    url = 'https://scanner.tradingview.com/america/scan'
    payload = {
        'symbols': {'tickers': [f'NASDAQ:{t}' for t in tickers] +
                                [f'NYSE:{t}' for t in tickers]},
        'columns': ['close', 'exchange'],
    }
    try:
        r = requests.post(url, json=payload, timeout=15, verify=False,
                          headers={'User-Agent': 'Mozilla/5.0'})
        if r.status_code != 200:
            return {}
        rows = r.json().get('data', [])
        result = {}
        for row in rows:
            sym   = row.get('s', '')          # e.g. "NASDAQ:AAPL"
            vals  = row.get('d', [None, None])
            price = vals[0] if vals else None
            if price is None:
                continue
            tkr = sym.split(':')[-1]
            if tkr not in result:  # first match wins (prefer NASDAQ)
                result[tkr] = float(price)
        return result
    except Exception:
        return {}


# ── YAHOO FINANCE ─────────────────────────────────────────────────────────────
def fetch_yahoo(ticker, days=300):
    """Returns (close_series, volume_series) or (None, None)."""
    end   = int(time.time())
    start = end - days * 86400
    url   = (f'https://query2.finance.yahoo.com/v8/finance/chart/{ticker}'
             f'?interval=1d&period1={start}&period2={end}&events=history')
    try:
        r = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'},
                         verify=False, timeout=15)
        d    = r.json()['chart']['result'][0]
        ts   = pd.to_datetime(d['timestamp'], unit='s').normalize()
        adj  = d['indicators']['adjclose'][0]['adjclose']
        vol  = d['indicators']['quote'][0].get('volume', [None]*len(adj))
        close_s = pd.Series(adj, index=ts, name=ticker).dropna().sort_index()
        vol_s   = pd.Series(vol, index=ts, name=ticker).dropna().sort_index()
        return close_s, vol_s
    except Exception:
        return None, None


def fetch_many(tickers, days=300, threads=8, min_len=20):
    """Parallel fetch. Returns {ticker: (close_series, vol_series)}."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = {}
    with ThreadPoolExecutor(max_workers=threads) as ex:
        futs = {ex.submit(fetch_yahoo, t, days): t for t in tickers}
        for f in as_completed(futs):
            t = futs[f]
            c, v = f.result()
            if c is not None and len(c) >= min_len:
                results[t] = (c, v)
    return results


def fetch_from_db(tickers, days=310, min_len=20):
    """Read OHLCV from ohlcv.db (Polygon-sourced, always available on Actions).
    Returns {ticker: (close_series, vol_series)} — same format as fetch_many.
    Falls back to Yahoo for any ticker missing from DB."""
    if not Path(OHLCV_DB).exists():
        print(f'[DB] WARNING: {OHLCV_DB} not found — falling back to Yahoo for all tickers')
        return {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d')
    results = {}
    try:
        conn = sqlite3.connect(OHLCV_DB)
        placeholders = ','.join('?' * len(tickers))
        rows = conn.execute(
            f"SELECT ticker, date, close, volume FROM ohlcv "
            f"WHERE ticker IN ({placeholders}) AND date >= ? AND close IS NOT NULL "
            f"ORDER BY ticker, date",
            tickers + [cutoff]
        ).fetchall()
        conn.close()
        df = pd.DataFrame(rows, columns=['ticker', 'date', 'close', 'volume'])
        df['date'] = pd.to_datetime(df['date'])
        for tkr, grp in df.groupby('ticker'):
            grp = grp.set_index('date').sort_index()
            close_s = grp['close'].dropna().astype(float)
            vol_s   = grp['volume'].dropna().astype(float)
            if len(close_s) >= min_len:
                results[tkr] = (close_s, vol_s)
    except Exception as e:
        print(f'[DB] fetch_from_db error: {e}')
    return results


# ── SIGNALS COMPUTATION ───────────────────────────────────────────────────────
def compute_signals(data_dict, spy_close):
    """
    data_dict: {ticker: (close_series, volume_series)}
    Returns DataFrame with signals for each ticker.
    vol_trend = avg_volume_20d / avg_volume_60d  (VOLUME trend, not price vol)
    """
    rows = []

    for ticker, (px, vol) in data_dict.items():
        if ticker in ('SPY', 'QQQ', 'IWM'):
            continue
        if len(px) < MIN_BARS:
            continue
        try:
            aligned_px  = px.reindex(spy_close.index, method='ffill').dropna()
            if len(aligned_px) < MIN_BARS:
                continue

            close = float(aligned_px.iloc[-1])

            # RS composite, identical to the backtested system (scripts/backtest/
            # 02_compute_signals.py): compounded return minus SPY's over 20/60/126/252 days.
            # Summing daily returns instead over-ranks volatile names.
            rs_raw = sum(
                w * float(aligned_px.pct_change(lb).iloc[-1] - spy_close.pct_change(lb).iloc[-1])
                for lb, w in ((20, 0.1), (60, 0.2), (126, 0.3), (252, 0.4)))
            if pd.isna(rs_raw):
                continue

            # vol_trend = volume 20d avg / volume 60d avg  ← CORRECT signal
            if vol is not None and len(vol) > 60:
                vol_aligned = vol.reindex(aligned_px.index, method='ffill').dropna()
                vol_aligned = vol_aligned[vol_aligned > 0]
                if len(vol_aligned) >= 60:
                    v20 = float(vol_aligned.rolling(20, min_periods=10).mean().iloc[-1])
                    v60 = float(vol_aligned.rolling(60, min_periods=30).mean().iloc[-1])
                    vol_trend = v20 / v60 if v60 > 0 else 0.0
                else:
                    vol_trend = 0.0
            else:
                vol_trend = 0.0

            # MA200
            ma200 = aligned_px.rolling(200, min_periods=150).mean().iloc[-1]
            if pd.isna(ma200):
                continue
            vs_ma200 = (close / float(ma200) - 1) * 100

            # Beta vs SPY, 252 days (as backtested)
            log_ret = np.log(aligned_px / aligned_px.shift(1)).dropna()
            spy_lr  = np.log(spy_close / spy_close.shift(1)).dropna()
            common  = log_ret.index.intersection(spy_lr.index)[-252:]
            var  = float(spy_lr.reindex(common).var())
            beta = float(log_ret.reindex(common).cov(spy_lr.reindex(common))) / var if var > 0 else 1.0
            beta = max(0.3, min(beta if pd.notna(beta) else 1.0, 4.0))

            # Realized vol for vol-parity weighting
            rv = log_ret.rolling(63, min_periods=20).std().iloc[-1] * np.sqrt(252)
            realized_vol = max(float(rv) if pd.notna(rv) else 0.30, 0.01)

            rv20 = log_ret.rolling(20, min_periods=10).std().iloc[-1] * np.sqrt(252)
            vol_20d = max(float(rv20) if pd.notna(rv20) else 0.30, 0.01)

            rows.append({
                'ticker': ticker, 'close': close,
                'rs_raw': rs_raw, 'vol_trend': vol_trend,
                'vs_ma200_pct': vs_ma200,
                'beta': beta, 'realized_vol': realized_vol,
                'vol_20d': vol_20d,
            })
        except Exception:
            continue

    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df['rs_pct'] = df['rs_raw'].rank(pct=True) * 100
    return df


def fetch_adtv(ticker, days=63):
    """ADTV in $M. Reads from ohlcv.db first; falls back to Yahoo."""
    if Path(OHLCV_DB).exists():
        try:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days * 2)).strftime('%Y-%m-%d')
            conn = sqlite3.connect(OHLCV_DB)
            rows = conn.execute(
                "SELECT close, volume FROM ohlcv WHERE ticker=? AND date>=? "
                "AND close IS NOT NULL AND volume IS NOT NULL ORDER BY date",
                (ticker, cutoff)
            ).fetchall()
            conn.close()
            if rows:
                df = pd.DataFrame(rows, columns=['close', 'volume'])
                adtv = (df['close'] * df['volume']).tail(days).mean() / 1e6
                return float(adtv) if pd.notna(adtv) else 0.0
        except Exception:
            pass
    # Yahoo fallback
    end   = int(time.time())
    start = end - days * 86400 * 2
    url   = (f'https://query2.finance.yahoo.com/v8/finance/chart/{ticker}'
             f'?interval=1d&period1={start}&period2={end}&events=history')
    try:
        r   = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'},
                           verify=False, timeout=10)
        d   = r.json()['chart']['result'][0]
        vol = d['indicators']['quote'][0].get('volume', [])
        adj = d['indicators']['adjclose'][0]['adjclose']
        df  = pd.DataFrame({'vol': vol, 'close': adj}).dropna()
        adtv = (df['vol'] * df['close']).tail(days).mean() / 1e6
        return float(adtv) if pd.notna(adtv) else 0.0
    except Exception:
        return 0.0


# ── VOL-PARITY WEIGHTS ────────────────────────────────────────────────────────
def vp_weights(df_screen, exposure):
    vols  = df_screen['realized_vol'].values
    betas = df_screen['beta'].values
    maxws = np.array([min(BASE_CAP, BETA_CAP / max(b, 0.5)) for b in betas])
    # Feasibility guard: if sum(caps) < exposure the iterative redistribution cannot
    # converge — the constraint set is infeasible.  Scale all caps proportionally to
    # restore feasibility while preserving the relative risk ordering across tickers.
    if maxws.sum() < exposure:
        maxws = maxws * (exposure / maxws.sum())
    raw_w = 1.0 / vols; raw_w /= raw_w.sum()
    w = raw_w.copy()
    for _ in range(200):          # 25 → 200: 25 was insufficient for high-beta universes
        over = w > maxws
        if not over.any(): break
        exc = (w[over] - maxws[over]).sum(); w[over] = maxws[over]
        recv = ~over
        if not recv.any(): break
        w[recv] += exc * w[recv] / w[recv].sum()
    return w * exposure


# ── PERFORMANCE METRICS ───────────────────────────────────────────────────────
def compute_metrics(nav_history, inception_nav, inception_date):
    """Returns dict: cagr, sharpe, max_dd from nav_history dict."""
    if len(nav_history) < 2:
        return {'cagr': 0.0, 'sharpe': None, 'max_dd': 0.0}

    sorted_dates = sorted(nav_history.keys())
    navs = pd.Series(
        [nav_history[d] for d in sorted_dates],
        index=pd.to_datetime(sorted_dates)
    )

    # CAGR
    n_days = (navs.index[-1] - pd.to_datetime(inception_date)).days
    n_yrs  = max(n_days / 365.25, 1/365.25)
    cagr   = (navs.iloc[-1] / inception_nav) ** (1 / n_yrs) - 1

    # Daily returns → Sharpe (suppress < 63 trading days — institutional standard)
    # Uses annualized risk-free rate from CONFIG (RF_ANNUAL), not 0%.
    # At Fed Funds ~4.375% in late 2026, Rf=0 overstates Sharpe by ~0.35 pts.
    daily_ret = navs.pct_change().dropna()
    if len(daily_ret) >= 63:
        rf_daily  = RF_ANNUAL / 252
        excess_dr = daily_ret - rf_daily
        sharpe    = float(excess_dr.mean() / excess_dr.std() * np.sqrt(252)) \
                    if excess_dr.std() > 0 else 0.0
    else:
        sharpe = None  # not enough data

    # Max Drawdown
    peak   = navs.cummax()
    dd     = (navs - peak) / peak
    max_dd = float(dd.min())

    return {'cagr': float(cagr), 'sharpe': sharpe, 'max_dd': max_dd}


# ── TELEGRAM ──────────────────────────────────────────────────────────────────
def tg_send(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT:
        print('[Telegram] No credentials — printing instead:')
        print(text); return
    url = f'https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage'
    try:
        r = requests.post(url, json={
            'chat_id': TELEGRAM_CHAT, 'text': text, 'parse_mode': 'HTML'
        }, timeout=10)
        if r.ok:
            print('[Telegram] Sent OK')
        elif r.status_code == 400:
            # HTML parse error — retry as plain text (unescaped chars safe in plain mode)
            r2 = requests.post(url, json={
                'chat_id': TELEGRAM_CHAT, 'text': text
            }, timeout=10)
            print('[Telegram] Sent (plain fallback)' if r2.ok else f'[Telegram] Error (plain): {r2.text}')
        else:
            print(f'[Telegram] Error {r.status_code}: {r.text}')
    except Exception as e:
        print(f'[Telegram] Exception: {e}')


# ── STATE HELPERS ─────────────────────────────────────────────────────────────
def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE, encoding='utf-8') as f:
        return json.load(f)

def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    if os.path.exists(STATE_FILE):
        shutil.copy2(STATE_FILE, STATE_BAK)   # backup before overwrite
    # Atomic write: write to .tmp then rename — prevents corrupt state on process kill
    tmp = STATE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)

def load_tickers():
    dated = sorted(Path(UNIVERSE_DIR).glob('20??-??-??.json'))
    src = dated[-1] if dated else Path(UNIVERSE_SEED)
    tickers = json.loads(src.read_text(encoding='utf-8'))['tickers']
    print(f'Universe: {src} ({len(tickers)} names)')
    return [t for t in tickers if t not in ('SPY', 'QQQ', 'IWM')]


# ── MODE: INIT ────────────────────────────────────────────────────────────────
def run_init():
    print('=== INIT: Running first v4.0 screen ===')
    return run_rebalance(init=True)



def run_rebalance(init=False):
    tickers = load_tickers()
    # Names held but no longer on the list: priced so the sale is booked right, never picked.
    off_list = set() if init else set((load_state() or {}).get('positions', {})) - set(tickers)
    all_tickers = ['SPY', 'IWM', 'QQQ'] + tickers + sorted(off_list)

    # Primary: read from ohlcv.db (no network, always available on Actions)
    print(f'Loading prices from ohlcv.db for {len(all_tickers)} tickers...')
    data_dict = fetch_from_db(all_tickers, days=HISTORY_DAYS, min_len=MIN_BARS)
    db_count  = len(data_dict)
    print(f'  DB: {db_count}/{len(all_tickers)} tickers loaded')

    # Fallback: Yahoo fetch for any tickers missing from DB (SPY/IWM/QQQ must succeed)
    missing = [t for t in all_tickers if t not in data_dict]
    if missing:
        print(f'  Yahoo fallback for {len(missing)} missing tickers...')
        fallback = fetch_many(missing, days=HISTORY_DAYS, threads=FETCH_THREADS)
        data_dict.update(fallback)
        print(f'  Yahoo: {len(fallback)}/{len(missing)} tickers loaded')

    spy_data = data_dict.get('SPY')
    iwm_data = data_dict.get('IWM')
    qqq_data = data_dict.get('QQQ')

    if spy_data is None or iwm_data is None:
        print('ERROR: SPY or IWM fetch failed'); return None

    spy_close = spy_data[0]
    iwm_close = iwm_data[0]
    qqq_close = qqq_data[0] if qqq_data else None

    # IWM regime
    iwm_ma200 = iwm_close.rolling(200, min_periods=150).mean()
    bull   = bool(iwm_close.iloc[-1] > iwm_ma200.iloc[-1])
    vt     = 0.75 if bull else 0.95
    exp    = 1.0  if bull else 0.5
    regime = 'BULL' if bull else 'BEAR'
    print(f'Regime: {regime} | vol_trend threshold: {vt}')

    print('Computing signals (volume-based vol_trend)...')
    sig = compute_signals({t: d for t, d in data_dict.items() if t not in off_list}, spy_close)
    if sig.empty:
        print('ERROR: No signals'); return None

    # Screens — fetch ADTV for top candidates
    mask   = ((sig['rs_pct'] >= RS_THRESH) &
              (sig['vs_ma200_pct'] >= 0) &
              (sig['vol_trend'] >= vt))
    passed = sig[mask].nlargest(CANDIDATE_POOL, 'rs_pct')

    print(f'Fetching ADTV for {min(len(passed), CANDIDATE_POOL)} candidates...')
    adtvs = {}
    for tkr in passed['ticker'].tolist():
        adtvs[tkr] = fetch_adtv(tkr)
        time.sleep(0.08)
    passed = passed.copy()
    passed['adtv_63m'] = passed['ticker'].map(adtvs)
    passed = passed[passed['adtv_63m'] >= ADTV_MIN]

    # DEC-032: Hard block therapeutics-stage stocks (binary event risk bypasses stop-loss)
    blocked = passed[passed['ticker'].isin(THERAPEUTICS_STAGE_BLOCK)]
    if not blocked.empty:
        print(f'[DEC-032] Blocked therapeutics-stage: {blocked["ticker"].tolist()}')
    passed = passed[~passed['ticker'].isin(THERAPEUTICS_STAGE_BLOCK)]
    passed = passed.nlargest(TOP_N, 'rs_pct').copy()

    if len(passed) == 0:
        print('ERROR: No stocks passed all screens'); return None
    print(f'Stocks passing all gates: {len(passed)}')

    weights = vp_weights(passed, exp)
    passed['weight'] = weights

    # ── Build new positions with correct cost basis ───────────────────────────
    today = datetime.now(BKK).strftime('%Y-%m-%d')
    if init:
        # Fresh start — ignore any existing state entirely
        state          = {}
        nav            = float(START_NAV)
        prev_positions = {}
        realized_log   = []
    else:
        state          = load_state() or {}
        prev_positions = state.get('positions', {})
        realized_log   = list(state.get('realized_pnl', []))
        # NAV before trading, at the prices used to trade. The stored NAV is the previous run's:
        # sizing from it dropped the last session's P&L.
        nav = float(state.get('cash', 0)) if prev_positions else float(state.get('nav', START_NAV))
        no_price = [t for t in prev_positions if t not in data_dict]
        if no_price:
            data_dict.update(fetch_many(no_price, days=HISTORY_DAYS, min_len=2))
        no_price = [t for t in prev_positions if t not in data_dict]
        if no_price:
            raise RuntimeError(f'[REBALANCE] no prices for held {no_price}; nothing traded, next run retries')
        nav += sum(float(p['shares']) * float(data_dict[t][0].iloc[-1]) for t, p in prev_positions.items())

    # Half the round-trip cost on every dollar bought or sold: new names, exits and resizes.
    # The target sizes depend on NAV after the cost, so solve for both (converges in 2-3 steps).
    fee = 0.0
    if not init:
        held_usd = {t: float(p['shares']) * float(data_dict[t][0].iloc[-1]) for t, p in prev_positions.items()}
        w_new    = dict(zip(passed['ticker'], passed['weight'].astype(float)))
        for _ in range(10):
            traded = sum(abs(w_new.get(t, 0.0) * (nav - fee) - held_usd.get(t, 0.0)) for t in {*w_new, *held_usd})
            fee    = COST_HALF * traded
        print(f'NAV before trading ${nav:,.2f} | traded ${traded:,.0f} | cost ${fee:,.2f}')
        nav -= fee

    new_positions = {}
    for _, row in passed.iterrows():
        tkr    = row['ticker']
        px     = float(row['close'])
        alloc  = nav * float(row['weight'])
        new_sh = alloc / px

        prev = prev_positions.get(tkr)
        if prev:
            old_sh   = float(prev['shares'])
            old_cost = float(prev['cost_basis'])
            if new_sh > old_sh + 1e-6:
                # Buying more — blended cost (new shares pay spread)
                extra_sh     = new_sh - old_sh
                effective_buy = px * (1 + COST_HALF)
                blended      = (old_sh * old_cost + extra_sh * effective_buy) / new_sh
                cost_basis   = round(blended, 4)
                entry_date   = prev.get('entry_date', today)
            elif new_sh < old_sh - 1e-6:
                # Selling some — realize P&L on sold shares
                sold_sh      = old_sh - new_sh
                exit_px      = px * (1 - COST_HALF)
                realized     = round(sold_sh * (exit_px - old_cost), 2)
                pnl_pct      = round((exit_px / old_cost - 1) * 100, 2)
                dup_key      = f'{today}|{tkr}|partial_sell'
                if not any(f'{r["date"]}|{r["ticker"]}|{r["type"]}' == dup_key
                           for r in realized_log):
                    realized_log.append({
                        'date': today, 'ticker': tkr,
                        'shares_sold': round(sold_sh, 4),
                        'cost': old_cost, 'exit_px': round(exit_px, 4),
                        'realized_usd': realized, 'pnl_pct': pnl_pct,
                        'type': 'partial_sell'
                    })
                cost_basis = old_cost
                entry_date = prev.get('entry_date', today)
            else:
                cost_basis = old_cost
                entry_date = prev.get('entry_date', today)
        else:
            # New position
            # Init: no spread (backtest doesn't charge inception entry cost)
            # Rebalance: the cost is already out of NAV (fee above); cost basis includes it
            cost_basis = px if init else round(px * (1 + COST_HALF), 4)
            entry_date = today

        new_positions[tkr] = {
            'shares':        round(new_sh, 4),
            'cost_basis':    cost_basis,
            'weight_target': round(float(row['weight']), 4),
            'entry_date':    entry_date,
            'adtv_m':        round(float(row['adtv_63m']), 1),
            'rs_pct':        round(float(row['rs_pct']), 1),
            'beta':          round(float(row['beta']), 2),
            'vol_20d':       round(float(row['vol_20d']), 4),
        }

    # Record fully exited positions
    for tkr, prev in prev_positions.items():
        if tkr not in new_positions:
            td = data_dict.get(tkr)
            px_exit_raw = float(td[0].iloc[-1]) if td else float(prev['cost_basis'])
            exit_px     = px_exit_raw * (1 - COST_HALF)
            old_sh      = float(prev['shares'])
            old_cost    = float(prev['cost_basis'])
            realized    = round(old_sh * (exit_px - old_cost), 2)
            pnl_pct     = round((exit_px / old_cost - 1) * 100, 2)
            dup_key     = f'{today}|{tkr}|full_exit'
            if not any(f'{r["date"]}|{r["ticker"]}|{r["type"]}' == dup_key
                       for r in realized_log):
                realized_log.append({
                    'date': today, 'ticker': tkr,
                    'shares_sold': old_sh,
                    'cost': old_cost, 'exit_px': round(exit_px, 4),
                    'realized_usd': realized, 'pnl_pct': pnl_pct,
                    'type': 'full_exit'
                })

    # ── Recalculate NAV from new positions × current prices ───────────────────
    deployed = weights.sum()
    new_cash = nav * (1 - deployed)
    new_nav  = new_cash
    for _, row in passed.iterrows():
        tkr   = row['ticker']
        pos   = new_positions[tkr]
        new_nav += pos['shares'] * float(row['close'])
    new_nav = round(new_nav, 2)

    # Update peak NAV for drawdown tracking
    peak_nav = max(float(state.get('peak_nav', new_nav)), new_nav)

    nav_history = dict(state.get('nav_history', {}))
    nav_history[today] = new_nav

    new_state = {
        'nav':            new_nav,
        'cash':           round(new_cash, 2),
        'inception_nav':  state.get('inception_nav', START_NAV),
        'inception_date': state.get('inception_date', today),
        'last_rebalance': today,
        'regime':         regime,
        'positions':      new_positions,
        'nav_history':    nav_history,
        'peak_nav':       peak_nav,
        'qqq_inception':  (float(qqq_close.iloc[-1]) if (init and qqq_close is not None)
                          else state.get('qqq_inception',
                          float(qqq_close.iloc[-1]) if qqq_close is not None else 0)),
        'qqq_nav_history': state.get('qqq_nav_history', {}),
        'realized_pnl':   realized_log,
    }
    if qqq_close is not None:
        new_state['qqq_nav_history'][today] = float(qqq_close.iloc[-1])
    save_state(new_state)

    # ── Build Telegram ────────────────────────────────────────────────────────
    prev_tkrs = set(prev_positions.keys())
    new_tkrs  = set(new_positions.keys())
    added     = new_tkrs - prev_tkrs
    removed   = prev_tkrs - new_tkrs
    stayed    = prev_tkrs & new_tkrs

    metrics      = compute_metrics(nav_history, float(new_state['inception_nav']),
                                   new_state['inception_date'])
    since_inc    = 0.0 if init else (new_nav / float(new_state['inception_nav']) - 1) * 100
    cagr_raw     = metrics['cagr']
    sharpe       = metrics['sharpe']
    max_dd_pct   = metrics['max_dd'] * 100

    n_cal_days_reb = (datetime.strptime(today, '%Y-%m-%d') -
                      datetime.strptime(new_state['inception_date'], '%Y-%m-%d')).days
    show_cagr_reb  = cagr_raw is not None and n_cal_days_reb >= 90
    cagr_pct       = cagr_raw * 100 if cagr_raw is not None else 0.0

    qqq_inc  = float(new_state['qqq_inception'])
    qqq_now  = float(qqq_close.iloc[-1]) if qqq_close is not None else qqq_inc
    qqq_ret  = (qqq_now / qqq_inc - 1) * 100 if qqq_inc > 0 else 0
    excess_inc = since_inc - qqq_ret

    # MTD
    cur_month_prefix_reb = today[:7]
    mtd_dates_reb = sorted(d for d in nav_history if d.startswith(cur_month_prefix_reb) and d <= today)
    if len(mtd_dates_reb) >= 2:
        mtd_port_reb = (new_nav / nav_history[mtd_dates_reb[0]] - 1) * 100
    else:
        mtd_port_reb = since_inc
    qqq_nav_hist_reb = new_state.get('qqq_nav_history', {})
    mtd_qqq_dates_reb = sorted(d for d in qqq_nav_hist_reb if d.startswith(cur_month_prefix_reb) and d <= today)
    if len(mtd_qqq_dates_reb) >= 2 and qqq_now:
        mtd_qqq_reb = (qqq_now / qqq_nav_hist_reb[mtd_qqq_dates_reb[0]] - 1) * 100
    else:
        mtd_qqq_reb = qqq_ret
    mtd_excess_reb = mtd_port_reb - mtd_qqq_reb

    total_realized  = sum(r['realized_usd'] for r in realized_log)
    this_exits      = [r for r in realized_log
                       if r['date'] == today and r['type'] == 'full_exit']
    this_realized   = sum(r['realized_usd'] for r in this_exits)

    bkk_now = datetime.now(BKK).strftime('%d %b %Y')
    nm = datetime.now(BKK).month % 12 + 1
    ny = datetime.now(BKK).year + (1 if datetime.now(BKK).month == 12 else 0)
    next_me = datetime(ny, nm, calendar.monthrange(ny, nm)[1]).strftime('%d %b %Y')

    header = '[US] AlphaAbsolute-US — พอร์ตเริ่มต้น' if init else '[US] AlphaAbsolute-US — Monthly Rebalance'
    cagr_line  = f'CAGR: <b>{cagr_pct:+.1f}%</b>' if show_cagr_reb else 'CAGR: <b>N/A (&lt;90d)</b>'
    sharpe_line = f'Sharpe: {sharpe:.2f}' if sharpe is not None else 'Sharpe: N/A (&lt;63d)'
    lines = [
        f'<b>{header}</b>',
        f'<b>{bkk_now}</b> | Regime: <b>{regime}</b>',
        f'',
        f'NAV: <b>${new_nav:,.0f}</b> | Return: <b>{since_inc:+.1f}%</b>  |  MTD: <b>{mtd_port_reb:+.1f}%</b>',
        f'Alpha vs QQQ — Since inception: <b>{excess_inc:+.1f}%</b>  |  MTD: <b>{mtd_excess_reb:+.1f}%</b>',
        f'{cagr_line} | {sharpe_line} | MaxDD: {max_dd_pct:.1f}%',
        f'',
        f'<b>{"PORTFOLIO (" if init else "NEW PORTFOLIO ("}{len(new_positions)} stocks | {deployed*100:.0f}% deployed)</b>',
        f'{"Ticker":<7} {"Wt":>5}  {"Cost":>8}  {"P&amp;L%":>6}',
    ]
    for _, row in passed.sort_values('weight', ascending=False).iterrows():
        tkr  = row['ticker']
        pos  = new_positions[tkr]
        cost = pos['cost_basis']
        cur  = float(row['close'])
        pnl  = (cur / cost - 1) * 100
        lines.append(f'{tkr:<7} {row["weight"]*100:>4.1f}%  ${cost:>7.2f}  {pnl:>+5.1f}%')

    # ADDED / REMOVED — init: ADDED=all 15, REMOVED=-
    if added:
        lines.append(f'\n<b>ADDED ({len(added)}):</b> ' + ', '.join(sorted(added)))
    if removed and not init:
        parts = []
        for tkr in sorted(removed):
            ex = next((r for r in this_exits if r['ticker'] == tkr), None)
            if ex:
                s = '+' if ex['realized_usd'] >= 0 else ''
                parts.append(f'{tkr} ({s}{ex["pnl_pct"]}%  {s}${ex["realized_usd"]:,.0f})')
            else:
                parts.append(tkr)
        lines.append(f'<b>REMOVED ({len(removed)}):</b> ' + ', '.join(parts))
    else:
        lines.append(f'<b>REMOVED:</b> -')

    if this_realized != 0:
        s = '+' if this_realized >= 0 else ''
        lines.append(f'\nRealized P&amp;L this rebalance: <b>{s}${this_realized:,.0f}</b>')
    if total_realized != 0:
        s = '+' if total_realized >= 0 else ''
        lines.append(f'Cumulative realized: <b>{s}${total_realized:,.0f}</b>')

    lines.append(f'\nNext rebalance: <b>{next_me}</b>')
    lines.append(f'\n─ AlphaAbsolute-US ─')
    tg_send('\n'.join(lines))
    print(f'=== Rebalance complete. NAV=${new_nav:,.0f} ===')
    return new_state


# ── MODE: DAILY UPDATE ────────────────────────────────────────────────────────
def run_weekly_regime_check(now=None):
    """Once a week is complete, move exposure to 100% / 50% if IWM crossed its MA200.

    Same rule as the backtest overlay (approved by CIO 2026-12-25). The current side is
    read from actual exposure, so no extra state is kept and a re-run cannot trade twice.
    """
    state = load_state()
    if not state or not state.get('positions'):
        return
    now = now or datetime.now(BKK)
    positions = state['positions']
    data = fetch_many(list(positions) + ['IWM'], days=HISTORY_DAYS, min_len=2)
    missing = [t for t in list(positions) + ['IWM'] if t not in data]
    if missing:
        raise RuntimeError(f'[WEEKLY] no prices for {missing}; not changing exposure')

    iwm = data['IWM'][0]
    ma200 = iwm.rolling(200, min_periods=150).mean()
    # Last close of a finished week: earlier weeks, or this week once it is the weekend.
    iso_now = tuple(now.isocalendar()[:2])
    done = [d for d in iwm.index if tuple(d.isocalendar()[:2]) < iso_now or now.weekday() >= 5]
    if not done or done[-1].strftime('%Y-%m-%d') < state.get('last_rebalance', ''):
        return
    bull = bool(iwm[done[-1]] > ma200[done[-1]])

    prices = {t: float(data[t][0].iloc[-1]) for t in positions}
    mv = sum(float(p['shares']) * prices[t] for t, p in positions.items())
    cash = float(state.get('cash', 0))
    nav = mv + cash
    was_bull = cash / nav < 0.25
    if bull == was_bull:
        return

    today = now.strftime('%Y-%m-%d')
    target = 1.0 if bull else 0.5
    scale = min(target * nav / mv, (mv + cash / (1 + COST_HALF)) / mv)
    log = list(state.get('realized_pnl', []))
    for t, pos in positions.items():
        old_sh, cost = float(pos['shares']), float(pos['cost_basis'])
        new_sh = round(old_sh * scale, 4)
        delta = new_sh - old_sh
        if delta < 0:
            exit_px = prices[t] * (1 - COST_HALF)
            cash += -delta * exit_px
            log.append({'date': today, 'ticker': t, 'shares_sold': round(-delta, 4), 'cost': cost,
                        'exit_px': round(exit_px, 4), 'realized_usd': round(-delta * (exit_px - cost), 2),
                        'pnl_pct': round((exit_px / cost - 1) * 100, 2), 'type': 'partial_sell'})
        else:
            buy_px = prices[t] * (1 + COST_HALF)
            cash -= delta * buy_px
            pos['cost_basis'] = round((old_sh * cost + delta * buy_px) / new_sh, 4)
        pos['shares'] = new_sh

    state['cash'] = round(cash, 2)
    state['nav'] = round(cash + sum(float(p['shares']) * prices[t] for t, p in positions.items()), 2)
    state['regime'] = 'BULL' if bull else 'BEAR'
    state['realized_pnl'] = log
    save_state(state)
    action = 'ซื้อคืนเป็นลงทุน 100%' if bull else 'ขายครึ่งหนึ่ง เหลือลงทุน 50%'
    tg_send(f'<b>[US] ปรับขนาดพอร์ต {today}</b>\n'
            f'IWM {iwm[done[-1]]:.2f} {"เหนือ" if bull else "ต่ำกว่า"}เส้น 200 วัน ({ma200[done[-1]]:.2f})\n'
            f'{action} ({len(positions)} ตัว) | NAV ${state["nav"]:,.0f}')


def run_daily():
    state = load_state()
    if not state:
        print('No state — running init...'); run_init(); return

    positions = state.get('positions', {})
    if not positions:
        print('No positions'); return

    today    = datetime.now(BKK).strftime('%Y-%m-%d')
    bkk_now  = datetime.now(BKK).strftime('%d %b %Y %H:%M')

    fetch_tkrs = list(positions.keys()) + ['QQQ', 'IWM']
    print(f'Fetching {len(fetch_tkrs)} prices (TV primary → Tiingo → Yahoo)...')

    # Step A: TradingView — 1 POST for all tickers, no rate limit concern
    tv_all = fetch_tv_us_prices(fetch_tkrs)
    print(f'  TV OK: {sum(1 for t in fetch_tkrs if t in tv_all)}/{len(fetch_tkrs)}')

    # Step B: Tiingo fallback for any TV misses
    tv_missing = [t for t in fetch_tkrs if t not in tv_all]
    tiingo_prices = {}
    if tv_missing:
        print(f'  Tiingo fallback for: {tv_missing}')
        for t in tv_missing:
            px = fetch_tiingo_price(t)
            if px is not None:
                tiingo_prices[t] = px
            time.sleep(0.2)
        print(f'  Tiingo OK: {len(tiingo_prices)}/{len(tv_missing)}')

    # Step C: Yahoo last resort for anything still missing
    still_missing = [t for t in fetch_tkrs if t not in tv_all and t not in tiingo_prices]
    data_dict = {}
    if still_missing:
        print(f'  Yahoo last resort for: {still_missing}')
        data_dict = fetch_many(still_missing, days=10, threads=8, min_len=2)

    # IWM regime — read MA200 from ohlcv.db (no network required on Actions)
    iwm_px = tv_all.get('IWM') or tiingo_prices.get('IWM')
    if iwm_px:
        iwm_db = fetch_from_db(['IWM'], days=300)
        if 'IWM' in iwm_db:
            iwm_full = iwm_db['IWM'][0]
            bull = bool(iwm_full.iloc[-1] > iwm_full.rolling(200, min_periods=150).mean().iloc[-1])
        else:
            # fallback: try Yahoo, then prior state
            iwm_full_data = fetch_many(['IWM'], days=300)
            if 'IWM' in iwm_full_data:
                iwm_full = iwm_full_data['IWM'][0]
                bull = bool(iwm_full.iloc[-1] > iwm_full.rolling(200, min_periods=150).mean().iloc[-1])
            else:
                bull = state.get('regime', 'BULL') == 'BULL'
    else:
        bull = state.get('regime', 'BULL') == 'BULL'

    # Assemble raw prices: TV primary → Tiingo → Yahoo → cost_basis last resort
    raw_prices = {}
    for tkr in positions:
        if tkr in tv_all:
            raw_prices[tkr] = tv_all[tkr]
        elif tkr in tiingo_prices:
            raw_prices[tkr] = tiingo_prices[tkr]
        else:
            td = data_dict.get(tkr)
            if td:
                raw_prices[tkr] = float(td[0].iloc[-1])
            else:
                cost = float(positions[tkr]['cost_basis'])
                raw_prices[tkr] = cost
                print(f'  [WARN] {tkr}: all price sources failed — using cost_basis ${cost:.2f}')

    total_mkt = float(state.get('cash', 0))
    pos_rows  = []
    for tkr, pos in positions.items():
        cur_px  = raw_prices.get(tkr) or float(pos['cost_basis'])
        shares  = float(pos['shares'])
        cost    = float(pos['cost_basis'])
        mkt     = shares * cur_px
        pnl_pct = (cur_px / cost - 1) * 100
        pnl_usd = mkt - shares * cost
        total_mkt += mkt
        pos_rows.append({
            'ticker': tkr, 'cur_px': cur_px, 'cost': cost,
            'mkt': mkt, 'pnl_pct': pnl_pct, 'pnl_usd': pnl_usd,
            'weight_act': 0,
        })

    nav = total_mkt
    for r in pos_rows:
        r['weight_act'] = r['mkt'] / nav * 100 if nav > 0 else 0
    pos_rows.sort(key=lambda r: r['mkt'], reverse=True)

    # Update peak NAV
    peak_nav = max(float(state.get('peak_nav', nav)), nav)
    max_dd   = (nav / peak_nav - 1) * 100

    # QQQ — always use EOD close from DB (regular-session only, consistent with inception)
    # TV after-hours prices cause inception mismatch; DB is the ground truth
    qqq_inc  = float(state.get('qqq_inception', 0))
    _qqq_db  = fetch_from_db(['QQQ'], days=5)
    qqq_now  = float(_qqq_db['QQQ'][0].iloc[-1]) if (_qqq_db and 'QQQ' in _qqq_db) else (tv_all.get('QQQ') or qqq_inc)
    qqq_ret  = (qqq_now / qqq_inc - 1) * 100 if qqq_inc > 0 else 0

    # NAV history + metrics
    inc_nav  = float(state.get('inception_nav', START_NAV))
    inc_date = state.get('inception_date', today)
    since_inc = (nav / inc_nav - 1) * 100

    nav_history = dict(state.get('nav_history', {}))
    # On inception day: lock NAV = inception_nav to avoid API re-fetch noise
    if today == inc_date:
        nav       = inc_nav          # $1,000,000 exactly
        daily_chg = 0.0
        since_inc = 0.0
        # NAV locked to inception on day 0; unrealized spread cost is now consistent with NAV
    else:
        prev_dates = [d for d in sorted(nav_history.keys()) if d < today]
        if prev_dates:
            prev_nav  = nav_history[prev_dates[-1]]
            daily_chg = (nav / prev_nav - 1) * 100
        else:
            daily_chg = 0.0

    nav_history[today] = round(nav, 2)

    if qqq_now and qqq_now != qqq_inc:
        qqq_nav_history = dict(state.get('qqq_nav_history', {}))
        qqq_nav_history[today] = qqq_now
        qqq_nav_history = dict(sorted(qqq_nav_history.items()))  # keep chronological
    else:
        qqq_nav_history = state.get('qqq_nav_history', {})

    metrics  = compute_metrics(nav_history, inc_nav, inc_date)
    cagr_pct = metrics['cagr'] * 100
    sharpe   = metrics['sharpe']  # None if < 63 trading days

    # Realized P&L
    realized_log   = state.get('realized_pnl', [])
    total_realized = sum(r['realized_usd'] for r in realized_log)
    unrealized_pnl = sum(r['pnl_usd'] for r in pos_rows)
    total_pnl      = unrealized_pnl + total_realized

    # since_inc = NAV vs inception cash (includes all spread costs paid at rebalances)
    excess_ret = since_inc - qqq_ret  # honest excess: portfolio paid spread, QQQ did not

    # MTD: portfolio return from first trading day of current month
    cur_month_prefix = today[:7]  # 'YYYY-MM'
    mtd_dates = sorted(d for d in nav_history if d.startswith(cur_month_prefix) and d <= today)
    if len(mtd_dates) >= 2:
        mtd_nav_start = nav_history[mtd_dates[0]]
        mtd_port = (nav / mtd_nav_start - 1) * 100
    elif mtd_dates:
        mtd_port = 0.0  # only one day this month
    else:
        mtd_port = since_inc  # fallback: use since inception
    # qqq_nav_history already set above (updated with today's QQQ close)
    # Do NOT re-read from state here — that overwrites today's entry before save
    mtd_qqq_dates = sorted(d for d in qqq_nav_history if d.startswith(cur_month_prefix) and d <= today)
    if len(mtd_qqq_dates) >= 1 and qqq_now:
        mtd_qqq_start = qqq_nav_history[mtd_qqq_dates[0]]
        mtd_qqq = (qqq_now / mtd_qqq_start - 1) * 100
    else:
        mtd_qqq = 0.0
    mtd_excess = mtd_port - mtd_qqq

    # Suppress CAGR < 90 calendar days (institutional standard)
    n_trading_days = len([d for d in nav_history if d <= today])
    n_cal_days     = (datetime.strptime(today, '%Y-%m-%d') -
                      datetime.strptime(inc_date, '%Y-%m-%d')).days
    show_cagr = n_cal_days >= 90

    # Save state
    state.update({
        'nav': round(nav, 2),
        'nav_history': nav_history,
        'qqq_nav_history': qqq_nav_history,
        'peak_nav': peak_nav,
        'regime': 'BULL' if bull else 'BEAR',
    })
    save_state(state)

    # ── Telegram ──────────────────────────────────────────────────────────────
    regime_str = 'BULL' if bull else 'BEAR'
    cash_pct   = float(state.get('cash', 0)) / nav * 100 if nav > 0 else 0
    pnl_sign   = '+' if since_inc >= 0 else ''

    # Next rebalance date
    bkk_dt   = datetime.now(BKK)
    last_day = calendar.monthrange(bkk_dt.year, bkk_dt.month)[1]
    me_date  = datetime(bkk_dt.year, bkk_dt.month, last_day).strftime('%d %b %Y')
    days_left = last_day - bkk_dt.day

    cagr_str   = f'CAGR: <b>{cagr_pct:+.1f}%</b>' if show_cagr else 'CAGR: <b>N/A (&lt;90d)</b>'
    sharpe_str = f'Sharpe: {sharpe:.2f}' if sharpe is not None else 'Sharpe: N/A (&lt;63d)'

    lines = [
        f'<b>[US] AlphaAbsolute-US  |  {bkk_now}</b>',
        f'Regime: <b>{regime_str}</b> | Cash: {cash_pct:.0f}%',
        f'',
        f'<b>NAV: ${nav:,.0f}</b>  ({daily_chg:+.1f}% today)',
        f'<code>{"":10} {"Port":>7}  {"QQQ":>7}  {"Alpha":>7}</code>',
        f'<code>{"Since inc":10} {pnl_sign+f"{since_inc:.1f}%":>7}  {qqq_ret:>+6.1f}%  {excess_ret:>+6.1f}%</code>  <i>({datetime.strptime(inc_date, "%Y-%m-%d").strftime("%d %b %Y")})</i>',
        f'<code>{"MTD":10} {mtd_port:>+6.1f}%  {mtd_qqq:>+6.1f}%  {mtd_excess:>+6.1f}%</code>',
        f'{cagr_str} | {sharpe_str} | MaxDD: {max_dd:.1f}%',
        f'',
        f'<b>Holdings ({len(pos_rows)} stocks)</b>',
        f'{"Ticker":<7} {"Wt%":>4}  {"Cost":>7}  {"Price":>7}  {"P&amp;L%":>6}',
        f'{"─"*46}',
    ]
    for r in pos_rows:
        icon = '' if r['pnl_pct'] >= 0 else ''
        lines.append(
            f'{icon}{r["ticker"]:<6} {r["weight_act"]:>4.1f}%  '
            f'${r["cost"]:>7.2f}→${r["cur_px"]:>7.2f}  {r["pnl_pct"]:>+5.1f}%'
        )

    pnl_s = '+' if total_pnl >= 0 else ''
    unr_s = '+' if unrealized_pnl >= 0 else ''
    rea_s = '+' if total_realized >= 0 else ''
    lines.append(f'{"─"*46}')
    lines.append(f'Unrealized: {unr_s}${unrealized_pnl:,.0f}')
    if total_realized != 0:
        lines.append(f'Realized:   {rea_s}${total_realized:,.0f}')
    lines.append(f'<b>Total P&amp;L: {pnl_s}${total_pnl:,.0f}</b>')

    if days_left <= 3:
        lines.append(f'\n<b>Rebalance on {me_date} ({days_left}d)</b>')
    else:
        lines.append(f'\nNext rebalance: {me_date}')
    lines.append(f'\n─ AlphaAbsolute-US ─')

    if os.environ.get('TELEGRAM_MUTE') != '1':
        tg_send('\n'.join(lines))
    sh_str   = f'{sharpe:.2f}' if sharpe is not None else 'N/A'
    cagr_str2 = f'{cagr_pct:+.1f}%' if show_cagr else 'N/A'
    print(f'Daily done. NAV=${nav:,.0f} | {since_inc:+.1f}% since inception | CAGR={cagr_str2} | Sh={sh_str} | DD={max_dd:.1f}%')


# ── MAIN ──────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['daily', 'rebalance', 'init'], default='daily')
    args = parser.parse_args()
    print(f'[{datetime.now(BKK).strftime("%Y-%m-%d %H:%M")} BKK] mode={args.mode}')

    if args.mode == 'init':
        run_init()
    elif args.mode == 'rebalance':
        run_rebalance()
    elif args.mode == 'daily':
        state   = load_state()
        bkk_dt  = datetime.now(BKK)
        # Rebalance on the 1st trading day of the new month (day=1, or day=2/3 if Mon/Tue
        # after a weekend). This ensures ohlcv.db has prior month-end close available.
        # Running on last day of month (old logic) used T-1 close → cost_basis was off by 1 day.
        last_rebalance = (state or {}).get('last_rebalance', '')
        last_reb_month = last_rebalance[:7] if last_rebalance else ''   # 'YYYY-MM'
        this_month     = bkk_dt.strftime('%Y-%m')
        prev_month     = (bkk_dt.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
        # Fire on the first weekday run that finds no rebalance for this month yet.
        # Requiring last_reb_month == prev_month (and day <= 3) stopped rebalancing
        # for good after one missed month.
        rebalance_due = (
            bkk_dt.weekday() < 5 and          # Mon–Fri
            last_reb_month < this_month        # covers missed months too
        )
        if state is None:
            run_init()
        elif rebalance_due:
            print(f'Rebalance due for {this_month} (last: {last_rebalance or "never"}) — running at latest closes...')
            run_rebalance()
        else:
            run_weekly_regime_check()
            run_daily()
