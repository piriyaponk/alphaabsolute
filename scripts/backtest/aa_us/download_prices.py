"""Download prices.parquet for the untouched original scripts, same list, URL and adjustment as 01/14c_*.py."""
import json, os, time, hashlib, requests, numpy as np, pandas as pd
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
os.chdir(Path(__file__).parent); Path('original/data/backtest').mkdir(parents=True, exist_ok=True)
J = json.load(open('universe_tickers.json')); NEW = set(json.load(open('expansion_candidates.json'))['candidates'])
T = J['tickers']; S = int(pd.Timestamp('2015-01-01').timestamp()); E = int(pd.Timestamp('2026-08-28').timestamp()); why = {}
def get(t):
    for k in range(4):
        try:
            r = requests.get(f'https://query2.finance.yahoo.com/v8/finance/chart/{t}?period1={S}&period2={E}&interval=1d&events=history&includeAdjustedClose=true', headers={'User-Agent': 'Mozilla/5.0'}, timeout=25)
            if r.status_code == 404: why[t] = '404'; return None
            r.raise_for_status(); x = r.json()['chart']['result'][0]; q = x['indicators']['quote'][0]; a = x['indicators']['adjclose'][0]['adjclose']
            d = pd.DataFrame({'date': pd.to_datetime(x['timestamp'], unit='s').strftime('%Y-%m-%d'), 'ticker': t, **{c: q[c] for c in ('open', 'high', 'low', 'close', 'volume')}, 'adj': a}).dropna(subset=['close'])
            d = d[d['close'] > 0]; f = d['adj'] / d['close']
            if t in NEW:                                    # 14c: all prices adjusted, at least 100 rows
                if len(d) < 100: why[t] = f'{len(d)} rows'; return None
                for c in ('open', 'high', 'low'): d[c] = d[c] * f
            d['close'] = d['adj']                           # 01: close adjusted, high/low raw
            why.pop(t, None); return d.drop(columns='adj')
        except Exception as e: why[t] = type(e).__name__; time.sleep(1 + k)
with ThreadPoolExecutor(16) as ex: P = [d for d in ex.map(get, T) if d is not None]
D = pd.concat(P, ignore_index=True).drop_duplicates(['date', 'ticker']).sort_values(['ticker', 'date']).reset_index(drop=True)
D.to_parquet('original/data/backtest/prices.parquet', index=False)
h = hashlib.sha256(pd.util.hash_pandas_object(D, index=False).values.tobytes()).hexdigest()[:16]
print(f'pandas {pd.__version__} | loaded {D.ticker.nunique()} of {len(T)} | rows {len(D):,} | {D.date.min()}..{D.date.max()} | sha {h}'); print('missing', why)
