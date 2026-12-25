"""Temporary: how much of the AA-US backtest comes from choosing the stock list with hindsight. Prints only."""
import json, sys, time, io, csv
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests
sys.path.insert(0, '.')
from scripts.paper_trading.v4_paper_trader import vp_weights
T0 = time.time(); UA = {"User-Agent": "Mozilla/5.0"}
def fetch(t):
    for _ in range(3):
        try:
            r = requests.get(f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&period1=1433116800&period2=1798156800", headers=UA, timeout=25)
            if r.status_code == 404: return None
            r.raise_for_status(); d = r.json()['chart']['result'][0]
            ix = pd.to_datetime(pd.to_datetime(d['timestamp'], unit='s').strftime('%Y-%m-%d'))
            q = d['indicators']['quote'][0]
            df = pd.DataFrame({'c': d['indicators']['adjclose'][0]['adjclose'], 'v': q['volume'], 'raw': q['close'], 'o': np.array(q['open'],float)*np.array(d['indicators']['adjclose'][0]['adjclose'],float)/np.array(q['close'],float)}, index=ix).astype('float32')
            return df[~df.index.duplicated(keep='last')]
        except Exception: time.sleep(.5)
rj = json.load(open('data/rs_universe/latest.json'))['universe']
broad = set(json.load(open('data/universe/active_universe.json'))['tickers']) | (set(rj) if isinstance(rj, dict) else {x['ticker'] for x in rj})
sp = requests.get('https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv', timeout=20).text
rows = list(csv.DictReader(io.StringIO(sp))); added = {r['Symbol'].replace('.', '-'): r.get('Date added', '')[:10] for r in rows}
import re
from urllib.parse import quote
fs=[x for x in requests.get('https://api.github.com/repos/fja05680/sp500/contents/',timeout=20).json() if x['name'].endswith('.csv')]
print([(x['name'],x['size']) for x in fs])
def load(x):
    try:
        h=pd.read_csv(io.StringIO(requests.get(x['download_url'],timeout=30).text))
        return h if list(h.columns[:2])==['date','tickers'] else None
    except Exception as e: print(x['name'],e)
hs=[h for h in map(load,fs) if h is not None]
H=max(hs,key=lambda h:h['date'].max()); H['date']=pd.to_datetime(H['date']); H=H.sort_values('date')
print('membership file',H['date'].min().date(),H['date'].max().date(),'members last row',len(H['tickers'].iloc[-1].split(',')))
REN={'FB':'META','ANTM':'ELV','WLTW':'WTW','ABC':'COR','PKI':'RVTY','FBHS':'FBIN','RE':'EG','CTL':'LUMN','BBT':'TFC','HCP':'DOC','PEAK':'DOC','WLP':'ELV','SYMC':'GEN','NLOK':'GEN','LB':'BBWI','COG':'CTRA','HFC':'DINO','BLL':'BALL','CDAY':'DAY','FLT':'CPAY','PCLN':'BKNG','COH':'TPR','KORS':'CPRI','WYN':'TNL','UTX':'RTX','DWDP':'DD','VIAC':'PSKY','PARA':'PSKY','CBS':'PSKY','GPS':'GAP','TMK':'GL','HRS':'LHX','MYL':'VTRS','JEC':'J','DISCA':'WBD','ADS':'BFH','SQ':'XYZ','MMC':'MRSH','FI':'FISV','LUK':'JEF','BHGE':'BKR','ARNC':'HWM','AA':'AA','CCE':'CCEP','WRK':'SW','CBG':'CBRE','HRB':'HRB','INFO':'INFO','NEM':'NEM'}
nz=lambda t:REN.get(re.sub(r'-\d{6}$','',t.strip()).replace('.','-'),re.sub(r'-\d{6}$','',t.strip()).replace('.','-'))
HM=[(d,sorted({nz(t) for t in ts_.split(',')})) for d,ts_ in zip(H['date'],H['tickers'])]
def sp_hist(d):
    m=[x for a,x in HM if a<=d][-1]
    if d>HM[-1][0]: m=sorted((set(m)&set(added))|{t for t in added if added[t] and added[t]<=str(d.date())}|(set(m) if (d-HM[-1][0]).days<60 else set()))
    return m
ever=set().union(*[x for a,x in HM if a>=pd.Timestamp('2016-12-01')],HM[[a<=pd.Timestamp('2016-12-31') for a,_ in HM].count(True)-1][1])
ts = sorted(ever | broad | set(added) | {'SPY', 'QQQ', 'IWM'})
with ThreadPoolExecutor(20) as ex: px = {t: d for t, d in zip(ts, ex.map(fetch, ts)) if d is not None and len(d) > 60}
print('loaded', len(px), 'of', len(ts), round(time.time() - T0), 's', flush=True)
cal = px['SPY'].index
C, V, RAW, O = (pd.DataFrame({t: d[k] for t, d in px.items()}).reindex(cal) for k in ('c', 'v', 'raw', 'o')); del px
ETF = ['SPY', 'QQQ', 'IWM']; F = C.ffill(limit=5); ret = C.pct_change(fill_method=None).clip(-.95, 3)
S = F.drop(columns=ETF); VS = V[S.columns]; spy = F['SPY']
rs = sum(w * (S.pct_change(l, fill_method=None).sub(spy.pct_change(l), axis=0)) for l, w in ((20, .1), (60, .2), (126, .3), (252, .4)))
adtv = (RAW[S.columns].ffill(limit=5) * VS).rolling(63, min_periods=40).mean() / 1e6
ma = S.rolling(200, min_periods=150).mean(); vt = VS.rolling(20, min_periods=10).mean() / VS.rolling(60, min_periods=30).mean()
lr = np.log(S / S.shift(1)); rv = lr.rolling(63, min_periods=20).std() * np.sqrt(252); sl = np.log(spy / spy.shift(1))
iw = F['IWM']; bull = iw > iw.rolling(200, min_periods=200).mean()
END = pd.Timestamp('2026-08-27')
me = [g.iloc[-1] for _, g in pd.Series(cal, index=cal).groupby(cal.to_period('M'))]; me = [d for d in me if d >= pd.Timestamp('2017-01-15')]
def picks(d, uni):
    a = adtv.loc[d]; pool = [t for t in uni if a.get(t, 0) >= 10 and pd.notna(rs.at[d, t])]
    r = rs.loc[d, pool].rank(pct=True) * 100; th = .75 if bull[d] else .95
    ok = [t for t in pool if r[t] >= 80 and S.at[d, t] > ma.at[d, t] and vt.at[d, t] >= th]
    ok = sorted(ok, key=lambda t: -r[t])[:15]
    if not ok: return pd.Series(dtype=float)
    L = lr[ok].loc[:d].tail(252); m = sl.loc[:d].tail(252)
    beta = [np.clip(L[t].cov(m) / m.var() if L[t].notna().sum() > 60 else 1, .3, 4) for t in ok]
    return pd.Series(vp_weights(pd.DataFrame({'realized_vol': [max(rv.at[d, t], .01) for t in ok], 'beta': beta}), 1. if bull[d] else .5), index=ok)
wk = set(pd.Series(cal, index=cal).groupby(cal.to_period('W')).last())
ON = (O / F.shift(1) - 1).clip(-.95, 3); ID = (F / O - 1).clip(-.95, 3)
def run(P, cost=.0015, end=None):
    """Signal at the close, fill at the next open. Weekly 50%/100% exposure check, as live."""
    w = pd.Series(dtype=float); out = {}; todo = None; turn = 0; expo = 1.
    for d in cal[cal >= min(P)]:
        c = 0
        if todo is not None:
            on = ON.loc[d, w.index].fillna(0) if len(w) else w; a = float((w * on).sum()); w = w * (1 + on) / (1 + a)
            t = float(todo.sub(w, fill_value=0).abs().sum()); turn += t / 2; c = t * cost / 2; w = todo; todo = None
            x = ID.loc[d, w.index]; miss = x.isna(); x = x.fillna(ret.loc[d, w.index]).fillna(0) if miss.any() else x
            b = float((w * x).sum()); w = w * (1 + x) / (1 + b); pr = (1 + a) * (1 + b) * (1 - c) - 1
        else:
            r = ret.loc[d, w.index].fillna(0) if len(w) else w; pr = float((w * r).sum()); w = w * (1 + r) / (1 + pr)
        out[d] = pr
        want = 1. if bull[d] else .5
        if d in P: todo = P[d]; expo = want
        elif d in wk and len(w) and want != expo:
            todo = w * (want / expo); todo = todo / max(todo.sum(), 1); expo = want
    s = pd.Series(out).iloc[1:]; s.attrs['turn'] = turn / (len(s) / 252); return s
qq = ret['QQQ']
def line(n, s, q=False):
    y = len(s) / 252; e = (1 + s).cumprod(); b = qq.loc[s.index]; ex = s - .0289 / 252; bx = b - .0289 / 252
    beta = ex.cov(bx) / bx.var(); al = ex - beta * bx; t = al.mean() / al.std() * len(al) ** .5
    m = (1 + s).groupby(s.index.to_period('M')).prod(); mq = (1 + b).groupby(b.index.to_period('M')).prod()
    ro = (m.rolling(12).apply(np.prod, raw=True) > mq.rolling(12).apply(np.prod, raw=True))[11:].mean()
    yr = ((1 + s).groupby(s.index.year).prod() - 1) * 100
    print(f"{n:34s} CAGR={(e.iloc[-1]**(1/y)-1)*100:5.1f}% ex={((e.iloc[-1]**(1/y))-((1+b).prod()**(1/y)))*100:+5.1f} DD={(e/e.cummax()-1).min()*100:6.1f}% Sharpe={ex.mean()/s.std()*252**.5:4.2f} beta={beta:.2f} alpha/yr={al.mean()*25200:4.1f}% t={t:4.1f} 12m>QQQ={ro*100:3.0f}% turn={s.attrs.get('turn',0):.1f}x yrs=" + ' '.join(f'{x:.0f}' for x in yr), flush=True)
    return (e.iloc[-1] ** (1 / y) - 1) * 100
have = set(S.columns)
cov = [(d.year, len(set(sp_hist(d)) & {t for t in have if pd.notna(S.at[d, t])}), len(sp_hist(d))) for d in me]
print('S&P members with prices, by year', {y: (round(np.mean([a for yy, a, b in cov if yy == y])), round(np.mean([b for yy, a, b in cov if yy == y]))) for y in sorted({c[0] for c in cov})})
miss = {}
for d in me:
    for t in sp_hist(d):
        if t not in have or pd.isna(S.at[d, t]): miss[t] = miss.get(t, 0) + 1
print('missing (months)', sorted(miss.items(), key=lambda x: -x[1])[:150])
last = adtv.loc[END].dropna().sort_values(ascending=False)
U = {'S&P 500 historical members': sp_hist, 'top500 by $ traded THEN': lambda d: list(adtv.loc[d].dropna().nlargest(500).index), 'top1000 by $ traded THEN': lambda d: list(adtv.loc[d].dropna().nlargest(1000).index)}
def sig_days(off):
    ix = {d: i for i, d in enumerate(cal)}; return [cal[ix[d] + off] for d in me if ix[d] + off < len(cal)]
line('QQQ', qq.loc[me[0]:].iloc[1:]); line('SPY', ret['SPY'].loc[me[0]:].iloc[1:])
R = {}; PP = {}
for n, u in U.items():
    for off in (0, 5, 10, 15):
        P = {d: picks(d, [t for t in u(d) if t in have]) for d in sig_days(off)}
        s_ = run(P); line(n + f' +{off}d', s_)
        if off == 0: PP[n] = P; R[n] = s_
for n in U:
    for c in (.005, .01): line(n + f' cost{c*100:.1f}%', run(PP[n], c))
l = list(last.index[:1000]); P = {d: picks(d, l) for d in me}; line('HINDSIGHT top1000 of Aug 2026', run(P))
for a, b in (('2017-02', '2021-12'), ('2022-01', '2026-12')):
    for n in R: line(n + ' ' + a[:4] + '-' + b[2:4], R[n].loc[a:b])
    line('QQQ ' + a[:4], qq.loc[a:b])
print('since 2026-09-02', {n: round(float((1 + R[n].loc['2026-09-02':]).prod() - 1) * 100, 1) for n in R}, 'QQQ', round(float((1 + qq.loc['2026-09-02':]).prod() - 1) * 100, 1))
print('latest S&P picks', me[-1].date(), list(PP['S&P 500 historical members'][me[-1]].index))
print('avg names', {n: round(np.mean([len(x) for x in PP[n].values()]), 1) for n in PP}, 'done', round(time.time() - T0))
