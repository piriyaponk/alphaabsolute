"""Temporary: same picks, different weighting. Uses the committed audit_universe.py for data and engine."""
import numpy as np, pandas as pd
p = 'scripts/backtest/aa_us/audit_universe.py'; src = open(p).read().split("print('PC RECORD'")[0]
g = {'__file__': __import__('os').path.abspath(p), '__name__': 'x'}; exec(compile(src, p, 'exec'), g)
base = g['weights']; rv, lr, sl, ME, bull, pick, live = (g[k] for k in ('rv', 'lr', 'sl', 'ME', 'bull', 'pick', 'live'))
def inp(d, tk):
    v = np.array([max(x if x == x else .3, .01) for x in rv.loc[d, tk]]); X = lr.loc[:d, tk].tail(252); m = sl.loc[:d].tail(252)
    b = np.array([np.clip(X[t].cov(m) / m.var(), .3, 4) if X[t].notna().sum() >= 252 else 1. for t in tk]); return v, b
def livew(d, tk, e, blank=False):       # vp_weights in v4_paper_trader.py
    v, b = inp(d, tk); mw = np.minimum(.18, .12 / np.maximum(b, .5))
    if mw.sum() < e: mw = mw * (e / mw.sum())
    w = 1 / v; w /= w.sum()
    for _ in range(200):
        ov = w > mw
        if not ov.any(): break
        x = (w[ov] - mw[ov]).sum(); w[ov] = mw[ov]
        if ov.all(): break
        w[~ov] += x * w[~ov] / w[~ov].sum()
    return w * e
full = lambda d, tk, e, blank=False: (lambda w: w / w.sum() * e)(livew(d, tk, 1.))
eq = lambda d, tk, e, blank=False: np.full(len(tk), e / len(tk))
nocap = lambda d, tk, e, blank=False: (lambda w: w / w.sum() * e)(1 / inp(d, tk)[0])
U = {'S&P+NDX then': g['U_100'], 'old list, qualified then': g['U_fix'], 'old list (hindsight)': g['U_old']}
for n, u in U.items():
    R = []
    for d in ME:
        tk = pick(d, u(d), bool(bull[d]))
        if not tk: continue
        e = 1. if bull[d] else .5; v, b = inp(d, tk); caps = np.minimum(.18, .12 / np.maximum(b, .5)).sum()
        R.append((bool(bull[d]), caps < 1, base(d, tk, e).sum(), livew(d, tk, e).sum(), abs(base(d, tk, e) - livew(d, tk, e)).max(), b.mean()))
    R = pd.DataFrame(R, columns=['bull', 'caps<100%', 'invested_backtest', 'invested_live', 'maxdiff', 'beta'])
    print(n); print(R.groupby('bull').agg(months=('beta', 'size'), caps_short=('caps<100%', 'mean'), bt=('invested_backtest', 'mean'), bt_min=('invested_backtest', 'min'), live=('invested_live', 'mean'), live_min=('invested_live', 'min'), maxdiff=('maxdiff', 'max'), beta=('beta', 'mean')).round(3).to_string())
    for k, f in (('backtest weights', base), ('live-code weights', livew), ('same, always 100/50% invested', full), ('vol parity, no caps', nocap), ('equal weight', eq)):
        g['weights'] = f; live(u, f'{n[:22]} | {k}')
