# -*- coding: utf-8 -*-
"""5 年全历史信号：同时按「美股原本规则」与「1:1 盈亏比」本地回放。

口径与 replay_1to1.py 完全一致：
  - 信号日收盘价建仓（用建仓日 entryDate 收盘价作锚点）
  - 原本规则：tp=takeProfitPct(默认8), sl=stopLossPct(默认-15), mh=maxHoldingDays(默认30)
  - 1:1：tp 不变，sl=-tp（主流 +8%/-8%，弱市反弹 +6%/-6%），mh 不变
  - 同日双触按止损；到期按第 mh 日收盘结算；未扣成本
  - 仅止盈 = 先摸止盈且未先破止损 ÷ 全部可回放；净胜 = 已平仓盈利 ÷ 全部可回放
"""
import csv, os, gzip, collections, html

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
HTML_CMP = os.path.join(BASE, 'output', '5年信号_原本规则vs1比1_策略股票ETF.html')
HTML_MAIN = os.path.join(BASE, 'output', '5年信号各策略准确率_着色.html')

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
    o2, v2 = replay(bs, i, tp, -tp, mh)
    match['MATCH' if o1 == r['exitReason'] else 'DIFF'] += 1
    base = dict(strategy=STRAT_CN[r['strategyCode']], cls=CLASS_CN[r['securityType']],
                year=r['signalDate'][:4])
    res['orig'].append({**base, 'out': o1, 'ret': v1})
    res['rr1'].append({**base, 'out': o2, 'ret': v2})

print('可回放', len(res['rr1']), '/', len(sel), '无路径', no_path,
      '基线一致率', f"{match['MATCH']/(match['MATCH']+match['DIFF']):.2%}", flush=True)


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
        'by_year': group_stats(res[tag], lambda x: x['year']),
        'all': stat(res[tag]),
    }

for tag in ('orig', 'rr1'):
    d = summ[tag]['all']
    print(f"{tag}: n={d['n']} TP={d['tp']} SL={d['sl']} EXP={d['ex']} OPEN={d['op']} "
          f"仅止盈={d['r_tp']:.2%} 净胜={d['r_net']:.2%} 已平净胜={d['r_net_cl']:.2%} "
          f"均收={d['avg']:+.3f}% PF={d['pf']:.3f}", flush=True)

with open(os.path.join(OUT, 'signals_all_1to1_winrate.csv'), 'w', newline='', encoding='utf-8-sig') as f:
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


def blk(d, with_n=True):
    if d is None: return '<td class="na">-</td>' * (5 if with_n else 4)
    sm = d['n'] < 30
    a = f'<td class="num">{d["n"]}</td>' if with_n else ''
    return (a + cell(d, 'r_tp', sm) + cell(d, 'r_net', sm)
            + f'<td class="{"pos" if d["avg"] > 0 else "neg"}">{d["avg"]:+.2f}%</td>'
            + f'<td class="num">{d["pf"]:.2f}</td>')


rows_html = []
for s in STRAT_CN.values():
    rows_html.append('<tr><td class="name">' + html.escape(s) + '</td>'
                     + blk(summ['orig']['by_pair'].get((s, '股票')))
                     + blk(summ['orig']['by_pair'].get((s, 'ETF')))
                     + blk(summ['rr1']['by_pair'].get((s, '股票')))
                     + blk(summ['rr1']['by_pair'].get((s, 'ETF'))) + '</tr>')
rows_html.append('<tr class="total"><td class="name">全体合计</td>'
                 + blk(summ['orig']['by_cls'].get('股票')) + blk(summ['orig']['by_cls'].get('ETF'))
                 + blk(summ['rr1']['by_cls'].get('股票')) + blk(summ['rr1']['by_cls'].get('ETF')) + '</tr>')

year_html = []
for y in sorted(summ['orig']['by_year']):
    year_html.append(f'<tr><td class="name">{y}</td>'
                     + blk(summ['orig']['by_year'][y], False)
                     + blk(summ['rr1']['by_year'].get(y), False) + '</tr>')

STYLE = '''<style>
body{font-family:"Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}
.wrap{max-width:1500px;margin:0 auto} h1{font-size:22px;margin:0 0 6px} h2{font-size:16px;margin:26px 0 10px}
.sub{color:#646a73;font-size:13px;margin-bottom:14px}
.legend{display:flex;gap:10px;margin:12px 0 16px;font-size:13px}
.legend span{padding:4px 10px;border-radius:4px;font-weight:600}
.b50{background:#fde2e2;color:#c0392b} .b40{background:#fdebd0;color:#b95a00}
.b30{background:#fdf3cd;color:#8a6d00} .b0{background:#e2f0e4;color:#1e7e34}
.pos{color:#c0392b;font-weight:600} .neg{color:#1e7e34;font-weight:600} .na{color:#9aa0a6}
table{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}
th,td{border:1px solid #e5e6eb;padding:6px 7px;text-align:center;white-space:nowrap}
th{background:#f2f3f5} td.name{text-align:left;font-weight:600}
td.num{font-variant-numeric:tabular-nums} tr.total td{outline:1px solid #bbbfc8;background:#fafbfc}
.note{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}
</style>'''

NOTE = (f'<div class="note"><b>仅止盈</b>=先摸止盈且未先破止损 ÷ 全部可回放；'
        f'<b>净胜</b>=止盈 + 到期浮盈 ÷ 全部可回放；'
        f'<b>均收</b>=已平仓平均收益%；<b>PF</b>=盈利总额/亏损总额；'
        f'<b>* 号</b>=样本&lt;30条。<br>'
        f'<b>各策略实际参数（取自信号文件）：</b>主流策略 +8% 止盈 / −15% 止损 / 30 日；'
        f'<b>弱市反弹特殊</b>——止盈 +6%~+8%（中位 7.12%）、止损 −3%~−13.9%（中位 −3.56%，163/467 条为 −3%）、'
        f'持有 10 日，因此它的「原本规则」止损远紧于 −15%，1:1 口径（止损 = −止盈幅度，约 −6%~−8%）'
        f'反而比原本规则更宽松，这是弱市反弹 1:1 胜率高于原本规则的原因。<br>'
        f'<b>数据口径：</b>本地不复权日线（data/bars + 新浪补抓），可回放 {len(res["rr1"]):,}/{len(sel):,} 条'
        f'（{len(res["rr1"])/len(sel):.2%}）；基线回放与接口出场一致率 '
        f'{match["MATCH"]/(match["MATCH"]+match["DIFF"]):.2%}，与后台复权口径存在差异，结论看两套口径的相对变化。'
        f'同日双触按止损，未扣交易成本。</div>')

cmp_table = f'''<table><thead>
<tr><th rowspan="2">策略</th><th colspan="5" style="background:#eef3ff">美股原本规则 · 股票 ES</th><th colspan="5" style="background:#eef3ff">美股原本规则 · ETF CE</th><th colspan="5" style="background:#fff2e8">1:1 · 股票 ES</th><th colspan="5" style="background:#fff2e8">1:1 · ETF CE</th></tr>
<tr><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>建仓</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th></tr>
</thead><tbody>{''.join(rows_html)}</tbody></table>'''

year_table = f'''<table><thead>
<tr><th rowspan="2">年份</th><th colspan="4" style="background:#eef3ff">美股原本规则 (+8%/−15%)</th><th colspan="4" style="background:#fff2e8">1:1 (+8%/−8%)</th></tr>
<tr><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th><th>仅止盈</th><th>净胜</th><th>均收</th><th>PF</th></tr>
</thead><tbody>{''.join(year_html)}</tbody></table>'''

doc_cmp = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>5年信号 原本规则 vs 1:1 盈亏比</title>{STYLE}</head><body><div class="wrap">
<h1>5 年全历史信号 · 原本规则 vs 1:1 盈亏比（策略 × 股票/ETF）</h1>
<div class="sub">信号日 2021-01-04 ~ 2026-12-17｜可回放 {len(res['rr1']):,} 条｜原本规则按各策略信号自带参数（主流 +8%/−15%/30日，弱市反弹 +6%~+8%/−3%~−13.9%/10日）；1:1：止盈不变、止损 = −止盈幅度，到期日不变</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<h2>一、各策略 × 股票/ETF：两套口径对照</h2>
{cmp_table}
<h2>二、按年度：两套口径对照</h2>
{year_table}
{NOTE}
</div></body></html>'''
open(HTML_CMP, 'w', encoding='utf-8').write(doc_cmp)
print('对照报告 →', HTML_CMP, flush=True)

# 在原 5 年报告末尾追加第五、六章（保留原有内容完全不变）
if os.path.exists(HTML_MAIN):
    doc_main = open(HTML_MAIN, encoding='utf-8').read()
    marker = '</div></body></html>'
    # 先去掉旧的第五、六章，保证重复运行时表头与说明可更新
    cut = doc_main.find('<h2>五、')
    if cut != -1:
        doc_main = doc_main[:cut]
    extra = ('<h2>五、美股原本规则 vs 1:1 盈亏比（策略 × 股票/ETF，本地回放）</h2>'
             + cmp_table
             + '<h2>六、按年度：两套口径对照</h2>'
             + year_table
             + NOTE)
    if marker not in doc_main:
        doc_main = doc_main.rstrip() + '\n'
    doc_main = doc_main + extra + '\n' + marker
    open(HTML_MAIN, 'w', encoding='utf-8').write(doc_main)
    print('已更新主报告第五、六章 →', HTML_MAIN, flush=True)
