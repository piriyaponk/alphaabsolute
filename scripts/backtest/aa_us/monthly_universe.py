"""The original universe rule applied honestly: the list is remade on every rebalance date.

Rule: S&P 500 members then + US stocks with market cap >= $5B then. Data and engine: audit_universe.py.
Market cap then = today's share count x price then (estimate). Expected: expected_monthly_universe.txt
"""
import json, os
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
SNAP = json.loads((HERE / 'us_shares_2026-12-25.json').read_text())
src = (HERE / 'audit_universe.py').read_text().split("print('PC RECORD'")[0]     # loading + engine, not its report
a = "| NAS | {'SPY'"; assert src.count(a) == 1; src = src.replace(a, "| NAS | EXTRA | {'SPY'")
g = {'__file__': str(HERE / 'audit_universe.py'), '__name__': 'engine', 'EXTRA': set(SNAP['names'])}; exec(compile(src, 'audit_universe.py', 'exec'), g)
C, F, pick, have, OLD, sph, live, rv, lr, sl, ME, bull, MC, base = (g[k] for k in 'C F pick have OLD sph live rv lr sl ME bull MC base'.split())
original_weights = g['weights']
def live_weights(d, tk, e, blank=False):        # vp_weights() in v4_paper_trader.py
    v = np.array([max(x if x == x else .3, .01) for x in rv.loc[d, tk]]); X = lr.loc[:d, tk].tail(252); m = sl.loc[:d].tail(252)
    b = np.array([np.clip(X[t].cov(m) / m.var(), .3, 4) if X[t].notna().sum() >= 252 else 1. for t in tk]); mw = np.minimum(.18, .12 / np.maximum(b, .5))
    if mw.sum() < e: mw = mw * (e / mw.sum())
    w = 1 / v; w /= w.sum()
    for _ in range(200):
        ov = w > mw
        if not ov.any(): break
        x = (w[ov] - mw[ov]).sum(); w[ov] = mw[ov]
        if ov.all(): break
        w[~ov] += x * w[~ov] / w[~ov].sum()
    return w * e
ALL = {t for t in have if t not in ('SPY', 'QQQ', 'IWM')}
SH = {t: MC[t] / base[t] if t in MC and base[t] > 0 else SNAP['shares'].get(t) for t in sorted(ALL)}
sh = pd.Series({t: v for t, v in SH.items() if v}, dtype=float)
def big(d, pool): c = C.loc[d, sh.index] * sh / 1e9; return set(c.index[c >= 5]) & pool
U = {'A list of 2026-08-31 for every year (hindsight)': lambda d: OLD,
     'B same list, name must qualify on the day': lambda d: (set(OLD) & set(sph(d))) | big(d, set(OLD)),
     'C list remade every month from all US stocks': lambda d: (ALL & set(sph(d))) | big(d, ALL)}
print(f'\nshare counts for {len(sh)} of {len(ALL)} names')
print('--- original method and weights')
for k, u in U.items(): g['orig'](u, True, k)
print('--- as traded live: live weights, next-open fill, daily marking, fee on traded money')
g['weights'] = live_weights; g['line'](g['RET']['QQQ'].loc[ME[0]:].iloc[1:], 'QQQ')
for k, u in U.items(): live(u, k)
for off in (5, 10, 15): live(U['C list remade every month from all US stocks'], f'C, rebalanced {off} sessions later', off=off)
print('names on list C:', {str(d.date()): len(U['C list remade every month from all US stocks'](d)) for d in ME[::24]})
