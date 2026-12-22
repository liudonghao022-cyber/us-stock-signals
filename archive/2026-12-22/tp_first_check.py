# -*- coding: utf-8 -*-
"""对比「同日双触按止损」与「同日双触按止盈（止盈优先）」的胜率差异。"""
import csv, os, gzip, collections

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = r'C:\Users\Mr.Liu\WorkBuddy\2026-12-05-15-35-17\signals_2026.csv'
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')

STRAT_CN = {
    'smc_pullback': 'D1 · MA60回踩',
    'smc_hug': 'D2 · MA60缠绕',
    'liquidity_sweep': '流动性扫荡',
    'high_win_rate_combo': '高胜率组合',
    'select_shape': '每日精选',
    'breakout_and_retest': 'K7 · 突破回踩',
    'weak_market_rebound': '弱市反弹',
    'morning_star': 'K6 · 早晨之星',
}
CLASS_CN = {'ES': '股票', 'CE': 'ETF'}

sel = [r for r in csv.DictReader(open(SRC, encoding='utf-8-sig')) if r['status'] == 'SELECTED']
CACHE = {}
def load(t):
    if t in CACHE: return CACHE[t]
    for d in BARSDIRS:
        fp = os.path.join(d, t + '.csv.gz')
        if os.path.exists(fp):
            with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as f:
                bs = [l.strip().split(',') for l in f if l.strip() and not l.startswith('date,')]
            CACHE[t] = (bs, {b[0]: i for i, b in enumerate(bs)})
            return CACHE[t]
    CACHE[t] = None
    return None

def replay(bs, i, tp, sl, mh, tp_first):
    en = float(bs[i][4])
    for j in range(i + 1, min(i + mh + 1, len(bs))):
        h, l = float(bs[j][2]), float(bs[j][3])
        hit_tp = (h / en - 1) * 100 >= tp
        hit_sl = (l / en - 1) * 100 <= sl
        if hit_tp and hit_sl:
            return ('TP' if tp_first else 'SL'), (tp if tp_first else sl), True
        if hit_sl: return 'SL', sl, False
        if hit_tp: return 'TP', tp, False
    if i + mh < len(bs):
        return 'EXPIRED', (float(bs[i + mh][4]) / en - 1) * 100, False
    return 'OPEN', None, False

def stat(recs):
    n = len(recs)
    cl = [x for x in recs if x['out'] != 'OPEN']
    tp = sum(1 for x in recs if x['out'] == 'TP')
    sl = sum(1 for x in recs if x['out'] == 'SL')
    ex = sum(1 for x in recs if x['out'] == 'EXPIRED')
    w = sum(1 for x in cl if x['ret'] > 0)
    rets = [x['ret'] for x in cl]
    gp = sum(v for v in rets if v > 0)
    gl = -sum(v for v in rets if v < 0)
    return dict(n=n, cl=len(cl), tp=tp, sl=sl, ex=ex,
                r_tp=tp / n if n else 0, r_net=w / n if n else 0,
                avg=sum(rets) / len(rets) if rets else 0,
                pf=gp / gl if gl else 0)

recs = {'orig_SLfirst': [], 'orig_TPfirst': [], 'rr1_SLfirst': [], 'rr1_TPfirst': []}
both = collections.Counter()
for r in sel:
    t = r['symbol'].split(':')[-1]
    dat = load(t)
    if not dat: continue
    bs, idx = dat
    i = idx.get(r['entryDate'])
    if i is None: continue
    tp = float(r['takeProfitPct'] or 8.0)
    sl_orig = float(r['stopLossPct'] or -15.0)
    mh = int(float(r['maxHoldingDays'] or 30))
    base = dict(strategy=STRAT_CN[r['strategyCode']], cls=CLASS_CN[r['securityType']])
    for tag, sl in [('orig', sl_orig), ('rr1', -tp)]:
        o1, v1, b1 = replay(bs, i, tp, sl, mh, False)
        o2, v2, b2 = replay(bs, i, tp, sl, mh, True)
        if b1: both[(tag, base['strategy'], base['cls'])] += 1
        recs[tag + '_SLfirst'].append({**base, 'out': o1, 'ret': v1})
        recs[tag + '_TPfirst'].append({**base, 'out': o2, 'ret': v2})

print('=== 同日双触（止盈与止损同日都摸到）条数 ===')
for tag, label in [('orig', '原规则 +8%/-15%'), ('rr1', '1:1 +8%/-8%')]:
    c = sum(v for (tg, s, cl), v in both.items() if tg == tag)
    print(f'  {label}: {c} 条')
    for s in STRAT_CN.values():
        for cl in ['股票', 'ETF']:
            v = both[(tag, s, cl)]
            if v: print(f'    {s} {cl}: {v}')

print('\n=== 全体对照 ===')
for tag, label in [('orig', '原规则 +8%/-15%'), ('rr1', '1:1 +8%/-8%')]:
    for pf, pf_lab in [('SLfirst', '同日双触按止损'), ('TPfirst', '同日双触按止盈')]:
        d = stat(recs[tag + '_' + pf])
        print(f'  {label:18s} {pf_lab:12s} n={d["n"]} TP={d["tp"]} SL={d["sl"]} EXP={d["ex"]} '
              f'仅止盈={d["r_tp"]:.2%} 净胜={d["r_net"]:.2%} 均收={d["avg"]:+.3f}% PF={d["pf"]:.3f}')

print('\n=== 按策略×类别：止盈优先 vs 止损优先（仅止盈率变化）===')
g = {}
for k, rs in recs.items():
    d = collections.defaultdict(list)
    for x in rs: d[(x['strategy'], x['cls'])].append(x)
    g[k] = {kk: stat(vv) for kk, vv in d.items()}
with open(os.path.join(OUT, 'tp_first_check.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['规则', '策略', '类别', '可回放', '同日双触数', '止损优先_仅止盈', '止盈优先_仅止盈',
                '仅止盈变化pp', '止损优先_净胜', '止盈优先_净胜', '净胜变化pp',
                '止损优先_均收', '止盈优先_均收', '止损优先_PF', '止盈优先_PF'])
    for tag, label in [('orig', '原规则+8%/-15%'), ('rr1', '1:1+8%/-8%')]:
        for s in list(STRAT_CN.values()) + ['全体合计']:
            for cl in ['股票', 'ETF', '全部']:
                a = g[tag + '_SLfirst'].get((s, cl)) if s != '全体合计' else stat(recs[tag + '_SLfirst'])
                b = g[tag + '_TPfirst'].get((s, cl)) if s != '全体合计' else stat(recs[tag + '_TPfirst'])
                if not a or not b: continue
                bothn = sum(v for (tg, ss, cc), v in both.items() if tg == tag and (ss == s or s == '全体合计') and (cc == cl or cl == '全部'))
                w.writerow([label, s, cl, a['n'], bothn,
                            f"{a['r_tp']:.4f}", f"{b['r_tp']:.4f}", f"{(b['r_tp']-a['r_tp'])*100:+.2f}",
                            f"{a['r_net']:.4f}", f"{b['r_net']:.4f}", f"{(b['r_net']-a['r_net'])*100:+.2f}",
                            f"{a['avg']:.3f}", f"{b['avg']:.3f}", f"{a['pf']:.3f}", f"{b['pf']:.3f}"])
print('\n明细 →', os.path.join(OUT, 'tp_first_check.csv'))
