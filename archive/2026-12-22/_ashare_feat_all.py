# -*- coding: utf-8 -*-
"""预计算 A股 20 年全部 8 条策略信号特征 + 1:1 / 1:2 回放净收益（供逐条件套用过滤）

与 _ashare_feat.py 同一口径，仅把信号池从 5 套扩展到 A股现状全部 7 张表 / 8 条策略：
  V3路径A（拆出 K7 突破回踩）/ K6早晨之星 / D1回踩 / D2缠绕 / 每日精选 / 弱市反弹 / 流动性扫荡
"""
import csv, gzip, os, glob, time, statistics

ASHARE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\A股'
OUT = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股\archive\2026-12-22\_ashare_feat_all.csv.gz'
START, END, HOLD, COST = '2007-01-01', '2026-12-11', 30, 0.3
SIG_FILES = {
    'V3': 'signals/全量信号/V3路径A.csv.gz',
    'K6': 'signals/全量信号/K6星线.csv.gz',
    'D1': 'signals/全量信号/D1回踩.csv.gz',
    'D2': 'signals/全量信号/D2缠绕.csv.gz',
    'DAILY': 'signals/全量信号/每日精选.csv.gz',
    'WMR': 'signals/全量信号/弱市反弹.csv.gz',
    'SWEEP': 'signals/全量信号/流动性扫荡.csv.gz',
}

t0 = time.time()
files = {os.path.basename(f)[:-7]: f for f in glob.glob(os.path.join(ASHARE, 'data', 'bars', '*.csv.gz'))}
print('bars', len(files), flush=True)

with gzip.open(os.path.join(ASHARE, 'data', 'index', '000001.SS.csv.gz'), 'rt', encoding='utf-8', errors='ignore') as fh:
    ls = [l.strip().split(',') for l in fh if l.strip() and not l.startswith('date,')]
idx_bs = [(l[0], float(l[4])) for l in ls]
idx_map = {x[0]: i for i, x in enumerate(idx_bs)}
idx_ma200 = {}
for i, (d, c) in enumerate(idx_bs):
    idx_ma200[d] = (c / statistics.mean(x[1] for x in idx_bs[max(0, i - 199):i + 1]) - 1) * 100 if i >= 199 else None

sig, seen = [], set()
for tag, rel in SIG_FILES.items():
    fp = os.path.join(ASHARE, rel)
    opener = gzip.open if rel.endswith('.gz') else open
    cnt = 0
    with opener(fp, 'rt', encoding='utf-8-sig', errors='ignore') as fh:
        for r in csv.DictReader(fh):
            d = r.get('date', '')
            if not (START <= d <= END): continue
            sym = r.get('symbol') or r.get('code') or ''
            if not sym.endswith(('.SS', '.SZ', '.BJ')):
                c = r.get('code', '')
                sym = c + ('.SS' if c.startswith('6') else ('.BJ' if c.startswith(('8', '4', '92')) else '.SZ'))
            t = tag
            if tag == 'V3' and '突破回踩' in (r.get('pattern') or ''):
                t = 'K7'
            k = (t, sym, d)
            if k in seen: continue
            seen.add(k)
            sig.append((t, sym, d, r.get('name', '')))
            cnt += 1
    print('  ', tag, cnt, flush=True)
print('signals', len(sig), flush=True)

cache = {}
def bars_of(sym):
    if sym in cache: return cache[sym]
    fp = files.get(sym)
    if not fp: cache[sym] = None; return None
    with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as fh:
        ls = [l.strip().split(',') for l in fh if l.strip() and not l.startswith('date,')]
    bs = [(l[0], float(l[1]), float(l[2]), float(l[3]), float(l[4]), float(l[5])) for l in ls if len(l) >= 6]
    cache[sym] = (bs, {x[0]: i for i, x in enumerate(bs)})
    return cache[sym]

def limit_of(sym, name):
    if 'ST' in (name or '').upper(): return 0.05
    c = sym.split('.')[0]
    if c.startswith(('300', '301', '688', '689')): return 0.20
    if c.startswith(('8', '4', '92')) or sym.endswith('.BJ'): return 0.30
    return 0.10

def board_of(sym):
    c = sym.split('.')[0]
    if c.startswith(('300', '301')): return '创业板'
    if c.startswith(('688', '689')): return '科创板'
    if c.startswith(('8', '4', '92')) or sym.endswith('.BJ'): return '北交所'
    if c.startswith('6'): return '沪主板'
    return '深主板'

def sim2(bs, i, lim):
    """同时算 1:1(+8/-8) 与 1:2(+8/-16)，T+1 + 涨跌停不可成交"""
    en = bs[i][1]
    r1 = r2 = None
    for k in range(i + 1, min(i + HOLD + 1, len(bs))):
        o, h, l, c = bs[k][1:5]
        prev = bs[k - 1][4]
        locked_dn = c <= prev * (1 - lim) * 1.002
        locked_up = c >= prev * (1 + lim) * 0.998
        if r1 is None:
            if l <= en * 0.92:
                if not locked_dn: r1 = (min(o, en * 0.92) / en - 1) * 100 - COST
            elif h >= en * 1.08:
                if not locked_up: r1 = (max(o, en * 1.08) / en - 1) * 100 - COST
            elif k == i + HOLD and not locked_dn:
                r1 = (c / en - 1) * 100 - COST
        if r2 is None:
            if l <= en * 0.84:
                if not locked_dn: r2 = (min(o, en * 0.84) / en - 1) * 100 - COST
            elif h >= en * 1.08:
                if not locked_up: r2 = (max(o, en * 1.08) / en - 1) * 100 - COST
            elif k == i + HOLD and not locked_dn:
                r2 = (c / en - 1) * 100 - COST
        if r1 is not None and r2 is not None: break
    if len(bs) - 1 > i:
        v = (bs[-1][4] / en - 1) * 100 - COST
        if r1 is None: r1 = v
        if r2 is None: r2 = v
    return r1, r2

COLS = ['strat', 'symbol', 'date', 'entryDate', 'year', 'board', 'lim', 'name',
        'gap', 'open_ret', 'pct', 'vr', 'atr20', 'amt20', 'dist_ma60', 'ma20_up',
        'gain20', 'gain60', 'signal_limitup', 'idx_above_ma200', 'idx_gain20',
        'next_limitup', 'next_limitdn', 'r1', 'r2']
n = 0
with gzip.open(OUT, 'wt', encoding='utf-8', newline='') as fh:
    w = csv.writer(fh); w.writerow(COLS)
    for tag, sym, sd, name in sig:
        got = bars_of(sym)
        if not got: continue
        bs, idx = got
        j = idx.get(sd)
        if j is None or j < 61 or j + 1 >= len(bs): continue
        i = j + 1
        lim = limit_of(sym, name)
        sc, eo = bs[j][4], bs[i][1]
        if sc <= 0 or eo <= 0: continue
        if eo >= sc * (1 + lim) * 0.998 or eo <= sc * (1 - lim) * 1.002: continue  # 开盘涨跌停买不进
        gap = (eo / sc - 1) * 100
        prev = bs[j - 1][4]
        pct = (sc / prev - 1) * 100 if prev > 0 else 0
        atr20 = statistics.mean((bs[k][2] - bs[k][3]) / bs[k - 1][4] for k in range(j - 19, j + 1)) * 100
        v5 = statistics.mean(bs[k][5] for k in range(j - 5, j))
        vr = bs[j][5] / v5 if v5 > 0 else 0
        amt20 = statistics.mean(bs[k][4] * bs[k][5] for k in range(j - 19, j + 1)) / 1e8  # 亿元
        ma60 = statistics.mean(bs[k][4] for k in range(j - 59, j + 1))
        ma20 = statistics.mean(bs[k][4] for k in range(j - 19, j + 1))
        dist_ma60 = (sc / ma60 - 1) * 100
        ma20_up = (sc / ma20 - 1) * 100
        gain20 = (sc / bs[j - 20][4] - 1) * 100
        gain60 = (sc / bs[j - 60][4] - 1) * 100
        signal_limitup = 1 if sc >= prev * (1 + lim) * 0.998 else 0
        next_limitup = 1 if bs[i][4] >= eo * (1 + lim) * 0.998 else 0
        next_limitdn = 1 if bs[i][4] <= eo * (1 - lim) * 1.002 else 0
        ii = idx_map.get(sd)
        idx_above_ma200 = (1 if idx_ma200[sd] > 0 else 0) if ii is not None and idx_ma200.get(sd) is not None else -1
        idx_gain20 = (idx_bs[ii][1] / idx_bs[ii - 20][1] - 1) * 100 if ii is not None and ii >= 20 else 0
        r1, r2 = sim2(bs, i, lim)
        if r1 is None or r2 is None: continue
        w.writerow([tag, sym, sd, bs[i][0], sd[:4], board_of(sym), lim, name,
                    f'{gap:.3f}', f'{(eo/prev-1)*100:.3f}', f'{pct:.3f}', f'{vr:.3f}',
                    f'{atr20:.3f}', f'{amt20:.4f}', f'{dist_ma60:.3f}', f'{ma20_up:.3f}',
                    f'{gain20:.3f}', f'{gain60:.3f}', signal_limitup, idx_above_ma200,
                    f'{idx_gain20:.3f}', next_limitup, next_limitdn, f'{r1:.4f}', f'{r2:.4f}'])
        n += 1
print('缓存', n, '条 →', OUT, '耗时', round(time.time() - t0, 1), 's', flush=True)
