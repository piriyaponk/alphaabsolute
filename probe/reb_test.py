"""Temporary: a full rebalance on real data, in the runner only. Old list vs new list."""
import sys, json, shutil, time, os
assert not os.environ.get('TELEGRAM_BOT_TOKEN')
sys.path.insert(0, 'scripts/paper_trading'); import v4_paper_trader as v
new = v.load_tickers; seed = [t for t in json.load(open(v.UNIVERSE_SEED))['tickers'] if t not in ('SPY', 'QQQ', 'IWM')]
shutil.copy(v.STATE_FILE, '/tmp/s.json'); st = v.load_state(); held = list(st['positions']); R = {}
for n, f in (('old', lambda: seed), ('new', new), ('new minus 3 held', lambda: [t for t in new() if t not in held[:3]])):
    shutil.copy('/tmp/s.json', v.STATE_FILE); v.load_tickers = f; t = time.time(); v.run_rebalance(); s = v.load_state(); R[n] = s
    print(f'#### {n}: {time.time()-t:.0f}s nav {s["nav"]} picks', sorted(s['positions'], key=lambda k: -s['positions'][k]['weight_target']))
s = R['new minus 3 held']; print('#### off-list exits', [(r['ticker'], r['cost'], r['exit_px'], r['type']) for r in s['realized_pnl'] if r['ticker'] in held[:3] and r['date'] >= '2026-12'], 'picked?', [t for t in held[:3] if t in s['positions']])
print('#### diff', set(R['old']['positions']) ^ set(R['new']['positions']))
