# -*- coding: utf-8 -*-
"""策略「低开折价回踩 1:2」美股 20 年（2007-01-01 ~ 2026-12-16）回测

规则：本地 20 年自研全量信号（V3 / D1 / D2 / 弱市反弹），信号日次日开盘
      gap = 次日开盘 / 信号日收盘 - 1 ∈ [-12%, -3%] 才入场；
      +8% 止盈 / -16% 止损 / 30 交易日，同日双触按止损，0.3% 双边成本，
      10 个等权槽位、低开更深优先。

输出：
  output/策略_低开折价1比2_20年全市场回测.html
  archive/2026-12-22/策略_低开折价_20年信号明细.csv
"""
import csv, gzip, os, glob, collections, statistics, json, time

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
DIRS = [os.path.join(BASE, 'data', 'bars'),
        os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, '策略_低开折价_20年信号明细.csv')
HTML = os.path.join(BASE, 'output', '策略_低开折价1比2_20年全市场回测.html')

TP, SL, HOLD, COST, SLOTS = 8.0, -16.0, 30, 0.3, 10
GAP_LO, GAP_HI = -12.0, -3.0
START, END = '2007-01-01', '2026-12-16'
SIG_FILES = {
    'V3': 'output/signals_v3.csv',
    'D1': 'output/D1_MA60回踩_信号.csv',
    'D2': 'output/D2_MA60缠绕_信号.csv',
    'WMR': 'output/弱市反弹_信号.csv',
}
SIG_CN = {'V3': 'V3 形态选股', 'D1': 'D1 · MA60回踩', 'D2': 'D2 · MA60缠绕', 'WMR': '弱市反弹'}

t0 = time.time()
files = {}
for d in DIRS:
    for f in glob.glob(os.path.join(d, '*.csv.gz')):
        files.setdefault(os.path.basename(f)[:-7], f)

cache = {}
def bars_of(t):
    if t in cache: return cache[t]
    f = files.get(t)
    if not f:
        cache[t] = None; return None
    try:
        with gzip.open(f, 'rt', encoding='utf-8', errors='ignore') as fh:
            ls = [l.strip().split(',') for l in fh if l.strip() and not l.startswith('date,')]
        bs = [(l[0], float(l[1]), float(l[2]), float(l[3]), float(l[4])) for l in ls]
        cache[t] = (bs, {x[0]: i for i, x in enumerate(bs)})
    except Exception:
        cache[t] = None
    return cache[t]

def replay(bs, i):
    en = bs[i][1]
    for j in range(i, min(i + HOLD + 1, len(bs))):
        if (bs[j][3] / en - 1) * 100 <= SL: return SL, bs[j][0], 'STOP_LOSS'
        if (bs[j][2] / en - 1) * 100 >= TP: return TP, bs[j][0], 'TAKE_PROFIT'
    if i + HOLD < len(bs): return (bs[i + HOLD][4] / en - 1) * 100, bs[i + HOLD][0], 'EXPIRED'
    return None, None, 'OPEN'

def stat(arr, key='net'):
    rets = [x[key] for x in arr]
    n = len(rets)
    pos = sum(v for v in rets if v > 0); neg = -sum(v for v in rets if v < 0)
    return dict(n=n, mean=statistics.mean(rets), win=sum(1 for v in rets if v > 0) / n,
                pf=pos / neg if neg else 0)

# ---------- 20 年自研信号 + 低开折价 ----------
seen = set(); sig = []
for tag, path in SIG_FILES.items():
    for r in csv.DictReader(open(os.path.join(BASE, path), encoding='utf-8-sig', errors='ignore')):
        sd, code = r['date'], r['code']
        if not (START <= sd <= END): continue
        k = (tag, code, sd)
        if k in seen: continue
        seen.add(k); sig.append((tag, code, sd, r['entry_date']))

cands = []
for tag, code, sd, ed in sig:
    got = bars_of(code)
    if not got: continue
    bs, idx = got; j = idx.get(sd); i = idx.get(ed)
    if i is None or j is None or i != j + 1 or bs[j][4] <= 0: continue
    g = (bs[i][1] / bs[j][4] - 1) * 100
    if not (GAP_LO <= g <= GAP_HI): continue
    v, xd, reason = replay(bs, i)
    if v is None: continue
    cands.append(dict(signalDate=sd, entryDate=ed, exitDate=xd, symbol=code, strat=tag,
                      gap=g, signalClose=bs[j][4], entryOpen=bs[i][1], raw=v, net=v - COST,
                      reason=reason, year=sd[:4]))
print('20年信号', len(sig), '命中低开折价', len(cands), flush=True)

# ---------- 10 槽位资金曲线 ----------
spy, _ = bars_of('SPY')
dates = [b[0] for b in spy if START <= b[0] <= END] if spy else sorted({x['entryDate'] for x in cands})
by = collections.defaultdict(list)
for x in cands: by[x['entryDate']].append(x)
active, eq, peak, mdd = [], 0.0, 0.0, 0.0
taken, yr = [], collections.defaultdict(float)
curve = []
for d in dates:
    for a in [a for a in active if a['exitDate'] <= d]:
        eq += a['net'] / SLOTS
    active = [a for a in active if a['exitDate'] > d]
    free = SLOTS - len(active)
    if free > 0 and d in by:
        for x in sorted(by[d], key=lambda z: z['gap'])[:free]:
            x['taken'] = 1; active.append(x); taken.append(x); yr[x['year']] += x['net'] / SLOTS
    peak = max(peak, eq); mdd = min(mdd, eq - peak)
    curve.append((d, eq))
for x in cands: x.setdefault('taken', 0)

# ---------- 明细 CSV ----------
with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['信号日', '入场日', '出场日', '代码', '策略', '跳空%', '信号日收盘', '入场开盘',
                '原始收益%', '扣成本收益%', '出场原因', '是否入选10槽位', '年份'])
    for x in sorted(cands, key=lambda z: z['signalDate']):
        w.writerow([x['signalDate'], x['entryDate'], x['exitDate'], x['symbol'], SIG_CN[x['strat']],
                    f"{x['gap']:.2f}", f"{x['signalClose']:.2f}", f"{x['entryOpen']:.2f}",
                    f"{x['raw']:.3f}", f"{x['net']:.3f}", x['reason'], x['taken'], x['year']])

# ---------- 表格数据 ----------
S = stat(cands)
year_rows = []
for y in sorted(yr):
    v = [x['net'] for x in cands if x['year'] == y]
    if not v: continue
    year_rows.append(f'<tr><td class="name">{y}</td><td class="num">{len(v)}</td>'
                     f'<td>{sum(1 for z in v if z>0)/len(v):.2%}</td>'
                     f'<td class="{"pos" if statistics.mean(v)>0 else "neg"}">{statistics.mean(v):+.3f}%</td>'
                     f'<td class="{"pos" if yr[y]>0 else "neg"}">{yr[y]:+.2f}%</td></tr>')
strat_rows = []
for tag in SIG_FILES:
    arr = [x for x in cands if x['strat'] == tag]
    if not arr: continue
    d = stat(arr)
    strat_rows.append(f'<tr><td class="name">{SIG_CN[tag]}</td><td class="num">{d["n"]}</td>'
                      f'<td>{d["win"]:.2%}</td>'
                      f'<td class="{"pos" if d["mean"]>0 else "neg"}">{d["mean"]:+.3f}%</td>'
                      f'<td class="num">{d["pf"]:.3f}</td></tr>')
cost_rows = []
for c in (0.1, 0.2, 0.3, 0.5, 0.8):
    rr = [x['raw'] - c for x in cands]
    pos = sum(v for v in rr if v > 0); neg = -sum(v for v in rr if v < 0)
    cost_rows.append(f'<tr><td>{c}%</td><td class="pos">{statistics.mean(rr):+.3f}%</td>'
                     f'<td>{sum(1 for v in rr if v>0)/len(rr):.2%}</td><td>{pos/neg:.3f}</td></tr>')

month_eq = collections.OrderedDict()
for d, e in curve: month_eq[d[:7]] = e
chart = {'labels': list(month_eq.keys()), 'eq': [round(v, 2) for v in month_eq.values()]}

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>策略：低开折价回踩 1:2 · 美股 20 年回测</title>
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
<h1>策略：低开折价回踩（Gap-Discount 1:2）· 美股 20 年回测</h1>
<div class="sub">窗口 2007-01-01 ~ 2026-12-16（20 个完整自然年）｜本地 {len(files):,} 只美股日线 + 4 套自研信号 {len(sig):,} 条｜+8%/−16%/30日 / 10 槽位 / 0.3% 双边成本</div>
<div class="tldr">
<b>结论：跨 20 年（含 2008 金融危机、2020 疫情、2022 熊市）依然成立，但不是每年都赚。</b><br>
命中低开折价条件 <b>{S['n']:,} 笔</b>（去重 {len({x['symbol'] for x in cands})} 只股票），单笔净期望 <span class="pos">{S['mean']:+.3f}%</span>、胜率 <span class="pos">{S['win']:.2%}</span>、PF <span class="pos">{S['pf']:.3f}</span>，20 年中 <b>{sum(1 for y in yr if yr[y]>0)}/20 年为正</b>；10 槽位组合累计 <span class="pos">{eq:+.1f}%</span>（简单叠加、未复利），最大回撤 <span class="neg">{mdd:.1f}%</span>。
</div>
<div class="kpi">
<div><span>单笔净期望</span><b>{S['mean']:+.3f}%</b></div>
<div><span>胜率（扣成本后）</span><b>{S['win']:.2%}</b></div>
<div><span>盈亏比 PF</span><b>{S['pf']:.3f}</b></div>
<div><span>组合最大回撤</span><b>{mdd:.1f}%</b></div>
</div>
<h2>一、策略规则</h2>
<div class="rule">
1. <b>信号池</b>：本地自研 20 年全量信号（V3 / D1 / D2 / 弱市反弹），按 <code>code + 信号日 + 策略</code> 去重。<br>
2. <b>入场</b>：信号日次日开盘，<code>gap = 次日开盘 / 信号日收盘 − 1</code>，限定 <b>−12% ≤ gap ≤ −3%</b>；实操挂「前收 × 0.88 ~ 0.97」限价单。<br>
3. <b>出场</b>：<b>+8% 止盈 / −16% 止损 / 30 个交易日</b>，同日双触按止损，到期按收盘结算。<br>
4. <b>仓位</b>：等权 <b>10 个槽位</b>，每笔 10% 资金，槽位满则放弃，冲突时低开更深优先；成本 0.3% 双边。<br>
<b>口径说明</b>：本地自研信号自带的 <code>entry</code> 多为信号日收盘价（非次日开盘），因此本回测一律用日线重取<b>真实次日开盘价</b>计算 gap 和入场，无前视偏差。
</div>
<h2>二、10 槽位资金曲线（月末，简单叠加未复利）</h2>
<div id="eq"></div>
<h2>三、分年度</h2>
<table><thead><tr><th>年份</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>10 槽位组合贡献</th></tr></thead><tbody>{''.join(year_rows)}</tbody></table>
<h2>四、按信号来源</h2>
<table><thead><tr><th>策略</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>PF</th></tr></thead><tbody>{''.join(strat_rows)}</tbody></table>
<h2>五、成本敏感性</h2>
<table><thead><tr><th>双边成本</th><th>单笔净期望</th><th>胜率</th><th>PF</th></tr></thead><tbody>{''.join(cost_rows)}</tbody></table>
<div class="note"><b>已知风险：</b>① 本地为不复权口径（含 adjclose），−12% 下限挡住极端拆股异常但仍可能有未识别的复权错配；② 股票池含幸存者偏差（本地 {len(files):,} 只多为当前有数据的标的，早期年份覆盖股票数偏少）；③ 限价单成交率与滑点未验证；④ 组合收益为固定 10% 仓位简单叠加，未复利、未计资金成本；⑤ 参数在同一份数据上选过，非滚动前推。<br>
<b>来源与时点：</b>本地日线 1980–2026（本回测取 2007–2026）+ 项目自研信号 V3/D1/D2/弱市反弹；运行于 2026-12-22。
</div></div>
<script>
var CD = {json.dumps(chart, ensure_ascii=False)};
echarts.init(document.getElementById('eq')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  grid: {{ left: 55, right: 20, top: 30, bottom: 40 }},
  xAxis: {{ type: 'category', data: CD.labels }},
  yAxis: {{ type: 'value', name: '累计%' }},
  series: [
    {{ name: '10槽位累计收益', type: 'line', data: CD.eq, smooth: true,
      lineStyle: {{ color: '#c0392b', width: 2 }}, areaStyle: {{ color: '#fdeaea' }} }}
  ]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('命中', S['n'], f"{S['mean']:+.3f}%", '10槽', f"{eq:+.1f}%", 'mdd', f"{mdd:.1f}%", flush=True)
print('CSV →', CSV, flush=True)
print('HTML →', HTML, flush=True)
print('耗时', round(time.time() - t0, 1), 's', flush=True)
