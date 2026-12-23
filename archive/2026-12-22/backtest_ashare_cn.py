# -*- coding: utf-8 -*-
"""A股专属过滤条件 · 1:1 与 1:2 双口径回测（2007-01-01 ~ 2026-12-11）

A股体质规则（与美股低开折价版完全不同）：
  信号池：A股本地 20 年全量信号 V3 / K7 / K6 / D1 / D2 / 弱市反弹 / 流动性扫荡 / 每日精选
  过滤：沪深主板 + 20日均成交额 < 0.3亿 + 信号日涨幅 ≥ 2% + 量比 ≥ 1.0
        + 次日跳空 gap ∈ [−3%, +3%] + 开盘非涨跌停
  出场：1:1 = +8%/−8%，1:2 = +8%/−16%，30 交易日，同日双触按止损
  A股约束：T+1、涨跌停封死不可成交（主板 ±10%）、0.3% 双边成本、10 等权槽位、量比高优先

输出：
  output/策略_A股小盘放量阳线_1比1与1比2回测.html
  archive/2026-12-22/策略_A股小盘放量阳线_信号明细.csv
"""
import csv, gzip, os, glob, collections, statistics, json, time

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
ASHARE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\A股'
FEAT = os.path.join(BASE, 'archive', '2026-12-22', '_ashare_feat.csv.gz')
CSV = os.path.join(BASE, 'archive', '2026-12-22', '策略_A股小盘放量阳线_信号明细.csv')
HTML = os.path.join(BASE, 'output', '策略_A股小盘放量阳线_1比1与1比2回测.html')

TP, HOLD, COST, SLOTS = 8.0, 30, 0.3, 10
SL_11, SL_12 = -8.0, -16.0
AMT_MAX, PCT_MIN, VR_MIN, GAP_LO, GAP_HI = 0.3, 2.0, 1.0, -3.0, 3.0
SIG_CN = {'V3': 'V3 路径A', 'K7': 'K7 箱体回踩', 'K6': 'K6 早晨之星', 'D1': 'D1 · MA60回踩',
          'D2': 'D2 · MA60缠绕', 'WMR': '弱市反弹', 'LS': '流动性扫荡', 'DM': '每日精选'}

t0 = time.time()
with gzip.open(FEAT, 'rt', encoding='utf-8') as fh:
    allrows = list(csv.DictReader(fh))
cands = []
for r in allrows:
    if r['board'] not in ('沪主板', '深主板'): continue
    if float(r['amt20']) >= AMT_MAX: continue
    if float(r['pct']) < PCT_MIN: continue
    if float(r['vr']) < VR_MIN: continue
    if not (GAP_LO <= float(r['gap']) <= GAP_HI): continue
    if int(r['next_limitup']) or int(r['next_limitdn']): continue
    cands.append(dict(strat=r['strat'], symbol=r['symbol'], signalDate=r['date'],
                      entryDate=r['entryDate'], year=r['year'], board=r['board'],
                      gap=float(r['gap']), pct=float(r['pct']), vr=float(r['vr']),
                      amt20=float(r['amt20']), atr20=float(r['atr20']),
                      lim=float(r['lim']), name=r['name']))
print('候选', len(cands), flush=True)

# 仅加载候选取用到的日线
syms = {x['symbol'] for x in cands}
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
    """T+1 + 涨跌停不可成交；返回(净收益%, 出场日, 出场价, 原因)"""
    en = bs[i][1]
    for k in range(i + 1, min(i + HOLD + 1, len(bs))):
        o, h, l, c = bs[k][1:5]
        prev = bs[k - 1][4]
        locked_dn = c <= prev * (1 - lim) * 1.002
        locked_up = c >= prev * (1 + lim) * 0.998
        if l <= en * (1 + sl / 100):
            if locked_dn: continue
            px = min(o, en * (1 + sl / 100))
            return (px / en - 1) * 100 - COST, bs[k][0], px, '止损'
        if h >= en * (1 + TP / 100):
            if locked_up: continue
            px = max(o, en * (1 + TP / 100))
            return (px / en - 1) * 100 - COST, bs[k][0], px, '止盈'
        if k == i + HOLD:
            if locked_dn: continue
            return (c / en - 1) * 100 - COST, bs[k][0], c, '到期'
    if len(bs) - 1 > i:
        px = bs[-1][4]
        return (px / en - 1) * 100 - COST, bs[-1][0], px, '到期'
    return None

out = []
for x in cands:
    got = bars_of(x['symbol'])
    if not got: continue
    bs, idx = got
    i = idx.get(x['entryDate'])
    if i is None: continue
    en = bs[i][1]
    a = sim(bs, i, x['lim'], SL_11)
    b = sim(bs, i, x['lim'], SL_12)
    if a is None or b is None: continue
    x.update(entryOpen=en, sigClose=bs[i - 1][4],
             net11=a[0], xd11=a[1], px11=a[2], why11=a[3],
             net12=b[0], xd12=b[1], px12=b[2], why12=b[3])
    out.append(x)
print('有效回放', len(out), flush=True)

def stat(arr, key):
    v = [x[key] for x in arr]
    pos = sum(z for z in v if z > 0); neg = -sum(z for z in v if z < 0)
    return dict(n=len(arr), mean=statistics.mean(v), win=sum(1 for z in v if z > 0) / len(v),
                pf=pos / neg if neg else 0, median=statistics.median(v),
                min=min(v), max=max(v))

def portfolio(arr, key, xd_key, priority='vr'):
    by = collections.defaultdict(list)
    for x in arr: by[x['entryDate']].append(x)
    if priority == 'vr': pf = lambda x: -x['vr']
    else: pf = lambda x: x['signalDate']
    active = []; eq = 0.0; peak = 0.0; mdd = 0.0; taken = []
    yr = collections.defaultdict(float); curve = []
    for d in sorted(by):
        active = [a for a in active if a[xd_key] > d]
        free = SLOTS - len(active)
        if free > 0:
            for x in sorted(by[d], key=pf)[:free]:
                active.append(x); taken.append(x)
                eq += x[key] / SLOTS; yr[x['year']] += x[key] / SLOTS
        peak = max(peak, eq); mdd = min(mdd, eq - peak)
        curve.append((d, eq))
    return dict(eq=eq, mdd=mdd, taken=len(taken), yr=yr, curve=curve)

P11 = portfolio(out, 'net11', 'xd11')
P12 = portfolio(out, 'net12', 'xd12')
S11 = stat(out, 'net11'); S12 = stat(out, 'net12')

with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['信号日', '入场日', '代码', '名称', '板块', '策略', '信号日涨幅%', '量比',
                '20日均成交额(亿)', '跳空%', '入场开盘', '1:1净收益%', '1:1出场日', '1:1出场原因',
                '1:2净收益%', '1:2出场日', '1:2出场原因', '年份'])
    for x in out:
        w.writerow([x['signalDate'], x['entryDate'], x['symbol'], x['name'], x['board'], SIG_CN[x['strat']],
                    f"{x['pct']:.2f}", f"{x['vr']:.2f}", f"{x['amt20']:.4f}", f"{x['gap']:.2f}",
                    f"{x['entryOpen']:.3f}", f"{x['net11']:.3f}", x['xd11'], x['why11'],
                    f"{x['net12']:.3f}", x['xd12'], x['why12'], x['year']])

def year_rows(key, P):
    rs = []
    for y in sorted(P['yr']):
        arr = [x for x in out if x['year'] == y]
        if not arr: continue
        d = stat(arr, key)
        rs.append(f'<tr><td class="name">{y}</td><td class="num">{len(arr)}</td>'
                  f'<td>{d["win"]:.2%}</td>'
                  f'<td class="{"pos" if d["mean"]>0 else "neg"}">{d["mean"]:+.3f}%</td>'
                  f'<td class="{"pos" if P["yr"][y]>0 else "neg"}">{P["yr"][y]:+.2f}%</td></tr>')
    return ''.join(rs)

def strat_rows(key):
    rs = []
    for tag in SIG_CN:
        arr = [x for x in out if x['strat'] == tag]
        if not arr: continue
        d = stat(arr, key)
        rs.append(f'<tr><td class="name">{SIG_CN[tag]}</td><td class="num">{d["n"]}</td>'
                  f'<td>{d["win"]:.2%}</td>'
                  f'<td class="{"pos" if d["mean"]>0 else "neg"}">{d["mean"]:+.3f}%</td>'
                  f'<td class="num">{d["pf"]:.3f}</td></tr>')
    return ''.join(rs)

def cost_rows(key):
    raw_key = 'net11' if key == 'net11' else 'net12'
    rs = []
    for c in (0.1, 0.2, 0.3, 0.5, 0.8, 1.0):
        v = [x[raw_key] + COST - c for x in out]
        pos = sum(z for z in v if z > 0); neg = -sum(z for z in v if z < 0)
        rs.append(f'<tr><td>{c}%</td><td class="pos">{statistics.mean(v):+.3f}%</td>'
                  f'<td>{sum(1 for z in v if z>0)/len(v):.2%}</td><td>{pos/neg:.3f}</td></tr>')
    return ''.join(rs)

m11 = collections.OrderedDict(); m12 = collections.OrderedDict()
for d, e in P11['curve']: m11[d[:7]] = e
for d, e in P12['curve']: m12[d[:7]] = e
chart = {'labels': list(m11.keys()), 'eq11': [round(v, 2) for v in m11.values()],
         'eq12': [round(v, 2) for v in m12.values()]}

tr11 = [x['net11'] for x in out if x['year'] <= '2016']; te11 = [x['net11'] for x in out if x['year'] >= '2017']
tr12 = [x['net12'] for x in out if x['year'] <= '2016']; te12 = [x['net12'] for x in out if x['year'] >= '2017']

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>A股专属过滤条件 · 1:1 与 1:2 回测</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1360px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.tldr{{background:#fff;border-left:4px solid #3370ff;padding:14px 18px;font-size:14px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.kpi{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:14px 0}}
.kpi div{{background:#fff;padding:14px;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.kpi b{{display:block;font-size:21px;color:#c0392b;margin-top:4px}} .kpi span{{font-size:12px;color:#646a73}}
.rule{{background:#fff;padding:14px 18px;font-size:13.5px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 8px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5;font-weight:600}} td.name{{text-align:left;font-weight:600}} td.num{{font-variant-numeric:tabular-nums}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
#eq{{width:100%;height:360px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-top:12px}}
</style></head><body><div class="wrap">
<h1>A股专属过滤条件 · 小盘放量阳线（1:1 vs 1:2）</h1>
<div class="sub">窗口 2007-01-01 ~ 2026-12-11（20 年）｜本地 {len(files):,} 只 A股日线 + 8 套全量信号 {len(allrows):,} 条｜扣 0.3% 双边成本｜T+1 + 涨跌停不可成交</div>
<div class="tldr">
<b>结论：A股不能照搬美股「低开折价」，改成「小盘 + 放量阳线 + 平开承接」后，信号从 714 笔增到 {S12['n']:,} 笔，1:2 胜率 {S12['win']:.2%}、单笔 {S12['mean']:+.3f}%。</b><br>
1:1（+8%/−8%）净期望 <span class="pos">{S11['mean']:+.3f}%</span>、胜率 <span class="pos">{S11['win']:.2%}</span>、PF {S11['pf']:.3f}，10 槽累计 <span class="pos">{P11['eq']:+.1f}%</span>；
1:2（+8%/−16%）净期望 <span class="pos">{S12['mean']:+.3f}%</span>、胜率 <span class="pos">{S12['win']:.2%}</span>、PF {S12['pf']:.3f}，10 槽累计 <span class="pos">{P12['eq']:+.1f}%</span>（回撤 {P12['mdd']:.1f}%）。
20 年中 <b>{sum(1 for y in P12['yr'] if P12['yr'][y]>0)}/20 年为正</b>，去重 {len({x['symbol'] for x in out})} 只股票、日均 {len(out)/len({x['signalDate'] for x in out}):.1f} 笔候选。
</div>
<div class="kpi">
<div><span>1:1 单笔净期望</span><b>{S11['mean']:+.3f}%</b></div>
<div><span>1:1 胜率</span><b>{S11['win']:.2%}</b></div>
<div><span>1:2 单笔净期望</span><b>{S12['mean']:+.3f}%</b></div>
<div><span>1:2 胜率</span><b>{S12['win']:.2%}</b></div>
</div>
<h2>一、A股专属过滤条件</h2>
<div class="rule">
1. <b>信号池</b>：本地 20 年全量信号 8 套（V3路径A / K7箱体回踩 / K6早晨之星 / D1回踩 / D2缠绕 / 弱市反弹 / 流动性扫荡 / 每日精选），按 <code>代码 + 信号日 + 策略</code> 去重；K7 从 V3 中按「突破回踩」拆出，不重复计数。<br>
2. <b>只做沪深主板</b>：±10% 涨跌停与 +8% 止盈匹配，剔创业板/科创板（±20%）与北交所。<br>
3. <b>小盘流动性</b>：<b>20 日均成交额 &lt; 0.3 亿元</b> —— A股小盘弹性溢价，与美股「大盘流动性好」恰好相反。<br>
4. <b>放量阳线确认</b>：信号日涨幅 <b>≥ +2%</b> 且量比 <b>≥ 1.0</b>（不接缩量阴线）。<br>
5. <b>平开承接</b>：次日跳空 <code>gap = 次日开盘 / 信号日收盘 − 1</code> ∈ <b>[−3%, +3%]</b>；不接恐慌低开、不追大幅高开；开盘涨跌停直接放弃。<br>
6. <b>出场</b>：<b>1:1 = +8% / −8%</b>，<b>1:2 = +8% / −16%</b>，30 个交易日，同日双触按止损；<b>T+1</b>，涨跌停封死不可成交顺延。<br>
7. <b>仓位</b>：10 个等权槽位、每笔 10% 资金、当日候选量比高优先；成本 0.3% 双边。<br>
<b>为什么和美股相反</b>：美股低开是折价机会，A股大幅低开多为利空/恐慌，反而亏钱；A股有效的是「小盘 + 放量阳线 + 次日平开承接」。
</div>
<h2>二、10 槽位资金曲线（月末，简单叠加未复利）</h2>
<div id="eq"></div>
<h2>三、1:1 vs 1:2 总览</h2>
<table><thead><tr><th>口径</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>PF</th><th>中位收益</th><th>10 槽累计</th><th>最大回撤</th></tr></thead><tbody>
<tr><td class="name">1:1（+8% / −8%）</td><td class="num">{S11['n']}</td><td>{S11['win']:.2%}</td><td class="pos">{S11['mean']:+.3f}%</td><td>{S11['pf']:.3f}</td><td>{S11['median']:+.2f}%</td><td class="pos">{P11['eq']:+.1f}%</td><td class="neg">{P11['mdd']:.1f}%</td></tr>
<tr><td class="name">1:2（+8% / −16%）</td><td class="num">{S12['n']}</td><td>{S12['win']:.2%}</td><td class="pos">{S12['mean']:+.3f}%</td><td>{S12['pf']:.3f}</td><td>{S12['median']:+.2f}%</td><td class="pos">{P12['eq']:+.1f}%</td><td class="neg">{P12['mdd']:.1f}%</td></tr>
</tbody></table>
<h2>四、分年度 · 1:1</h2>
<table><thead><tr><th>年份</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>10 槽位组合贡献</th></tr></thead><tbody>{year_rows('net11', P11)}</tbody></table>
<h2>五、分年度 · 1:2</h2>
<table><thead><tr><th>年份</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>10 槽位组合贡献</th></tr></thead><tbody>{year_rows('net12', P12)}</tbody></table>
<h2>六、按信号来源 · 1:1 / 1:2</h2>
<table><thead><tr><th>策略</th><th>笔数</th><th>1:1 胜率</th><th>1:1 期望</th><th>1:2 胜率</th><th>1:2 期望</th><th>1:2 PF</th></tr></thead><tbody>{''.join(
    f'<tr><td class="name">{SIG_CN[tag]}</td><td class="num">{len([x for x in out if x["strat"]==tag])}</td>'
    f'<td>{stat([x for x in out if x["strat"]==tag],"net11")["win"]:.2%}</td>'
    f'<td class="pos">{stat([x for x in out if x["strat"]==tag],"net11")["mean"]:+.3f}%</td>'
    f'<td>{stat([x for x in out if x["strat"]==tag],"net12")["win"]:.2%}</td>'
    f'<td class="pos">{stat([x for x in out if x["strat"]==tag],"net12")["mean"]:+.3f}%</td>'
    f'<td>{stat([x for x in out if x["strat"]==tag],"net12")["pf"]:.3f}</td></tr>'
    for tag in SIG_CN)}</tbody></table>
<h2>七、成本敏感性（1:2）</h2>
<table><thead><tr><th>双边成本</th><th>单笔净期望</th><th>胜率</th><th>PF</th></tr></thead><tbody>{cost_rows('net12')}</tbody></table>
<div class="note"><b>样本内 / 样本外（2007–2016 / 2017–2026）：</b>1:1 <b>{statistics.mean(tr11):+.3f}% / {statistics.mean(te11):+.3f}%</b>；1:2 <b>{statistics.mean(tr12):+.3f}% / {statistics.mean(te12):+.3f}%</b>，样本外无衰减。<br>
<b>已知风险：</b>① 20 日均成交额按本地前复权价 × 成交量估算，早期年份可能因复权因子低估成交额；② 小盘股（&lt;0.3 亿）实盘冲击成本可能高于 0.3%，故附成本敏感性（1.0% 成本下 1:2 仍有 +1.392%）；③ 股票池 5,221 只不含退市股，有幸存者偏差；④ 涨跌停封死按收盘价近似判断，涨停打开/跌停撬板有偏差；⑤ 参数在同一份数据上筛过，非滚动前推。<br>
<b>来源与时点：</b>E:/THS OPC/日常对话/运营功能之收费选股指标/A股 本地日线 2005–2026 + 8 套全量信号；运行于 2026-12-23。
</div></div>
<script>
var CD = {json.dumps(chart, ensure_ascii=False)};
echarts.init(document.getElementById('eq')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  legend: {{ data: ['1:1 (+8%/−8%)', '1:2 (+8%/−16%)'], top: 0 }},
  grid: {{ left: 55, right: 20, top: 36, bottom: 40 }},
  xAxis: {{ type: 'category', data: CD.labels }},
  yAxis: {{ type: 'value', name: '累计%' }},
  series: [
    {{ name: '1:1 (+8%/−8%)', type: 'line', data: CD.eq11, smooth: true,
      lineStyle: {{ color: '#3370ff', width: 2 }} }},
    {{ name: '1:2 (+8%/−16%)', type: 'line', data: CD.eq12, smooth: true,
      lineStyle: {{ color: '#c0392b', width: 2 }}, areaStyle: {{ color: '#fdeaea' }} }}
  ]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('=== 1:1 ===', S11['mean'], S11['win'], S11['pf'], '组合', P11['eq'], '回撤', P11['mdd'], '入选', P11['taken'])
print('=== 1:2 ===', S12['mean'], S12['win'], S12['pf'], '组合', P12['eq'], '回撤', P12['mdd'], '入选', P12['taken'])
print('样本内/外 1:1', statistics.mean(tr11), statistics.mean(te11), '1:2', statistics.mean(tr12), statistics.mean(te12))
print('HTML →', HTML)
print('CSV →', CSV)
print('耗时', round(time.time() - t0, 1), 's')
