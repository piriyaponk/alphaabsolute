"""Temporary: the >=$5B rule applied properly, with a market cap for every name (Yahoo quote, as in 14b)."""
import json, time, requests, numpy as np, pandas as pd
src = open('probe/refresh_test.py').read().split("ALL = [t for t in have")[0]; exec(src)
base_w = None
ALL = sorted(t for t in have if t not in ('SPY', 'QQQ', 'IWM')); SH = {}; J = {}
for e in ('nasdaq', 'nyse', 'amex'):
    for z in requests.get(f'https://raw.githubusercontent.com/rreichel3/US-Stock-Symbols/main/{e}/{e}_full_tickers.json', timeout=60).json():
        try: m, q_ = float(z['marketCap'] or 0), float(z['lastsale'].strip('$').replace(',', ''))
        except (ValueError, AttributeError): continue
        if m > 0 and q_ > 0: J[z['symbol'].replace('/', '-')] = m / q_
MC, b0 = g['MC'], g['base']; chk = np.array([J[t] * b0[t] / MC[t] for t in MC if t in J and t in have and b0[t] == b0[t]])
for t in ALL:
    if t in MC and b0[t] > 0: SH[t] = MC[t] / b0[t]
    elif t in J: SH[t] = J[t]
print(f'\nshares for {len(SH)} of {len(ALL)}, original list {len(set(OLD) & set(SH))} | cross-check vs the 2026-08-31 file on {len(chk)} names: median {np.median(chk):.2f}, 10-90% {np.percentile(chk,10):.2f}-{np.percentile(chk,90):.2f}')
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
