"""Temporary: is the fee right? Original names-changed fee vs fee on money really traded, and fee sensitivity."""
s = open('probe/mcap_test.py').read().split("print('--- original monthly method")[0]; exec(s)
UU = {'A original list': UU['A original list, no check'], 'B original list >=$5B then': UU['B original list, >=$5B or S&P on the day'], 'C all US >=$5B then': UU['C ALL US names, >=$5B or S&P on the day'], 'D S&P+NDX then': g['U_100'], 'E top 500 traded then': lambda d: list(adtv.loc[d, ALL].where(LIVE.loc[d, ALL]).nlargest(500).index)}
M = pd.date_range('2017-01-01', '2026-08-20', freq='ME'); yrs = (pd.Timestamp('2026-08-20') - pd.Timestamp('2017-01-01')).days / 365.25
print('\n== 1. original monthly method')
for k, u in UU.items():
    old = pd.Series(dtype=float); G, FN, TR = [], [], []
    for me, ne in zip(M[:-1], M[1:]):
        d, x = prev(me), prev(ne); b = bool(bull[d]); tk = pick(d, u(d), b); w = pd.Series(W0(d, tk, 1. if b else .5), index=tk) if tk else pd.Series(dtype=float)
        TR.append(float(w.sub(old, fill_value=0).abs().sum())); n, o = set(w.index), set(old.index); FN.append(.0015 * len(n ^ o) / max(len(n | o), 1) if tk else 0)
        r = (F.loc[x, w.index] / F.loc[d, w.index] - 1).astype(float); q_ = float((w * r).sum()); G.append(q_); old = w * (1 + r) / (1 + q_)
    G, FN, TR = map(np.array, (G, FN, TR)); c = lambda f: (np.prod(1 + G - f) ** (1 / yrs) - 1) * 100
    print(f'{k:28s} no fee {c(0):.2f}% | as coded {c(FN):.2f}% | 0.15% on traded money {c(TR*.00075):.2f}% | fee/yr as coded {FN.sum()/yrs*100:.2f}%, on traded {TR.sum()/yrs*.075:.2f}% | round trips/yr {TR.sum()/yrs/2:.1f}')
print('\n== 2. live-code weights, next open, fee on traded money, by round-trip cost'); g['weights'] = livew; g['line'](g['RET']['QQQ'].loc[ME[0]:].iloc[1:], 'QQQ')
for k in ('B original list >=$5B then', 'C all US >=$5B then', 'D S&P+NDX then', 'E top 500 traded then'):
    for c in (0, .0015, .003, .005, .01): live(UU[k], f'{k} | {c*100:.2f}%', cost=c)
print('END')
