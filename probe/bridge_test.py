"""Temporary: where do the 60% come from? Trade-level attribution and before/after-list-date test."""
import json, os, numpy as np, pandas as pd
EXTRA = set(json.load(open('probe/ci_universe.json'))['tickers'])
p = 'scripts/backtest/aa_us/audit_universe.py'; src = open(p).read().split("print('PC RECORD'")[0]
a = "| NAS | {'SPY'"; assert src.count(a) == 1; src = src.replace(a, "| NAS | EXTRA | {'SPY'")
g = {'__file__': os.path.abspath(p), '__name__': 'x', 'EXTRA': EXTRA}; exec(compile(src, p, 'exec'), g)
C, F, LIVE, adtv, bull, pick, weights, prev, have, OLD, MC, sph, base = (g[k] for k in 'C F LIVE adtv bull pick weights prev have OLD MC sph base'.split())
def run(U, end='2026-08-20'):
    """Original monthly method (month-end close to month-end close, 0.15% cost), holiday bug fixed."""
    M = pd.date_range('2017-01-01', end, freq='ME'); R = []; T = []; old = set()
    for me, ne in zip(M[:-1], M[1:]):
        d, x = prev(me), prev(ne); b = bool(bull[d]); tk = pick(d, U(d), b)
        if not tk: R.append((ne, 0.)); continue
        w = weights(d, tk, 1. if b else .5); r = (F.loc[x, tk] / F.loc[d, tk] - 1).values; n = set(tk)
        T += [(d, t, wi, ri, wi * ri) for t, wi, ri in zip(tk, w, r)]; R.append((ne, float((w * r).sum()) - .0015 * len(n ^ old) / len(n | old))); old = n
    return pd.Series(dict(R)), pd.DataFrame(T, columns=['d', 't', 'w', 'r', 'c'])
cagr = lambda s: ((1 + s).prod() ** (12 / len(s)) - 1) * 100
q = lambda s: cagr(pd.Series({ne: F.at[prev(ne), 'QQQ'] / F.at[prev(ne - pd.offsets.MonthEnd(1)), 'QQQ'] - 1 for ne in s.index}))
def est(d, t): return MC[t] * C.at[d, t] / base[t] / 1e9 if t in MC and t in have else np.nan
def ok(d, t): return t in sph(d) or (t in MC and est(d, t) >= 5)
s0, T = run(lambda d: OLD); T['ok'] = [ok(d, t) for d, t in zip(T.d, T.t)]; T['mc'] = [est(d, t) for d, t in zip(T.d, T.t)]
print(f'\n== 1. original list: CAGR {cagr(s0):.1f}% QQQ {q(s0):.1f}%'); 
for k, x in T.groupby('ok'): print('qualified then' if k else 'NOT qualified then', f'| buys {len(x)} | avg monthly return per buy {x.r.mean()*100:.2f}% | median {x.r.median()*100:.2f}% | sum of contributions {x.c.sum()*100:.0f} pts')
print('\n== 2. 15 largest single-month gains'); 
for i, x in T.nlargest(15, 'c').iterrows(): print(f"{x.d.date()} {x.t:5s} +{x.r*100:.0f}% next month | weight {x.w*100:.1f}% | +{x.c*100:.1f} pts | est. mkt cap then ${x.mc:.1f}B | qualified then: {'yes' if x.ok else 'NO'}")
by = T.groupby('t').c.sum().sort_values(ascending=False)
print('\n== 3. original list without its best stocks (list still from 2026)')
for n in (1, 5, 10, 20): s, _ = run(lambda d: [t for t in OLD if t not in set(by.index[:n])]); print(f'minus top {n}: CAGR {cagr(s):.1f}%')
s, T2 = run(g['U_fix']); print(f'\n== 4. only names qualified on the day: CAGR {cagr(s):.1f}%'); by2 = T2.groupby('t').c.sum().sort_values(ascending=False)
for n in (1, 5, 10): s, _ = run(lambda d: [t for t in g['U_fix'](d) if t not in set(by2.index[:n])]); print(f'minus top {n}: CAGR {cagr(s):.1f}%')
print('\n== 5. same rules, list = 1,000 most traded names on ONE date, used for all years'); ALL = [t for t in have if t not in ('SPY', 'QQQ', 'IWM')]
for X in ('2019-12-31', '2020-12-31', '2021-12-31', '2022-12-31', '2023-12-31', '2024-12-31', '2026-08-31'):
    X = prev(pd.Timestamp(X)); L = list(adtv.loc[X, ALL].where(LIVE.loc[X, ALL]).nlargest(1000).index); s, _ = run(lambda d: L, end='2026-12-01'); lo, hi = s[s.index <= X + pd.offsets.MonthEnd(0)], s[s.index > X + pd.offsets.MonthEnd(0)]
    print(f"list of {X.date()} | before: CAGR {cagr(lo):6.1f}% (QQQ {q(lo):5.1f}%) {len(lo)}m | after: CAGR {cagr(hi):6.1f}% (QQQ {q(hi):5.1f}%) {len(hi)}m")
s, _ = run(lambda d: list(adtv.loc[d, ALL].where(LIVE.loc[d, ALL]).nlargest(1000).index), end='2026-12-01'); print(f'list remade every month: CAGR {cagr(s):.1f}% QQQ {q(s):.1f}%')
print('\n== 6. no strategy at all: equal weight of everything on the list with a price')
r = F.loc[[prev(m) for m in pd.date_range('2017-01-01', '2026-08-20', freq='ME')]]
for n, u in (('original list', lambda d: OLD), ('qualified then', g['U_fix']), ('S&P 500 members then', sph)):
    z = pd.Series({b: (r.loc[b, k] / r.loc[a_, k] - 1).mean() for a_, b in zip(r.index[:-1], r.index[1:]) for k in [[t for t in u(a_) if t in have and LIVE.at[a_, t]]]}); print(f'{n}: CAGR {cagr(z):.1f}%')
print('END')
