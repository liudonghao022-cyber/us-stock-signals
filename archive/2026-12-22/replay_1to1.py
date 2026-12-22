# -*- coding: utf-8 -*-
"""按 1:1 盈亏比（止盈不变、止损收紧至 -止盈幅度）回放 signals_2026.csv。

同时回放原规则基线，核对与文件自带 exitReason 的一致率。
"""
import csv, os, gzip, collections, statistics, html

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = r'C:\Users\Mr.Liu\WorkBuddy\2026-12-05-15-35-17\signals_2026.csv'
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
HTML = os.path.join(BASE, 'output', '2026信号_1比1盈亏比_策略股票ETF.html')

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

rows = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
sel = [r for r in rows if r['status'] == 'SELECTED']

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


def replay(bs, i, tp, sl, mh):
    """返回 (出场, 净收益%)，同日双触按止损，未到期返回 (OPEN, None)。"""
    en = float(bs[i][4])
    for j in range(i + 1, min(i + mh + 1, len(bs))):
        h, l = float(bs[j][2]), float(bs[j][3])
        if (l / en - 1) * 100 <= sl:
            return 'STOP_LOSS', sl
        if (h / en - 1) * 100 >= tp:
            return 'TAKE_PROFIT', tp
    if i + mh < len(bs):
        return 'EXPIRED', (float(bs[i + mh][4]) / en - 1) * 100
    return 'OPEN', None


def stat(recs):
    n = len(recs)
    cl = [x for x in recs if x['out'] != 'OPEN']
    tp = sum(1 for x in recs if x['out'] == 'TAKE_PROFIT')
    sl = sum(1 for x in recs if x['out'] == 'STOP_LOSS')
    ex = sum(1 for x in recs if x['out'] == 'EXPIRED')
    op = n - len(cl)
    w = sum(1 for x in cl if x['ret'] > 0)
    rets = [x['ret'] for x in cl]
    gp = sum(v for v in rets if v > 0)
    gl = -sum(v for v in rets if v < 0)
    avg = sum(rets) / len(rets) if rets else 0.0
    return dict(n=n, cl=len(cl), op=op, tp=tp, sl=sl, ex=ex,
                r_tp=tp / n if n else 0,
                r_net=w / n if n else 0,
                r_net_cl=w / len(cl) if cl else 0,
                avg=avg, pf=gp / gl if gl else 0.0)


res = {'orig': [], 'rr1': []}
match = collections.Counter()
no_path = 0
for r in sel:
    t = r['symbol'].split(':')[-1]
    dat = load(t)
    if not dat: no_path += 1; continue
    bs, idx = dat
    i = idx.get(r['entryDate'])
    if i is None: no_path += 1; continue
    tp = float(r['takeProfitPct'] or 8.0)
    sl_orig = float(r['stopLossPct'] or -15.0)
    mh = int(float(r['maxHoldingDays'] or 30))
    o1, v1 = replay(bs, i, tp, sl_orig, mh)
    o2, v2 = replay(bs, i, tp, -tp, mh)  # 1:1 = 止损 -止盈幅度
    match['MATCH' if o1 == r['exitReason'] else 'DIFF'] += 1
    rec1 = dict(out=o1, ret=v1)
    rec2 = dict(out=o2, ret=v2)
    base = dict(strategy=STRAT_CN[r['strategyCode']], cls=CLASS_CN[r['securityType']])
    res['orig'].append({**base, **rec1})
    res['rr1'].append({**base, **rec2})

print('可回放', len(res['rr1']), '/', len(sel), '无路径', no_path, '基线一致率', dict(match))


def group_stats(recs, key):
    g = collections.defaultdict(list)
    for x in recs: g[key(x)].append(x)
    return {k: stat(v) for k, v in g.items()}


summ = {}
for tag in ('orig', 'rr1'):
    summ[tag] = {
        'by_pair': group_stats(res[tag], lambda x: (x['strategy'], x['cls'])),
        'by_strat': group_stats(res[tag], lambda x: x['strategy']),
        'by_cls': group_stats(res[tag], lambda x: x['cls']),
        'all': stat(res[tag]),
    }

for tag in ('orig', 'rr1'):
    d = summ[tag]['all']
    print(f"{tag}: n={d['n']} TP={d['tp']} SL={d['sl']} EXP={d['ex']} OPEN={d['op']} "
          f"仅止盈={d['r_tp']:.2%} 净胜={d['r_net']:.2%} 已平净胜={d['r_net_cl']:.2%} "
          f"均收={d['avg']:+.3f}% PF={d['pf']:.3f}")

with open(os.path.join(OUT, 'replay_1to1_winrate.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['口径', '策略', '类别', '可回放', '已平', 'OPEN', 'TP', 'SL', 'EXPIRED',
                '仅止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '盈亏比PF'])
    for tag, label in (('orig', '原规则(止损-15%)'), ('rr1', '1:1(止损=-止盈)')):
        for (s, c), d in sorted(summ[tag]['by_pair'].items()):
            w.writerow([label, s, c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        for s, d in sorted(summ[tag]['by_strat'].items()):
            w.writerow([label, s, '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        for c, d in sorted(summ[tag]['by_cls'].items()):
            w.writerow([label, '全体合计', c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        d = summ[tag]['all']
        w.writerow([label, '全体合计', '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['pf']:.3f}"])


def band(v):
    return 'b50' if v >= 50 else 'b40' if v >= 40 else 'b30' if v >= 30 else 'b0'


def cell(d, k, small=False):
    if d is None: return '<td class="na">-</td>'
    p = d[k] * 100
    return f'<td class="{band(p)}">{p:.2f}{" *" if small else ""}%</td>'


def blk(d):
    if d is None: return '<td class="na">-</td>' * 5
    sm = d['n'] < 30
    return (f'<td class="num">{d["n"]}</td>' + cell(d, 'r_tp', sm) + cell(d, 'r_net', sm)
            + f'<td class="pos" style="text-align:center">{d["avg"]:+.2f}%</td>'
            + f'<td class="num">{d["pf"]:.2f}</td>')


rows_html = []
for s in STRAT_CN.values():
    a = summ['orig']['by_pair'].get((s, '股票'))
    b = summ['orig']['by_pair'].get((s, 'ETF'))
    c = summ['rr1']['by_pair'].get((s, '股票'))
    d = summ['rr1']['by_pair'].get((s, 'ETF'))
    rows_html.append(f'<tr><td class="name">{html.escape(s)}</td>' + blk(a) + blk(b) + blk(c) + blk(d) + '</tr>')
rows_html.append('<tr class="total"><td class="name">全体合计</td>'
                 + blk(summ['orig']['by_cls'].get('股票')) + blk(summ['orig']['by_cls'].get('ETF'))
                 + blk(summ['rr1']['by_cls'].get('股票')) + blk(summ['rr1']['by_cls'].get('ETF')) + '</tr>')

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>2026信号 1:1 盈亏比回测</title><style>
body{{font-family:"Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1500px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.legend{{display:flex;gap:10px;margin:12px 0 16px;font-size:13px}}
.legend span{{padding:4px 10px;border-radius:4px;font-weight:600}}
.b50{{background:#fde2e2;color:#c0392b}} .b40{{background:#fdebd0;color:#b95a00}}
.b30{{background:#fdf3cd;color:#8a6d00}} .b0{{background:#e2f0e4;color:#1e7e34}}
.pos{{color:#c0392b;font-weight:600}} .na{{color:#9aa0a6}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 7px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5}} td.name{{text-align:left;font-weight:600}}
td.num{{font-variant-numeric:tabular-nums}} tr.total td{{outline:1px solid #bbbfc8;background:#fafbfc}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
</style></head><body><div class="wrap"><h1>2026 信号 · 1:1 盈亏比回测（策略 × 股票/ETF）</h1>
<div class="sub">回放 {len(res['rr1'])}/{len(sel)} 条实际建仓信号｜基线回放与文件出场一致率 {match['MATCH']/(match['MATCH']+match['DIFF']):.2%}｜1:1 = 止盈不变、止损收紧到 −止盈幅度（主流 +8%/−8%，弱市反弹 +6%/−6%），30 日到期、同日双触按止损、未扣成本</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<table><thead>
<tr><th rowspan="2">策略</th><th colspan="5" style="background:#eef3ff">原规则：+8% / −15% · 股票</th><th colspan="5" style="background:#eef3ff">原规则：+8% / −15% · ETF</th><th colspan="5" style="background:#fff2e8">1:1：+8% / −8% · 股票</th><th colspan="5" style="background:#fff2e8">1:1：+8% / −8% · ETF</th></tr>
<tr><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th></tr>
</thead><tbody>{''.join(rows_html)}</tbody></table>
<div class="note"><b>仅止盈</b>=先摸止盈且未先破止损；<b>净胜</b>=止盈+30日到期浮盈；<b>均收</b>=已平仓平均收益%；<b>PF</b>=盈利总额/亏损总额。<br>
<b>* 号</b>=样本&lt;30条。1:1 用本地 bars（含新浪补抓）回放，与后台复权口径存在约 11% 出场差异，结论看相对变化而非绝对值。</div>
</div></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('明细 →', os.path.join(OUT, 'replay_1to1_winrate.csv'))
print('HTML →', HTML)
