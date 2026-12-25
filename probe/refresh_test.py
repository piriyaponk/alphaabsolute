"""Temporary: lists knowable at the time, refreshed at different speeds. Live-code weights, next-open fills, daily marking."""
import json, os, numpy as np, pandas as pd
EXTRA = set(json.load(open('probe/ci_universe.json'))['tickers'])
p = 'scripts/backtest/aa_us/audit_universe.py'; src = open(p).read().split("print('PC RECORD'")[0]
a = "| NAS | {'SPY'"; assert src.count(a) == 1; src = src.replace(a, "| NAS | EXTRA | {'SPY'")
g = {'__file__': os.path.abspath(p), '__name__': 'x', 'EXTRA': EXTRA}; exec(compile(src, p, 'exec'), g)
C, F, LIVE, adtv, bull, pick, prev, have, OLD, sph, live, rv, lr, sl, ME, cal = (g[k] for k in 'C F LIVE adtv bull pick prev have OLD sph live rv lr sl ME cal'.split())
def livew(d, tk, e, blank=False):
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
g['weights'] = livew
ALL = [t for t in have if t not in ('SPY', 'QQQ', 'IWM')]; cache = {}
def top(d, n):
    if (d, n) not in cache: cache[d, n] = list(adtv.loc[d, ALL].where(LIVE.loc[d, ALL]).nlargest(n).index)
    return cache[d, n]
def asof(d, months):            # last refresh date on or before d
    q = [m for m in pd.date_range('2016-01-01', d + pd.offsets.MonthEnd(0), freq='ME') if m.month in months and prev(m) <= d]; return prev(q[-1])
SP = {'every month': range(1, 13), 'quarterly': (3, 6, 9, 12), 'yearly Dec': (12,), 'yearly Mar': (3,), 'yearly Jun': (6,), 'yearly Sep': (9,)}
print('\n== QQQ and refresh speed (N most traded at the refresh date, used until the next refresh)'); g['line'](g['RET']['QQQ'].loc[ME[0]:].iloc[1:], 'QQQ')
for n in (500, 1000, 1500):
    for k, m in SP.items(): live(lambda d: top(asof(d, m), n), f'top {n}, {k}')
print('\n== same without GME')
for n in (500, 1000):
    for k in ('every month', 'yearly Dec', 'yearly Jun'): live(lambda d: [t for t in top(asof(d, SP[k]), n) if t != 'GME'], f'top {n}, {k}, no GME')
print('\n== real index members and the $5B rule, frozen for a year')
for k in ('every month', 'yearly Dec', 'yearly Jun'):
    live(lambda d: g['U_100'](asof(d, SP[k])), f'S&P+NDX, {k}'); live(lambda d: g['U_fix'](asof(d, SP[k])), f'old list rule >=$5B, {k}')
print('\n== every month, but only stocks with a price for 1 / 2 / 3+ years'); first = C.notna().idxmax()
for y in (1.5, 2, 3): live(lambda d: [t for t in top(d, 1000) if (d - first[t]).days > 365 * y or first[t] <= cal[5]], f'top 1000 monthly, listed > {y}y')
print('\n== where monthly and yearly lists differ (top 1000)')
D = []
for d, x in zip(ME[:-1], ME[1:]):
    b = bool(bull[d]); A, B = pick(d, top(d, 1000), b), pick(d, top(asof(d, (12,)), 1000), b); r = lambda k: (F.loc[x, k] / F.loc[d, k] - 1)
    for t in set(A) | set(B): D.append((d.year, t, t in A, t in B, float(F.at[x, t] / F.at[d, t] - 1)))
D = pd.DataFrame(D, columns=['y', 't', 'mon', 'yr', 'r'])
for n, z in (('both', D[D.mon & D.yr]), ('monthly only (new to the list)', D[D.mon & ~D.yr]), ('yearly only', D[D.yr & ~D.mon])): print(f"{n:32s} buys {len(z):5d} avg {z.r.mean()*100:6.2f}% median {z.r.median()*100:6.2f}% | without best 5: {z.r.sort_values()[:-5].mean()*100:.2f}% | top: {[(t, y, round(v*100)) for t, y, v in z.nlargest(5, 'r')[['t','y','r']].values]}")
print('END')
