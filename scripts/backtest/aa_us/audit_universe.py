"""Reproduce 99b_yearly_results.py with its own ticker list, then fix one thing at a time. Prints only."""
import json, os, time, io, re, yaml
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests
os.chdir(Path(__file__).parent); T0 = time.time(); UA = {"User-Agent": "Mozilla/5.0"}; G = 'https://raw.githubusercontent.com/'
get = lambda u: requests.get(u, headers=UA, timeout=30)
OLD = json.load(open('universe_tickers.json'))['tickers']; CAND = json.load(open('expansion_candidates.json'))
MC = CAND['candidates']; print('old list', len(OLD), '| candidates', len(MC), 'cut $B', CAND['min_market_cap_b'], 'made', CAND['updated'])
# historical S&P 500 and Nasdaq-100 members
H = pd.read_csv(io.StringIO(get(G + 'fja05680/sp500/master/S%26P%20500%20Historical%20Components.csv').text)); H['date'] = pd.to_datetime(H['date']); H = H.sort_values('date')
REN = {'FB':'META','ANTM':'ELV','WLTW':'WTW','ABC':'COR','PKI':'RVTY','FBHS':'FBIN','RE':'EG','CTL':'LUMN','BBT':'TFC','PEAK':'DOC','HCP':'DOC','SYMC':'GEN','NLOK':'GEN','LB':'BBWI','COG':'CTRA','BLL':'BALL','CDAY':'DAY','FLT':'CPAY','PCLN':'BKNG','COH':'TPR','KORS':'CPRI','UTX':'RTX','GPS':'GAP','TMK':'GL','HRS':'LHX','MYL':'VTRS','JEC':'J','DISCA':'WBD','ADS':'BFH','SQ':'XYZ','MMC':'MRSH','FI':'FISV','BHGE':'BKR','ARNC':'HWM','WRK':'SW','CBG':'CBRE','CTRP':'TCOM','QVCA':'QVCGA','LILA':'LILA'}
nz = lambda t: REN.get(re.sub(r'-\d{6}$', '', t.strip()).replace('.', '-'), re.sub(r'-\d{6}$', '', t.strip()).replace('.', '-'))
HM = [(d, frozenset(nz(t) for t in x.split(','))) for d, x in zip(H['date'], H['tickers'])]
def sph(d): return [x for a, x in HM if a <= d][-1]
NM = []
for y in range(2016, 2027):
    r = get(G + f'jmccarrell/n100tickers/main/src/nasdaq_100_ticker_history/n100-ticker-changes-{y}.yaml')
    if r.status_code != 200: print('ndx', y, r.status_code); continue
    q = yaml.safe_load(r.text.replace('- ON\n', '- "ON"\n').replace('- NO\n', '- "NO"\n')); cur = {str(t) for t in q['tickers_on_Jan_1']}; NM.append((pd.Timestamp(f'{y}-01-01'), frozenset(map(nz, cur))))
    for d, c in sorted((q.get('changes') or {}).items(), key=lambda x: str(x[0])):
        cur = (cur - {str(t) for t in (c.get('difference') or [])}) | {str(t) for t in (c.get('union') or [])}; NM.append((pd.Timestamp(str(d)), frozenset(map(nz, cur))))
def ndx(d): return [x for a, x in NM if a <= d][-1]
print('S&P file to', HM[-1][0].date(), len(HM[-1][1]), '| NDX last', NM[-1][0].date(), len(NM[-1][1]))
L = pd.read_csv(io.StringIO(get(G + 'datasets/nasdaq-listings/main/data/nasdaq-listed-symbols.csv').text), keep_default_na=False)
L = L[(L['ETF'] == 'N') & (L['Test Issue'] == 'N')]; bad = L['Security Name'].astype(str).str.contains(r'Warrant|Right|Unit|Preferred|Notes|Debenture', regex=True)
NAS = {t for t in L.loc[~bad, 'Symbol'].astype(str) if re.fullmatch(r'[A-Z]{1,5}', t)}
spever = set().union(*[x for a, x in HM if a >= pd.Timestamp('2016-12-01')], sph(pd.Timestamp('2017-01-31')))
ts = sorted(set(OLD) | spever | set().union(*[x for _, x in NM]) | NAS | {'SPY', 'QQQ', 'IWM'})
def fetch(t):
    for _ in range(3):
        try:
            r = requests.get(f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&period1=1420070400&period2=1798156800", headers=UA, timeout=25)
            if r.status_code == 404: return None
            r.raise_for_status(); d = r.json()['chart']['result'][0]
            ix = pd.to_datetime(pd.to_datetime(d['timestamp'], unit='s').strftime('%Y-%m-%d')); q = d['indicators']['quote'][0]; a = np.array(d['indicators']['adjclose'][0]['adjclose'], float)
            df = pd.DataFrame({'c': a, 'v': q['volume'], 'o': np.array(q['open'], float) * a / np.array(q['close'], float)}, index=ix).astype('float32'); return df[~df.index.duplicated(keep='last')]
        except Exception: time.sleep(.5)
with ThreadPoolExecutor(28) as ex: px = {t: d for t, d in zip(ts, ex.map(fetch, ts)) if d is not None and len(d) >= 100}
cal = px['SPY'].index; have = set(px)
C, V, O = (pd.DataFrame({t: d[k] for t, d in px.items()}).reindex(cal) for k in 'cvo'); del px
print('loaded', len(have), 'of', len(ts), '| old list loaded', len(set(OLD) & have), round(time.time() - T0), 's', flush=True)
F = C.ffill(); LIVE = C.notna(); spy = F['SPY']
rs = sum(w * F.pct_change(n, fill_method=None).sub(spy.pct_change(n), axis=0) for n, w in ((20, .1), (60, .2), (126, .3), (252, .4))).where(LIVE)
ma = C.rolling(200).mean(); vt = V.rolling(20).mean() / V.rolling(60).mean(); adtv = (C * V).rolling(63).mean() / 1e6
lr = np.log(C / C.shift(1)); rv = lr.rolling(63, min_periods=20).std() * 252 ** .5; sl = lr['SPY']
iw = C['IWM']; bull = iw > iw.rolling(200, min_periods=150).mean()
def weights(d, tk, e, blank=False):
    if blank: v = np.full(len(tk), .30); b = np.ones(len(tk))
    else:
        v = np.array([max(x if x == x else .3, .01) for x in rv.loc[d, tk]]); X = lr.loc[:d, tk].tail(252); m = sl.loc[:d].tail(252)
        b = np.array([np.clip(X[t].cov(m) / m.var(), .3, 4) if X[t].notna().sum() >= 252 else 1. for t in tk])
    mw = np.minimum(.18, .12 / np.maximum(b, .5)); w = 1 / v; w /= w.sum()
    for _ in range(25):
        ov = w > mw
        if not ov.any(): break
        x = (w[ov] - mw[ov]).sum(); w[ov] = mw[ov]
        if ov.all(): break
        w[~ov] += x * w[~ov] / w[~ov].sum()
    return w * e
def pick(d, uni, isbull):
    u = [t for t in uni if t in have]; r = rs.loc[d, u].dropna().rank(pct=True) * 100; r = r[r >= 80].sort_values(ascending=False)
    a, m, q, c = adtv.loc[d], ma.loc[d], vt.loc[d], C.loc[d]; th = .75 if isbull else .95
    return [t for t in r.index if c[t] >= m[t] and q[t] >= th and a[t] >= 10][:15]
BASE = [34.9, 3.8, 44.9, 74.4, 142.2, 14.7, 44.9, 166.4, 70.5, 50.9]
prev = lambda x: cal[cal <= x][-1]
def orig(U, fix, name):
    """99b_yearly_results.py: monthly, at the closing price, cost 0.15% x share of names changed."""
    M = pd.date_range('2017-01-01', '2026-08-20', freq='ME'); eq = 1.; out = {}; old = set(); wk = 0; log = []
    for me, ne in zip(M[:-1], M[1:]):
        d = prev(me); off = d != me; wk += off
        b = True if (off and not fix) else bool(bull[d]); tk = pick(d, U(d), b); r = 0.
        if tk:
            w = weights(d, tk, 1. if b else .5, blank=off and not fix); g = F.loc[prev(ne), tk] / F.loc[d, tk] - 1
            log += [(t, x * 100, ne.year) for t, x in zip(tk, w * g.values)]; n = set(tk); r = float((w * g.values).sum()) - .0015 * len(n ^ old) / len(n | old); old = n
        out[ne] = r
    s = pd.Series(out); e = (1 + s).cumprod(); n = (pd.Timestamp('2026-08-20') - pd.Timestamp('2017-01-01')).days / 365.25; yr = ((1 + s).groupby(s.index.year).prod() - 1) * 100
    print(f"{name:58s} CAGR={(e.iloc[-1]**(1/n)-1)*100:5.1f}% DD(m)={min((e/e.cummax()-1).min(),0)*100:6.1f}% yrs={' '.join(f'{x:.0f}' for x in yr)}", flush=True)
    return log, wk
ON = (O / F.shift(1) - 1).clip(-.95, 3); ID = (F / O - 1).clip(-.95, 3); RET = F.pct_change(fill_method=None).clip(-.95, 3)
ME = [g.iloc[-1] for _, g in pd.Series(cal, index=cal).groupby(cal.to_period('M'))]; ME = [d for d in ME if d >= pd.Timestamp('2017-01-15')]
WK = set(pd.Series(cal, index=cal).groupby(cal.to_period('W')).last())
def live(U, name, cost=.0015, off=0, show=True):
    """Daily marking, fill at the next open, cost on what is really traded, weekly IWM check."""
    ix = {d: i for i, d in enumerate(cal)}; P = {}
    for d in ME:
        if ix[d] + off < len(cal):
            d = cal[ix[d] + off]; tk = pick(d, U(d), bool(bull[d])); P[d] = pd.Series(weights(d, tk, 1. if bull[d] else .5), index=tk) if tk else pd.Series(dtype=float)
    w = pd.Series(dtype=float); out = {}; todo = None; ex = 1.
    for d in cal[cal >= min(P)]:
        if todo is not None:
            a = ON.loc[d, w.index].fillna(0); A = float((w * a).sum()); w = w * (1 + a) / (1 + A); c = float(todo.sub(w, fill_value=0).abs().sum()) * cost / 2; w = todo; todo = None
            x = ID.loc[d, w.index].fillna(0); B = float((w * x).sum()); w = w * (1 + x) / (1 + B); r = (1 + A) * (1 + B) * (1 - c) - 1
        else: x = RET.loc[d, w.index].fillna(0); r = float((w * x).sum()); w = w * (1 + x) / (1 + r)
        out[d] = r; want = 1. if bull[d] else .5
        if d in P: todo, ex = P[d], want
        elif d in WK and len(w) and want != ex: todo = w * want / ex; todo = todo / max(todo.sum(), 1); ex = want
    s = pd.Series(out).iloc[1:]; return line(s, name)
def line(s, name):
    y = len(s) / 252; e = (1 + s).cumprod(); q = RET['QQQ'].loc[s.index]; z = s - .0289 / 252; k = q - .0289 / 252; be = z.cov(k) / k.var(); al = z - be * k
    yr = ((1 + s).groupby(s.index.year).prod() - 1) * 100
    print(f"{name:58s} CAGR={(e.iloc[-1]**(1/y)-1)*100:5.1f}% DD={(e/e.cummax()-1).min()*100:6.1f}% Sharpe={z.mean()/s.std()*252**.5:.2f} t(alpha)={al.mean()/(al.std() or 1)*len(al)**.5:4.1f} yrs={' '.join(f'{x:.0f}' for x in yr)}", flush=True); return s
MCD = pd.Timestamp('2026-09-01'); base = F.loc[prev(MCD)]
def mcap_then(d): c = F.loc[d]; return {t for t, m in MC.items() if t in have and c[t] == c[t] and m * c[t] / base[t] >= 5e9}
U_old = lambda d: OLD; U_fix = lambda d: (set(OLD) & sph(d)) | mcap_then(d); U_100 = lambda d: sph(d) | ndx(d); U_nas = lambda d: sph(d) | NAS
print('PC RECORD' + ' ' * 50 + 'CAGR= 60.9% DD(m)= -25.6% yrs=' + ' '.join(f'{x:.0f}' for x in BASE))
log, wk = orig(U_old, False, 'A. same code, same 1,395 list'); print('   month-ends not on a trading day:', wk, 'of 115')
orig(U_old, True, 'B. A + regime/weights fixed on those months')
orig(U_fix, True, 'C. B, old list but only names already >=$5B or in S&P then')
orig(U_100, True, 'D. B on S&P 500 + Nasdaq-100 members of the time'); orig(U_nas, True, 'E. B on S&P 500 of the time + all Nasdaq listed today')
x = pd.DataFrame(log, columns=['t', 'p', 'y']); print('top names in A:', [(t, round(v)) for t, v in x.groupby('t')['p'].sum().nlargest(15).items()], '| 2021:', [(t, round(v)) for t, v in x[x.y == 2021].groupby('t')['p'].sum().nlargest(5).items()], '| 2024:', [(t, round(v)) for t, v in x[x.y == 2024].groupby('t')['p'].sum().nlargest(6).items()])
in_ = [(t, d) for d in ME[:-1] for t in pick(d, OLD, bool(bull[d]))]; sm = sum(t not in sph(d) and t not in mcap_then(d) for t, d in in_); print('picks from old list that would not have qualified then:', sm, 'of', len(in_), f'{sm/len(in_)*100:.0f}%')
print('--- live-style engine'); line(RET['QQQ'].loc[ME[0]:].iloc[1:], 'QQQ')
R = {}
for n, u in (('old 1,395 list', U_old), ('old list, qualified then', U_fix), ('S&P 500 + Nasdaq-100 then', U_100), ('S&P 500 then + all Nasdaq today', U_nas)): R[n] = live(u, n)
for n, u in (('S&P 500 + Nasdaq-100 then', U_100), ('S&P 500 then + all Nasdaq today', U_nas)):
    for k in (5, 10, 15): live(u, f'{n}, rebalance +{k}d', off=k)
    live(u, f'{n}, cost 0.5%', cost=.005)
cv = {y: (round(np.mean([len({t for t in U_100(d) if t in have and C.at[d, t] == C.at[d, t]}) for d in ME if d.year == y])), round(np.mean([len(U_100(d)) for d in ME if d.year == y]))) for y in range(2017, 2027)}
print('S&P+NDX names with prices / members', cv); print('done', round(time.time() - T0))
