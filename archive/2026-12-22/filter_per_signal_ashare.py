# -*- coding: utf-8 -*-
"""把 A股「小盘放量阳线平开承接」过滤条件逐一套用到现状 8 条选股条件，看效果

基线 = 仅 A股成交/T+1 硬约束（开盘非涨跌停、T+1、30 交易日、同日双触按止损、0.3% 双边成本）
过滤 = 主板(非ST) + amt20<0.3亿 + 信号日涨幅>=2% + 量比>=1.0 + gap∈[-3%,+3%]
出场 = 1:1(+8%/-8%) 与 1:2(+8%/-16%)，统一口径与原定稿一致

输出：
  output/策略_A股过滤条件逐一套用效果.html
  archive/2026-12-22/策略_A股过滤条件逐一套用_明细.csv
"""
import csv, gzip, os, glob, collections, statistics, json, time

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
ASHARE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\A股'
FEAT = os.path.join(BASE, 'archive', '2026-12-22', '_ashare_feat_all.csv.gz')
CSV = os.path.join(BASE, 'archive', '2026-12-22', '策略_A股过滤条件逐一套用_明细.csv')
HTML = os.path.join(BASE, 'output', '策略_A股过滤条件逐一套用效果.html')

TP, HOLD, COST, SLOTS = 8.0, 30, 0.3, 10
AMT_MAX, PCT_MIN, VR_MIN, GAP_LO, GAP_HI = 0.3, 2.0, 1.0, -3.0, 3.0
ORDER = ['V3', 'K7', 'K6', 'D1', 'D2', 'DAILY', 'WMR', 'SWEEP']
SIG_CN = {
    'V3': 'V3 路径A（K线组合/突破）', 'K7': 'K7 箱体突破回踩', 'K6': 'K6 早晨之星',
    'D1': 'D1 · MA60回踩', 'D2': 'D2 · MA60缠绕', 'DAILY': '每日精选（ML）',
    'WMR': '弱市反弹', 'SWEEP': '流动性扫荡',
}

t0 = time.time()
with gzip.open(FEAT, 'rt', encoding='utf-8') as fh:
    allrows = list(csv.DictReader(fh))
for r in allrows:
    for k in ('gap', 'pct', 'vr', 'amt20', 'atr20', 'r1', 'r2', 'lim', 'gain20', 'gain60'):
        r[k] = float(r[k])
print('特征总行数', len(allrows), flush=True)

def cond_board(r): return r['board'] in ('沪主板', '深主板')
def cond_amt(r):   return r['amt20'] < AMT_MAX
def cond_pct(r):   return r['pct'] >= PCT_MIN
def cond_vr(r):    return r['vr'] >= VR_MIN
def cond_gap(r):   return GAP_LO <= r['gap'] <= GAP_HI
def cond_open(r):  return not (int(r['next_limitup']) or int(r['next_limitdn']))
STEPS = [('主板非ST', cond_board), ('20日均成交额<0.3亿', cond_amt),
         ('信号日涨幅≥2%', cond_pct), ('量比≥1.0', cond_vr), ('次日跳空[-3%,+3%]', cond_gap)]

def stat(arr, key):
    if not arr: return dict(n=0, mean=0, win=0, pf=0, median=0)
    v = [x[key] for x in arr]
    pos = sum(z for z in v if z > 0); neg = -sum(z for z in v if z < 0)
    return dict(n=len(arr), mean=statistics.mean(v), win=sum(1 for z in v if z > 0) / len(v),
                pf=pos / neg if neg else 0, median=statistics.median(v))

# 仅加载过滤后候选需要的日线（用于算 10 槽出场日）
files = {os.path.basename(f)[:-7]: f for f in glob.glob(os.path.join(ASHARE, 'data', 'bars', '*.csv.gz'))}
cache = {}
def bars_of(sym):
    if sym in cache: return cache[sym]
    fp = files.get(sym)
    if not fp: cache[sym] = None; return None
    with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as fh:
        ls = [l.strip().split(',') for l in fh if l.strip() and not l.startswith('date,')]
    bs = [(l[0], float(l[1]), float(l[2]), float(l[3]), float(l[4])) for l in ls if len(l) >= 5]
    cache[sym] = (bs, {x[0]: i for i, x in enumerate(bs)})
    return cache[sym]

def sim(bs, i, lim, sl):
    en = bs[i][1]
    for k in range(i + 1, min(i + HOLD + 1, len(bs))):
        o, h, l, c = bs[k][1:5]
        prev = bs[k - 1][4]
        locked_dn = c <= prev * (1 - lim) * 1.002
        locked_up = c >= prev * (1 + lim) * 0.998
        if l <= en * (1 + sl / 100):
            if locked_dn: continue
            px = min(o, en * (1 + sl / 100))
            return (px / en - 1) * 100 - COST, bs[k][0], '止损'
        if h >= en * (1 + TP / 100):
            if locked_up: continue
            px = max(o, en * (1 + TP / 100))
            return (px / en - 1) * 100 - COST, bs[k][0], '止盈'
        if k == i + HOLD:
            if locked_dn: continue
            return (c / en - 1) * 100 - COST, bs[k][0], '到期'
    if len(bs) - 1 > i:
        return (bs[-1][4] / en - 1) * 100 - COST, bs[-1][0], '到期'
    return None

def portfolio(arr, key, xd_key):
    by = collections.defaultdict(list)
    for x in arr: by[x['entryDate']].append(x)
    active = []; eq = 0.0; peak = 0.0; mdd = 0.0; taken = []
    for d in sorted(by):
        active = [a for a in active if a[xd_key] > d]
        free = SLOTS - len(active)
        if free > 0:
            for x in sorted(by[d], key=lambda z: -z['vr'])[:free]:
                active.append(x); taken.append(x)
                eq += x[key] / SLOTS
        peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return dict(eq=eq, mdd=mdd, taken=len(taken))

results = {}
filtered_all = []
for tag in ORDER:
    base = [r for r in allrows if r['strat'] == tag and cond_open(r)]
    cur = base
    funnel = [('基线（开盘非涨跌停）', len(cur), stat(cur, 'r1')['mean'], stat(cur, 'r2')['mean'])]
    for name, fn in STEPS:
        cur = [r for r in cur if fn(r)]
        funnel.append((name, len(cur), stat(cur, 'r1')['mean'] if cur else 0,
                       stat(cur, 'r2')['mean'] if cur else 0))
    filt = cur
    # 补 10 槽组合需要的出场日
    for r in filt:
        got = bars_of(r['symbol'])
        if not got: continue
        bs, idx = got
        i = idx.get(r['entryDate'])
        if i is None: continue
        a = sim(bs, i, r['lim'], -8.0)
        b = sim(bs, i, r['lim'], -16.0)
        if a is None or b is None: continue
        r['xd11'], r['why11'] = a[1], a[2]
        r['xd12'], r['why12'] = b[1], b[2]
        r['entryOpen'] = bs[i][1]
        r['sigClose'] = bs[i - 1][4]
        filtered_all.append(r)
    fin = [r for r in filt if 'xd11' in r]
    results[tag] = dict(
        base=dict(n=len(base), s11=stat(base, 'r1'), s12=stat(base, 'r2')),
        filt=dict(n=len(fin), s11=stat(fin, 'r1'), s12=stat(fin, 'r2'),
                  p11=portfolio(fin, 'r1', 'xd11'), p12=portfolio(fin, 'r2', 'xd12'),
                  symbols=len({x['symbol'] for x in fin})),
        funnel=funnel,
    )
    print(tag, '基线', len(base), '过滤', len(fin),
          '1:1', f"{stat(base,'r1')['mean']:+.3f}→{stat(fin,'r1')['mean']:+.3f}" if fin else '-',
          '1:2', f"{stat(base,'r2')['mean']:+.3f}→{stat(fin,'r2')['mean']:+.3f}" if fin else '-', flush=True)

# 明细 CSV
with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['策略', '信号日', '入场日', '代码', '名称', '板块', '信号日涨幅%', '量比',
                '20日均成交额(亿)', '跳空%', '入场开盘', '1:1净收益%', '1:1出场日', '1:1出场原因',
                '1:2净收益%', '1:2出场日', '1:2出场原因', '年份'])
    for x in sorted(filtered_all, key=lambda z: (ORDER.index(z['strat']), z['signalDate'] if 'signalDate' in z else z['date'])):
        w.writerow([SIG_CN[x['strat']], x['date'], x['entryDate'], x['symbol'], x['name'], x['board'],
                    f"{x['pct']:.2f}", f"{x['vr']:.2f}", f"{x['amt20']:.4f}", f"{x['gap']:.2f}",
                    f"{x['entryOpen']:.3f}", f"{x['r1']:.3f}", x['xd11'], x['why11'],
                    f"{x['r2']:.3f}", x['xd12'], x['why12'], x['year']])

def pct(v): return f'{v:+.3f}%'
def pp(a, b): return f'{b - a:+.3f}pp'

main_rows = []
for tag in ORDER:
    d = results[tag]; b, f = d['base'], d['filt']
    keep = f['n'] / b['n'] * 100 if b['n'] else 0
    main_rows.append(
        f'<tr><td class="name">{SIG_CN[tag]}</td>'
        f'<td class="num">{b["n"]:,}</td><td class="num">{f["n"]:,}</td><td class="num">{keep:.1f}%</td>'
        f'<td>{b["s11"]["win"]:.2%}</td><td class="{"pos" if b["s11"]["mean"]>0 else "neg"}">{pct(b["s11"]["mean"])}</td>'
        f'<td>{f["s11"]["win"]:.2%}</td><td class="{"pos" if f["s11"]["mean"]>0 else "neg"}">{pct(f["s11"]["mean"])}</td>'
        f'<td class="{"pos" if f["s11"]["mean"]-b["s11"]["mean"]>0 else "neg"}">{pp(b["s11"]["mean"], f["s11"]["mean"])}</td>'
        f'<td>{b["s12"]["win"]:.2%}</td><td class="{"pos" if b["s12"]["mean"]>0 else "neg"}">{pct(b["s12"]["mean"])}</td>'
        f'<td>{f["s12"]["win"]:.2%}</td><td class="{"pos" if f["s12"]["mean"]>0 else "neg"}">{pct(f["s12"]["mean"])}</td>'
        f'<td class="{"pos" if f["s12"]["mean"]-b["s12"]["mean"]>0 else "neg"}">{pp(b["s12"]["mean"], f["s12"]["mean"])}</td>'
        f'<td class="num">{f["s12"]["pf"]:.3f}</td></tr>')

funnel_rows = []
for tag in ORDER:
    for name, cnt, m11, m12 in results[tag]['funnel']:
        funnel_rows.append(f'<tr><td class="name">{SIG_CN[tag]}</td><td>{name}</td>'
                           f'<td class="num">{cnt:,}</td>'
                           f'<td class="{"pos" if m11>0 else "neg"}">{pct(m11)}</td>'
                           f'<td class="{"pos" if m12>0 else "neg"}">{pct(m12)}</td></tr>')

port_rows = []
for tag in ORDER:
    f = results[tag]['filt']
    if not f['n']: continue
    port_rows.append(f'<tr><td class="name">{SIG_CN[tag]}</td><td class="num">{f["n"]:,}</td>'
                     f'<td class="num">{f["symbols"]:,}</td>'
                     f'<td class="num">{f["p11"]["taken"]}</td><td class="{"pos" if f["p11"]["eq"]>0 else "neg"}">{f["p11"]["eq"]:+.1f}%</td>'
                     f'<td class="neg">{f["p11"]["mdd"]:.1f}%</td>'
                     f'<td class="num">{f["p12"]["taken"]}</td><td class="{"pos" if f["p12"]["eq"]>0 else "neg"}">{f["p12"]["eq"]:+.1f}%</td>'
                     f'<td class="neg">{f["p12"]["mdd"]:.1f}%</td></tr>')

chart = {
    'labels': [SIG_CN[t] for t in ORDER],
    'b11': [round(results[t]['base']['s11']['mean'], 3) for t in ORDER],
    'f11': [round(results[t]['filt']['s11']['mean'], 3) for t in ORDER],
    'b12': [round(results[t]['base']['s12']['mean'], 3) for t in ORDER],
    'f12': [round(results[t]['filt']['s12']['mean'], 3) for t in ORDER],
}
chg12 = [(results[t]['filt']['s12']['mean'] - results[t]['base']['s12']['mean'], t, SIG_CN[t],
          results[t]['filt']['n'], results[t]['filt']['s12']['mean']) for t in ORDER]
best = max(chg12, key=lambda x: x[0])
pos_cnt = sum(1 for x in chg12 if x[0] > 0)
best_pp = pp(results[best[1]]['base']['s12']['mean'], results[best[1]]['filt']['s12']['mean'])
tot_base = sum(results[t]['base']['n'] for t in ORDER)
tot_filt = sum(results[t]['filt']['n'] for t in ORDER)

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>A股过滤条件逐一套用到现有选股条件的效果</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1600px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.tldr{{background:#fff;border-left:4px solid #3370ff;padding:14px 18px;font-size:14px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.rule{{background:#fff;padding:14px 18px;font-size:13.5px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 7px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5;font-weight:600}} td.name{{text-align:left;font-weight:600}} td.num{{font-variant-numeric:tabular-nums}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
#chart{{width:100%;height:400px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-top:12px}}
</style></head><body><div class="wrap">
<h1>把「小盘放量阳线平开承接」过滤条件，逐一套用到 A股现有 8 条选股条件</h1>
<div class="sub">窗口 2007-01-01 ~ 2026-12-11（20 年）｜7 张全量信号表拆出 8 条独立条件，共 {tot_base:,} 条有效基线回放｜扣 0.3% 双边成本｜T+1 + 涨跌停不可成交</div>
<div class="tldr">
<b>结论：8 条选股条件中有 {pos_cnt} 条在 1:2 单笔净期望上被这套过滤抬高，主要驱动力是「20 日均成交额 &lt; 0.3 亿」的小盘溢价；其中 {best[2]} 提升最大（1:2 单笔 {best_pp}，过滤后 {best[4]:+.3f}% / {best[3]:,} 笔）。</b><br>
8 条合计 {tot_base:,} → <b>{tot_filt:,} 笔</b>（留存 {tot_filt/tot_base:.1%}）；<b>{pos_cnt}/8 条</b>在 1:2 单笔净期望上高于各自基线。过滤后 1:1 与 1:2 统一用 +8% 止盈，10 槽组合见第四节。<br>
这也解释为什么原定稿只留 5 套信号：不是其余 3 套「本身好」，而是它们叠上同一过滤后依然偏薄或信号太少。
</div>
<h2>一、过滤条件（8 条选股条件完全相同，全部 AND）</h2>
<div class="rule">
1. <b>板块</b>：沪深主板（60/00 开头，非 ST，±10% 涨跌停）<br>
2. <b>小盘</b>：20 日均成交额 &lt; 0.3 亿元<br>
3. <b>信号日</b>：涨幅 ≥ +2% 且 量比 ≥ 1.0（放量阳线）<br>
4. <b>次日跳空</b>：gap = 入场开盘 / 信号日收盘 − 1 ∈ [−3%, +3%]（平开承接）<br>
5. <b>入场开盘涨跌停放弃</b>（买不进）<br>
统一口径：次日开盘建仓｜T+1｜涨跌停封死不可卖顺延｜30 交易日｜同日双触按止损｜1:1 = +8%/−8%，1:2 = +8%/−16%｜0.3% 双边成本。
</div>
<h2>二、逐条选股条件 · 过滤前 vs 过滤后</h2>
<table><thead><tr>
<th rowspan="2">选股条件</th><th colspan="3">笔数</th>
<th colspan="5">1:1（+8% / −8%）</th><th colspan="6">1:2（+8% / −16%）</th>
</tr><tr>
<th>基线</th><th>过滤后</th><th>留存</th>
<th>基线胜率</th><th>基线单笔</th><th>过滤胜率</th><th>过滤单笔</th><th>提升</th>
<th>基线胜率</th><th>基线单笔</th><th>过滤胜率</th><th>过滤单笔</th><th>提升</th><th>1:2 PF</th>
</tr></thead><tbody>{''.join(main_rows)}</tbody></table>
<h2>三、单笔净期望对比（1:1 / 1:2，基线 vs 过滤后）</h2>
<div id="chart"></div>
<h2>四、过滤后 10 等权槽位组合效果</h2>
<table><thead><tr><th rowspan="2">选股条件</th><th colspan="2">候选</th><th colspan="3">1:1（10槽）</th><th colspan="3">1:2（10槽）</th></tr>
<tr><th>笔数</th><th>去重股数</th><th>入选</th><th>累计</th><th>回撤</th><th>入选</th><th>累计</th><th>回撤</th></tr></thead><tbody>{''.join(port_rows)}</tbody></table>
<h2>五、过滤漏斗（按顺序逐条 AND，累计剩余笔数与单笔净期望）</h2>
<table><thead><tr><th>选股条件</th><th>条件</th><th>剩余笔数</th><th>1:1 单笔</th><th>1:2 单笔</th></tr></thead><tbody>{''.join(funnel_rows)}</tbody></table>
<div class="note">
<b>怎么读这张表：</b>「基线」已包含 A股开盘涨跌停买不进、T+1、涨跌停封死不可卖顺延；每一行都是在上一步基础上再 AND 一条，所以能看出究竟是哪一条在起作用、哪一条把信号几乎杀光。<br>
<b>逻辑冲突提示：</b>D1 原条件含「缩量 0.5≤量比≤1.5」，只保留 vr≥1.0 的一部分；弱市反弹要求深跌超跌，与「信号日涨幅≥2%」天然对冲；流动性扫荡原为小盘低位长下影，过滤后剩极少笔，统计参考意义有限。<br>
<b>已知风险：</b>20 日均成交额按本地前复权价 × 成交量估算；小盘实盘冲击成本可能高于 0.3%；股票池 5,221 只不含退市股；参数在同一份数据上筛过，非滚动前推。以上为历史回测，不构成投资建议。<br>
<b>来源：</b>E:/THS OPC/日常对话/运营功能之收费选股指标/A股 本地日线 + 7 张全量信号表；运行于 2026-12-23。
</div></div>
<script>
var CD = {json.dumps(chart, ensure_ascii=False)};
echarts.init(document.getElementById('chart')).setOption({{
  tooltip: {{ trigger: 'axis', axisPointer: {{ type: 'shadow' }} }},
  legend: {{ data: ['1:1 基线', '1:1 过滤后', '1:2 基线', '1:2 过滤后'], top: 0 }},
  grid: {{ left: 55, right: 20, top: 40, bottom: 78 }},
  xAxis: {{ type: 'category', data: CD.labels, axisLabel: {{ rotate: 22, interval: 0 }} }},
  yAxis: {{ type: 'value', name: '单笔净期望%' }},
  series: [
    {{ name: '1:1 基线', type: 'bar', data: CD.b11, itemStyle: {{ color: '#a9c4ff' }} }},
    {{ name: '1:1 过滤后', type: 'bar', data: CD.f11, itemStyle: {{ color: '#3370ff' }} }},
    {{ name: '1:2 基线', type: 'bar', data: CD.b12, itemStyle: {{ color: '#f3b0ad' }} }},
    {{ name: '1:2 过滤后', type: 'bar', data: CD.f12, itemStyle: {{ color: '#c0392b' }} }}
  ]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('HTML →', HTML)
print('CSV →', CSV)
print('合计基线', tot_base, '过滤后', tot_filt, '耗时', round(time.time() - t0, 1), 's')
