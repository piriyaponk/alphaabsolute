"""Temporary: the >=$5B rule applied properly, with a market cap for every name (Yahoo quote, as in 14b)."""
import json, time, requests, numpy as np, pandas as pd
src = open('probe/refresh_test.py').read().split("ALL = [t for t in have")[0]; exec(src)
base_w = None
S = requests.Session(); S.headers['User-Agent'] = 'Mozilla/5.0'; S.get('https://fc.yahoo.com', timeout=15); cr = S.get('https://query2.finance.yahoo.com/v1/test/getcrumb', timeout=15).text.strip()
ALL = sorted(t for t in have if t not in ('SPY', 'QQQ', 'IWM')); SH = {}
for i in range(0, len(ALL), 100):
    for _ in range(3):
        r = S.get('https://query2.finance.yahoo.com/v7/finance/quote', params={'symbols': ','.join(ALL[i:i+100]), 'crumb': cr, 'fields': 'marketCap,regularMarketPrice'}, timeout=20)
        if r.ok:
            for z in r.json()['quoteResponse']['result']:
                if z.get('marketCap') and z['symbol'] in C: SH[z['symbol']] = z['marketCap'] / float(F[z['symbol']].iloc[-1])
            break
        time.sleep(2)
MC, b0 = g['MC'], g['base']; chk = [(SH[t] * b0[t]) / MC[t] for t in MC if t in SH]
print(f'\nmarket cap for {len(SH)} of {len(ALL)} | vs the file of 2026-08-31: median ratio {np.median(chk):.2f}, 10-90% {np.percentile(chk,10):.2f}-{np.percentile(chk,90):.2f}')
sh = pd.Series(SH); cap = lambda d: (C.loc[d, sh.index] * sh / 1e9)
for t, d in (('TSLA', '2020-07-31'), ('APP', '2024-10-31'), ('GME', '2020-12-31'), ('QBTS', '2024-11-29'), ('RGTI', '2024-11-29'), ('NVDA', '2019-12-31')): print(t, d, f'est ${cap(pd.Timestamp(d)).get(t, np.nan):.1f}B')
def big(d, pool): c = cap(d); return set(c.index[c >= 5]) & pool
O, A = set(OLD), set(ALL); UU = {
 'A original list, no check': lambda d: OLD,
 'B original list, >=$5B or S&P on the day': lambda d: (O & set(sph(d))) | big(d, O),
 'C ALL US names, >=$5B or S&P on the day': lambda d: (A & set(sph(d))) | big(d, A)}
orig_w = {}; exec('def weights' + open('/'.join(g['__file__'].split('/')[-1:])).read().split('def weights')[1].split('def pick')[0], g, orig_w); W0 = orig_w['weights']
import types; W0 = types.FunctionType(W0.__code__, g, 'w0', W0.__defaults__)
print('--- original monthly method and original weights (compare with 60.9%)'); g['weights'] = W0
for k, u in UU.items(): g['orig'](u, True, k)
print('--- live-code weights, next-open fill, daily marking'); g['weights'] = livew; g['line'](g['RET']['QQQ'].loc[ME[0]:].iloc[1:], 'QQQ')
for k, u in UU.items():
    for off in (0, 5, 10, 15): live(u, f'{k} +{off}d', off=off)
n = [sum(1 for t in pick(d, OLD, bool(bull[d])) if t not in UU['B original list, >=$5B or S&P on the day'](d)) for d in ME[:-1]]; m = sum(len(pick(d, OLD, bool(bull[d]))) for d in ME[:-1]); print('original-list buys that did not qualify on the day:', sum(n), 'of', m)
print('END')
