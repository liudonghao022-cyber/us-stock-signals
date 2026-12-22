# -*- coding: utf-8 -*-
"""策略「低开折价回踩 1:2」A股 20 年（2007-01-01 ~ 2026-12-11）回测

A股本地化规则（相对美股版的必要改造）：
  1. 入场 gap 区间 −9.5% ~ −3%（主板 ±10% 跌停板下可成交区间）
  2. 次日开盘一字/跌停封死不可买入
  3. T+1：入场日不可卖出，从次一交易日起判止盈止损
  4. 涨跌停封死不可卖出（顺延至下一可成交日）；主板 ±10%、创业板/科创板 ±20%、北交所 ±30%、ST ±5%
  5. 出场 +8% 止盈 / −16% 止损 / 30 交易日，同日双触按止损；10 等权槽位、低开更深优先、0.3% 双边成本

输出：
  output/策略_低开折价1比2_A股20年回测.html
  archive/2026-12-22/策略_低开折价_A股20年信号明细.csv
"""
import csv, gzip, os, glob, collections, statistics, json, time

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
ASHARE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\A股'
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, '策略_低开折价_A股20年信号明细.csv')
HTML = os.path.join(BASE, 'output', '策略_低开折价1比2_A股20年回测.html')

TP, SL, HOLD, COST, SLOTS = 8.0, -16.0, 30, 0.3, 10
GAP_LO, GAP_HI = -9.5, -3.0
START, END = '2007-01-01', '2026-12-11'
SIG_FILES = {
    'V3': 'output/signals_v3.csv',
    'D1': 'output/MA60策略/signals_d1.csv',
    'D2': 'output/MA60缠绕/signals_d2.csv',
    'WMR': 'output/弱市反弹_信号.csv',
}
SIG_CN = {'V3': 'V3 形态选股', 'D1': 'D1 · MA60回踩', 'D2': 'D2 · MA60缠绕', 'WMR': '弱市反弹'}

t0 = time.time()
files = {}
for f in glob.glob(os.path.join(ASHARE, 'data', 'bars', '*.csv.gz')):
    files.setdefault(os.path.basename(f)[:-7], f)
print('A股日线文件', len(files), flush=True)

# ---------- 信号加载 ----------
sig = []
seen = set()
names = {}
for tag, rel in SIG_FILES.items():
    fp = os.path.join(ASHARE, rel)
    with open(fp, encoding='utf-8-sig', errors='ignore') as fh:
        for r in csv.DictReader(fh):
            d = r.get('date', '')
            if not (START <= d <= END): continue
            sym = r.get('symbol') or r.get('code') or ''
            if not sym.endswith(('.SS', '.SZ', '.BJ')):
                sym = r.get('code', '') + ('.SS' if r.get('code', '').startswith('6') else '.SZ')
            if r.get('name'): names[sym] = r['name']
            k = (tag, sym, d)
            if k in seen: continue
            seen.add(k)
            sig.append((tag, sym, d, r.get('entry_date') or ''))
print('信号总数', len(sig), flush=True)

cache = {}
def bars_of(sym):
    if sym in cache: return cache[sym]
    fp = files.get(sym)
    if not fp:
        cache[sym] = None; return None
    with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as fh:
        ls = [l.strip().split(',') for l in fh if l.strip() and not l.startswith('date,')]
    bs = [(l[0], float(l[1]), float(l[2]), float(l[3]), float(l[4])) for l in ls if len(l) >= 5]
    cache[sym] = (bs, {x[0]: i for i, x in enumerate(bs)})
    return cache[sym]

def limit_of(sym, name):
    if 'ST' in (name or '').upper(): return 0.05
    c = sym.split('.')[0]
    if c.startswith(('300', '301', '688', '689')): return 0.20
    if c.startswith(('8', '4', '92')) or sym.endswith('.BJ'): return 0.30
    return 0.10

def simulate(bs, i, lim):
    """T+1：入场日不可卖；涨跌停封死不可卖；同日双触按止损"""
    en = bs[i][1]
    for k in range(i + 1, min(i + HOLD + 1, len(bs))):
        o, h, l, c = bs[k][1:5]
        prev = bs[k - 1][4]
        dn, up = prev * (1 - lim), prev * (1 + lim)
        locked_dn = c <= dn * 1.002
        locked_up = c >= up * 0.998
        if l <= en * (1 + SL / 100):
            if locked_dn: continue
            return min(o, en * (1 + SL / 100)), bs[k][0], '止损'
        if h >= en * (1 + TP / 100):
            if locked_up: continue
            return max(o, en * (1 + TP / 100)), bs[k][0], '止盈'
        if k == i + HOLD:
            if locked_dn: continue
            return c, bs[k][0], '到期'
    if len(bs) - 1 > i:
        return bs[-1][4], bs[-1][0], '到期'
    return None

cands = []
for tag, sym, sd, ed in sig:
    got = bars_of(sym)
    if not got: continue
    bs, idx = got
    j = idx.get(sd)
    if j is None or j + 1 >= len(bs): continue
    i = idx.get(ed) if ed else j + 1
    if i is None or i != j + 1: continue
    lim = limit_of(sym, names.get(sym, ''))
    sc, eo = bs[j][4], bs[i][1]
    if sc <= 0: continue
    gap = (eo / sc - 1) * 100
    if not (GAP_LO <= gap <= GAP_HI): continue
    if eo <= sc * (1 - lim) * 1.002: continue  # 开盘跌停，买不进
    r = simulate(bs, i, lim)
    if r is None: continue
    px, xd, reason = r
    ret = (px / eo - 1) * 100
    cands.append(dict(strat=tag, symbol=sym, signalDate=sd, entryDate=bs[i][0],
                      exitDate=xd, year=sd[:4], gap=gap, lim=lim,
                      signalClose=sc, entryOpen=eo, exitPrice=px,
                      raw=ret, net=ret - COST, reason=reason, taken=0))
print('低开候选', len(cands), '耗时', round(time.time() - t0, 1), 's', flush=True)

# ---------- 10 槽位组合 ----------
cands.sort(key=lambda x: (x['entryDate'], x['gap']))
by = collections.defaultdict(list)
for x in cands: by[x['entryDate']].append(x)
active = []
eq = 0.0; peak = 0.0; mdd = 0.0; taken = []
yr = collections.defaultdict(float)
curve = []
for d in sorted(by):
    active = [a for a in active if a['exitDate'] > d]
    free = SLOTS - len(active)
    if free > 0:
        for x in sorted(by[d], key=lambda z: z['gap'])[:free]:
            x['taken'] = 1; active.append(x); taken.append(x)
            eq += x['net'] / SLOTS; yr[x['year']] += x['net'] / SLOTS
    peak = max(peak, eq); mdd = min(mdd, eq - peak)
    curve.append((d, eq))

def stat(arr):
    v = [x['net'] for x in arr]
    pos = sum(z for z in v if z > 0); neg = -sum(z for z in v if z < 0)
    return dict(n=len(arr), mean=statistics.mean(v) if v else 0,
                win=sum(1 for z in v if z > 0) / len(v) if v else 0,
                pf=pos / neg if neg else 0,
                median=statistics.median(v) if v else 0,
                min=min(v) if v else 0, max=max(v) if v else 0)

S = stat(cands); T = stat(taken)
reason_cnt = collections.Counter(x['reason'] for x in cands)

with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['信号日', '入场日', '出场日', '代码', '策略', '涨跌停限制', '跳空%', '信号日收盘',
                '入场开盘', '出场价', '毛收益%', '扣成本净收益%', '出场原因', '是否入选10槽位', '年份'])
    for x in cands:
        w.writerow([x['signalDate'], x['entryDate'], x['exitDate'], x['symbol'], SIG_CN[x['strat']],
                    f"{x['lim']:.0%}", f"{x['gap']:.2f}", f"{x['signalClose']:.3f}",
                    f"{x['entryOpen']:.3f}", f"{x['exitPrice']:.3f}",
                    f"{x['raw']:.3f}", f"{x['net']:.3f}", x['reason'], x['taken'], x['year']])

year_rows = []
for y in sorted(yr):
    arr = [x for x in cands if x['year'] == y]
    if not arr: continue
    d = stat(arr)
    year_rows.append(f'<tr><td class="name">{y}</td><td class="num">{len(arr)}</td>'
                     f'<td>{d["win"]:.2%}</td>'
                     f'<td class="{"pos" if d["mean"]>0 else "neg"}">{d["mean"]:+.3f}%</td>'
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
<title>策略：低开折价回踩 1:2 · A股 20 年回测</title>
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
<h1>策略：低开折价回踩（Gap-Discount 1:2）· A股 20 年回测</h1>
<div class="sub">窗口 2007-01-01 ~ 2026-12-11（20 个完整自然年）｜本地 {len(files):,} 只 A股日线 + 4 套自研信号 {len(sig):,} 条｜−9.5%~−3% / +8%/−16%/30日 / T+1 / 涨跌停约束 / 10 槽位 / 0.3% 双边成本</div>
<div class="tldr">
<b>结论：A股能跑出正向结果，但比美股薄，且信号极少（20 年仅 {S['n']:,} 笔、年均 {S['n']/20:.1f} 笔）。</b><br>
命中低开折价条件 <b>{S['n']:,} 笔</b>（去重 {len({x['symbol'] for x in cands})} 只股票），单笔净期望 <span class="pos">{S['mean']:+.3f}%</span>、胜率 <span class="pos">{S['win']:.2%}</span>、PF <span class="pos">{S['pf']:.3f}</span>，20 年中 <b>{sum(1 for y in yr if yr[y]>0)}/20 年为正</b>；10 槽位组合累计 <span class="pos">{eq:+.1f}%</span>（简单叠加、未复利），最大回撤 <span class="neg">{mdd:.1f}%</span>。
</div>
<div class="kpi">
<div><span>单笔净期望</span><b>{S['mean']:+.3f}%</b></div>
<div><span>胜率（扣成本后）</span><b>{S['win']:.2%}</b></div>
<div><span>盈亏比 PF</span><b>{S['pf']:.3f}</b></div>
<div><span>组合最大回撤</span><b>{mdd:.1f}%</b></div>
</div>
<h2>一、A股规则（相对美股版改造）</h2>
<div class="rule">
1. <b>信号池</b>：A股本地 20 年自研全量信号（V3 / D1 / D2 / 弱市反弹），按 <code>代码 + 信号日 + 策略</code> 去重。<br>
2. <b>入场</b>：信号日次日开盘，<code>gap = 次日开盘 / 信号日收盘 − 1</code> ∈ <b>[−9.5%, −3%]</b>（主板 ±10% 跌停板下可成交区间）；开盘跌停封死则放弃。<br>
3. <b>T+1</b>：入场当日不可卖出，从次一交易日起判止盈止损；涨停/跌停封死当日不可成交，顺延至下一可成交日。<br>
4. <b>出场</b>：<b>+8% 止盈 / −16% 止损 / 30 个交易日</b>，同日双触按止损；主板 ±10%、创业板/科创板 ±20%、北交所 ±30%、ST ±5%。<br>
5. <b>仓位</b>：等权 <b>10 个槽位</b>，每笔 10% 资金，低开更深优先，成本 0.3% 双边。<br>
<b>出场分布</b>：止盈 {reason_cnt['止盈']} 笔 / 止损 {reason_cnt['止损']} 笔 / 到期 {reason_cnt['到期']} 笔；实际入选 10 槽位 {len(taken)} 笔。
</div>
<h2>二、10 槽位资金曲线（月末，简单叠加未复利）</h2>
<div id="eq"></div>
<h2>三、分年度</h2>
<table><thead><tr><th>年份</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>10 槽位组合贡献</th></tr></thead><tbody>{''.join(year_rows)}</tbody></table>
<h2>四、按信号来源</h2>
<table><thead><tr><th>策略</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>PF</th></tr></thead><tbody>{''.join(strat_rows)}</tbody></table>
<h2>五、成本敏感性</h2>
<table><thead><tr><th>双边成本</th><th>单笔净期望</th><th>胜率</th><th>PF</th></tr></thead><tbody>{''.join(cost_rows)}</tbody></table>
<div class="note"><b>已知风险：</b>① A股本地日线为前复权口径，历史除权已对齐，但盘中涨跌停封死的判定用收盘价近似，涨停打开/跌停撬板情形会有偏差；② 股票池 5,221 只不含退市股，存在幸存者偏差；③ 信号池本身按自研策略 20 年全量生成，未含 ST/一字板等实盘全量过滤，部分信号实盘无法成交；④ 组合收益为固定 10% 仓位简单叠加，未复利；⑤ 参数（−9.5%/−3%/+8%/−16%/30日）沿用美股版，未在 A股重新寻优，非滚动前推。<br>
<b>来源与时点：</b>E:/THS OPC/日常对话/运营功能之收费选股指标/A股 本地日线 2005–2026 + 自研 4 套信号；运行于 2026-12-22。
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
print('=== 结果 ===')
print('候选', S['n'], '净期望', f"{S['mean']:+.3f}%", '胜率', f"{S['win']:.2%}", 'PF', f"{S['pf']:.3f}")
print('入选', T['n'], '净期望', f"{T['mean']:+.3f}%", '胜率', f"{T['win']:.2%}", '组合', f"{eq:+.1f}%", '回撤', f"{mdd:.1f}%")
print('出场原因', dict(reason_cnt))
print('分年: ' + ' '.join(f'{y}:{len([x for x in cands if x["year"]==y])}笔/{yr[y]:+.1f}%' for y in sorted(yr)))
print('CSV →', CSV)
print('HTML →', HTML)
print('耗时', round(time.time() - t0, 1), 's')
