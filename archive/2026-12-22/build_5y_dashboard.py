# -*- coding: utf-8 -*-
"""生成 5 年接口信号看板数据 dashboard/data/signals_5y.js（紧凑编码，约 8MB）。

数据源：
  - archive/2026-12-22/signals_all.csv（76,611 条，50,137 条 SELECTED）
  - data/ref/tickers_global.csv（名称字典）
  - data/bars + archive/2026-12-22/tmp_bars（未复权日线，与 recompute_rr_open.py 口径一致）

回放规则（与 recompute_rr_open.py 完全一致）：
  次日开盘价入场、建仓日当日开始判定、+8% 止盈、1:1 止损 -8%、1:2 止损 -16%、
  30 交易日到期、同日双触按止损、不扣成本。
"""
import csv
import gzip
import json
import os

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
REF = os.path.join(BASE, 'data', 'ref', 'tickers_global.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'dashboard', 'data', 'signals_5y.js')

STRATS = [
    'D1 · MA60回踩', 'D2 · MA60缠绕', '流动性扫荡', '高胜率组合',
    '每日精选', 'K7 · 突破回踩', '弱市反弹', 'K6 · 早晨之星',
]
SCODE = {
    'smc_pullback': 0, 'smc_hug': 1, 'liquidity_sweep': 2, 'high_win_rate_combo': 3,
    'select_shape': 4, 'breakout_and_retest': 5, 'weak_market_rebound': 6, 'morning_star': 7,
}
EXITS = ['', 'TP', 'SL', 'EXP', 'OPEN']
EXMAP = {'': 0, 'TAKE_PROFIT': 1, 'STOP_LOSS': 2, 'EXPIRED': 3, 'OPEN': 4}
TP, SL_11, SL_12, HOLD = 8.0, -8.0, -16.0, 30


def num(v, nd=2):
    if v is None or v == '':
        return ''
    try:
        x = float(v)
        return '' if x != x or x in (float('inf'), float('-inf')) else round(x, nd)
    except ValueError:
        return ''


def dateint(s):
    return int(s.replace('-', '')) if s and len(s) == 10 else 0


def make_dict():
    return {'l': [], 'm': {}}


def idx_of(d, key):
    m = d['m']
    if key not in m:
        m[key] = len(d['l'])
        d['l'].append(key)
    return m[key]


print('读取参考名称…', flush=True)
names = {}
with open(REF, encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        names[r['ticker']] = r['name']
name_dict = make_dict()
stat_dict = make_dict()
src_dict = make_dict()
ms_dict = make_dict()

cache = {}


def bars_of(t):
    if t in cache:
        return cache[t]
    for d in BARSDIRS:
        fp = os.path.join(d, t + '.csv.gz')
        if os.path.exists(fp):
            with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as f:
                rows = []
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('date,'):
                        continue
                    p = line.split(',')
                    if len(p) < 5:
                        continue
                    try:
                        rows.append((p[0], float(p[1]), float(p[2]), float(p[3]), float(p[4])))
                    except ValueError:
                        continue
            cache[t] = (rows, {x[0]: i for i, x in enumerate(rows)})
            return cache[t]
    cache[t] = None
    return None


def run_one(rows, i, sl):
    entry = rows[i][1]
    for j in range(i, min(i + HOLD + 1, len(rows))):
        hi, lo = rows[j][2], rows[j][3]
        if (lo / entry - 1) * 100 <= sl:
            return 2, sl, rows[j][0], j - i
        if (hi / entry - 1) * 100 >= TP:
            return 1, TP, rows[j][0], j - i
    if i + HOLD < len(rows):
        return 3, (rows[i + HOLD][4] / entry - 1) * 100, rows[i + HOLD][0], HOLD
    return 4, None, '', len(rows) - 1 - i


print('读取 5 年信号…', flush=True)
raw = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
rows_out = []
stat = {'sel': 0, 'replay': 0}
for r in raw:
    code = r['symbol'].split(':')[-1]
    got = bars_of(code)
    idx = got[1] if got else {}
    i = idx.get(r['entryDate'])
    j = idx.get(r['signalDate'])
    en = ''
    e1 = e2 = r1 = r2 = x1 = x2 = h1 = h2 = ''
    if r['status'] == 'SELECTED':
        stat['sel'] += 1
        if got is not None and i is not None:
            en = round(got[0][i][1], 4)
            e1, v1, x1, h1 = run_one(got[0], i, SL_11)
            e2, v2, x2, h2 = run_one(got[0], i, SL_12)
            r1, r2 = num(v1), num(v2)
            stat['replay'] += 1
    cl = got[0][j][4] if (got is not None and j is not None) else ''
    rows_out.append([
        code,
        idx_of(name_dict, names.get(code, code)),
        0 if r['securityType'] == 'ES' else 1,
        SCODE.get(r['strategyCode'], 0),
        dateint(r['signalDate']),
        dateint(r['entryDate']),
        num(cl), num(en),
        num(r['takeProfitPct']), num(r['stopLossPct']),
        int(float(r['maxHoldingDays'])) if r['maxHoldingDays'] else '',
        EXMAP.get(r['exitReason'], 0),
        num(r['returnPct']),
        int(float(r['holdingDays'])) if r['holdingDays'] else '',
        idx_of(src_dict, r['source'] or ''),
        idx_of(ms_dict, r['marketState'] or ''),
        num(r['score'], 3),
        idx_of(stat_dict, r['status']),  # noqa: F821
        e1, r1, dateint(x1), h1,
        e2, r2, dateint(x2), h2,
        dateint(r['exitDate']),
    ])

payload = {
    'f': ['c', 'ni', 'y', 'sti', 'd', 'e', 'cl', 'en', 'tp', 'sl', 'mh', 'exi',
          'ret', 'hd', 'srci', 'msi', 'sco', 'stati', 'e1i', 'r1', 'x1', 'h1',
          'e2i', 'r2', 'x2', 'h2', 'xi'],
    'n': name_dict['l'],
    'st': STRATS,
    'ex': EXITS,
    'stat': stat_dict['l'],
    'src': src_dict['l'],
    'ms': ms_dict['l'],
    'r': rows_out,
}
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('__SIGNALS_5Y=')
    json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
    f.write(';')

print('总条数', len(rows_out), 'SELECTED', stat['sel'], '可回放', stat['replay'])
print('字典', {k: len(payload[k]) for k in ('n', 'st', 'ex', 'stat', 'src', 'ms')})
print('文件大小 %.1f MB' % (os.path.getsize(OUT) / 1048576))
print('输出 →', OUT)
