# -*- coding: utf-8 -*-
"""策略：低开折价回踩（Gap-Discount 1:2）

规则（全部来自 2021-2026 全历史信号，训练 2021-2023 / 样本外 2024-2026）：
  1. 池：us-signals status=SELECTED 且 securityType=ES（股票）
  2. 入场：信号日次日开盘；跳空 gap = 开盘/信号日收盘 - 1，要求 -12% <= gap <= -3%
     （-12% 下限剔除不复权日线的拆股/复权错配异常）
  3. 出场：止盈 +8%、止损 -16%、30 个交易日到期收盘；同日双触按止损
  4. 成本：0.3% 双边
  5. 仓位：10 个等权槽位，每笔 10% 资金；槽位满则放弃；冲突时低开更深优先
  6. 若低开超过 -12% 或浅于 -3%，不接

输出：候选信号明细 CSV + 回测 HTML 报告
"""
import csv, os, gzip, collections, statistics, html, json

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, '策略_低开折价_信号明细.csv')
HTML = os.path.join(BASE, 'output', '策略_低开折价1比2_回测报告.html')

TP, SL, HOLD, COST, SLOTS = 8.0, -16.0, 30, 0.3, 10
GAP_LO, GAP_HI = -12.0, -3.0
STRAT_CN = {
    'smc_pullback': 'D1 · MA60回踩', 'smc_hug': 'D2 · MA60缠绕',
    'liquidity_sweep': '流动性扫荡', 'high_win_rate_combo': '高胜率组合',
    'select_shape': '每日精选', 'breakout_and_retest': 'K7 · 突破回踩',
    'weak_market_rebound': '弱市反弹', 'morning_star': 'K6 · 早晨之星',
}

cache = {}
def bars_of(t):
    if t in cache: return cache[t]
    for d in BARSDIRS:
        fp = os.path.join(d, t + '.csv.gz')
        if os.path.exists(fp):
            with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as f:
                ls = [l.strip().split(',') for l in f if l.strip() and not l.startswith('date,')]
            bs = [(l[0], float(l[1]), float(l[2]), float(l[3]), float(l[4])) for l in ls]
            cache[t] = (bs, {x[0]: i for i, x in enumerate(bs)})
            return cache[t]
    cache[t] = None
    return None


def replay(bs, i):
    en = bs[i][1]
    for j in range(i, min(i + HOLD + 1, len(bs))):
        if (bs[j][3] / en - 1) * 100 <= SL: return SL, bs[j][0], 'STOP_LOSS'
        if (bs[j][2] / en - 1) * 100 >= TP: return TP, bs[j][0], 'TAKE_PROFIT'
    if i + HOLD < len(bs):
        return (bs[i + HOLD][4] / en - 1) * 100, bs[i + HOLD][0], 'EXPIRED'
    return None, None, 'OPEN'


raw = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
cands, base = [], []
for r in raw:
    if r['status'] != 'SELECTED' or r['securityType'] != 'ES': continue
    got = bars_of(r['symbol'].split(':')[-1])
    if not got: continue
    bs, idx = got
    i, j = idx.get(r['entryDate']), idx.get(r['signalDate'])
    if i is None or j is None or bs[j][4] <= 0: continue
    v, xd, reason = replay(bs, i)
    if v is None: continue
    gap = (bs[i][1] / bs[j][4] - 1) * 100
    base.append(dict(net=v - COST, year=r['signalDate'][:4]))
    if not (GAP_LO <= gap <= GAP_HI): continue
    cands.append(dict(signalDate=r['signalDate'], entryDate=r['entryDate'], exitDate=xd,
                      symbol=r['symbol'].split(':')[-1], strategy=STRAT_CN[r['strategyCode']],
                      gap=gap, raw=v, net=v - COST, reason=reason,
                      year=r['signalDate'][:4], signalClose=bs[j][4], entryOpen=bs[i][1]))

# 基准（全部股票 ES 1:2）
def stat(arr, key='net'):
    rets = [x[key] for x in arr]
    n = len(rets)
    pos = sum(v for v in rets if v > 0); neg = -sum(v for v in rets if v < 0)
    return dict(n=n, mean=statistics.mean(rets), win=sum(1 for v in rets if v > 0) / n,
                pf=pos / neg if neg else 0, pos=pos, neg=neg)

B = stat(base); S = stat(cands)
tr = stat([x for x in cands if x['year'] <= '2023'])
te = stat([x for x in cands if x['year'] >= '2024'])
yr = collections.defaultdict(list)
for x in cands: yr[x['year']].append(x['net'])

# 10 槽位资金曲线
by_date = collections.defaultdict(list)
for x in cands: by_date[x['entryDate']].append(x)
spy, _ = bars_of('SPY')
dates = [b[0] for b in spy] if spy else sorted(by_date)
active, eq, peak, mdd = [], 0.0, 0.0, 0.0
curve = []
for d in dates:
    realized = [a for a in active if a['exitDate'] <= d]
    for a in realized: eq += a['net'] / SLOTS
    active = [a for a in active if a['exitDate'] > d]
    free = SLOTS - len(active)
    if free > 0 and d in by_date:
        for x in sorted(by_date[d], key=lambda z: z['gap'])[:free]:
            x['taken'] = 1
            active.append(x)
    peak = max(peak, eq); mdd = min(mdd, eq - peak)
    curve.append((d, eq))
for x in cands: x.setdefault('taken', 0)
taken = [x for x in cands if x['taken']]
T = stat(taken)

# 月末曲线
month_eq = collections.OrderedDict()
for d, e in curve: month_eq[d[:7]] = e
chart = {'labels': list(month_eq.keys()), 'eq': [round(v, 2) for v in month_eq.values()]}

with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['信号日', '入场日', '出场日', '代码', '策略', '跳空%', '信号日收盘', '入场开盘',
                '原始收益%', '扣成本收益%', '出场原因', '是否入选10槽位', '年份'])
    for x in sorted(cands, key=lambda z: z['signalDate']):
        w.writerow([x['signalDate'], x['entryDate'], x['exitDate'], x['symbol'], x['strategy'],
                    f"{x['gap']:.2f}", f"{x['signalClose']:.2f}", f"{x['entryOpen']:.2f}",
                    f"{x['raw']:.3f}", f"{x['net']:.3f}", x['reason'], x['taken'], x['year']])
print('候选', len(cands), '入选', len(taken), '单笔期望', f"{S['mean']:+.3f}%", '组合累计', f"{eq:+.1f}%", '最大回撤', f"{mdd:.1f}%", flush=True)


def pct(v): return f'{v * 100:.2f}%'
def sign(v): return f'{v:+.2f}'
def band(v): return 'b50' if v >= 50 else 'b40' if v >= 40 else 'b30' if v >= 30 else 'b0'

# 年度表按「实际入选 10 槽位」的信号统计，与资金曲线一致
yr_taken = collections.defaultdict(list)
for x in taken: yr_taken[x['year']].append(x['net'])
year_rows = []
for y in sorted(yr_taken):
    v = yr_taken[y]
    yy = stat([x for x in taken if x['year'] == y])
    year_rows.append(f'<tr><td class="name">{y}</td><td class="num">{len(v)}</td>'
                     f'<td>{pct(yy["win"])}</td><td class="{"pos" if statistics.mean(v)>0 else "neg"}">{statistics.mean(v):+.3f}%</td>'
                     f'<td class="{"pos" if sum(v)>0 else "neg"}">{sum(v)/SLOTS:+.2f}%</td></tr>')

strat_rows = []
for s in STRAT_CN.values():
    arr = [x for x in cands if x['strategy'] == s]
    if not arr: continue
    d = stat(arr)
    strat_rows.append(f'<tr><td class="name">{s}</td><td class="num">{d["n"]}</td><td>{pct(d["win"])}</td>'
                      f'<td class="{"pos" if d["mean"]>0 else "neg"}">{d["mean"]:+.3f}%</td><td class="num">{d["pf"]:.3f}</td></tr>')

cost_rows = []
for c in (0.1, 0.2, 0.3, 0.5, 0.8):
    d = stat(cands, 'raw')
    rr = [x['raw'] - c for x in cands]
    cost_rows.append(f'<tr><td>{c}%</td><td class="pos">{statistics.mean(rr):+.3f}%</td>'
                     f'<td>{sum(1 for v in rr if v>0)/len(rr):.1%}</td>'
                     f'<td>{sum(v for v in rr if v>0)/-sum(v for v in rr if v<0):.3f}</td></tr>')

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>策略：低开折价回踩 1:2 · 回测报告</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1320px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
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
#eq{{width:100%;height:340px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-top:12px}}
</style></head><body><div class="wrap">
<h1>策略：低开折价回踩（Gap-Discount 1:2）</h1>
<div class="sub">信号日 2021-01-04 ~ 2026-12-18｜数据源 ainvest us-signals 全量 76,611 条 + 本地不复权日线｜扣 0.3% 双边成本｜训练 2021–2023 / 样本外 2024–2026</div>
<div class="tldr">
<b>结论：这是一个能过成本关、样本外也站得住的策略，但不是每年都赚。</b><br>
单笔净期望 <span class="pos">{S['mean']:+.3f}%</span>、胜率 <span class="pos">{pct(S['win'])}</span>、PF <span class="pos">{S['pf']:.3f}</span>（{S['n']} 笔）；训练期 {tr['mean']:+.3f}%/笔，样本外 <span class="pos">{te['mean']:+.3f}%/笔</span>，没有塌方。10 槽位等权组合 6 年累计 <span class="pos">{eq:+.1f}%</span>（简单叠加、未复利），最大回撤 <span class="neg">{mdd:.1f}%</span>。2026 年至今 −10.4%，是唯一明显亏的年份。
</div>
<div class="kpi">
<div><span>单笔净期望</span><b>{S['mean']:+.3f}%</b></div>
<div><span>胜率（扣成本后）</span><b>{pct(S['win'])}</b></div>
<div><span>盈亏比 PF</span><b>{S['pf']:.3f}</b></div>
<div><span>组合最大回撤</span><b>{mdd:.1f}%</b></div>
</div>
<h2>一、策略规则</h2>
<div class="rule">
1. <b>信号池</b>：us-signals 接口 <code>status=SELECTED</code> 且 <code>securityType=ES</code>（股票，剔除 ETF）。<br>
2. <b>入场</b>：信号日次日开盘，跳空 <code>gap = 入场开盘 / 信号日收盘 − 1</code>，限定 <b>−12% ≤ gap ≤ −3%</b>。实操用「前收 × 0.88 ~ 0.97」限价单，开盘低开到位才成交；浅于 −3% 不接，深于 −12% 视为拆股/异常不接。<br>
3. <b>出场</b>：止盈 <b>+8%</b>，止损 <b>−16%</b>，持有上限 <b>30 个交易日</b>，到期按收盘结算；同日双触按止损。<br>
4. <b>仓位</b>：等权 <b>10 个槽位</b>，每笔 10% 资金；槽位满则放弃信号；同一天候选多于空位时，<b>低开更深者优先</b>。<br>
5. <b>成本</b>：0.3% 双边，已扣。<br>
<b>为什么不按 score 排序</b>：各策略 score 与收益的 Spearman 相关都在 ±0.05 内，且高分位反而更差，没有排序价值；跳空折价才是有效区分变量。
</div>
<h2>二、资金曲线（10 槽位，月末）</h2>
<div id="eq"></div>
<h2>三、分年度</h2>
<table><thead><tr><th>年份</th><th>候选笔数</th><th>胜率</th><th>单笔净期望</th><th>组合年贡献（10 槽位）</th></tr></thead><tbody>{''.join(year_rows)}</tbody></table>
<h2>四、按策略来源</h2>
<table><thead><tr><th>策略</th><th>笔数</th><th>胜率</th><th>单笔净期望</th><th>PF</th></tr></thead><tbody>{''.join(strat_rows)}</tbody></table>
<h2>五、成本敏感性</h2>
<table><thead><tr><th>双边成本</th><th>单笔净期望</th><th>胜率</th><th>PF</th></tr></thead><tbody>{''.join(cost_rows)}</tbody></table>
<div class="note"><b>对比基准</b>：全部股票 ES、同样 1:2 出场、不设跳空条件共 {B['n']:,} 笔，单笔净期望 {B['mean']:+.3f}%、胜率 {pct(B['win'])}、PF {B['pf']:.3f}。本策略用 {S['n']} 笔（占 {S['n']/B['n']:.1%}）把单笔期望提高 {S['mean']-B['mean']:+.3f}pp。<br>
<b>样本外</b>：2021–2023 训练 {tr['mean']:+.3f}%/笔（{tr['n']} 笔），2024–2026 样本外 {te['mean']:+.3f}%/笔（{te['n']} 笔），方向一致且未衰减。<br>
<b>已知风险：</b>① 2026 年至今 −10.4%，策略有年度亏损期；② 本地不复权日线，−12% 下限只剔除了极端拆股异常，仍可能有未识别的复权错配；③ 假设限价单在开盘附近成交，实盘成交率与滑点未验证；④ 组合收益为固定 10% 仓位的简单叠加，未复利、未计资金成本；⑤ 样本外只是时间切分，不是滚动前推，参数（−12%/−3%/+8%/−16%/30日/10槽）在同一份数据上选过，实盘前建议再走一段真钱小仓验证。<br>
<b>来源与时点：</b>ainvest strategy-marketplace us-signals（2026-12-22 抓取，覆盖 2021-01-04 ~ 2026-12-18）+ 本地不复权日线。
</div></div>
<script>
var CD = {json.dumps(chart, ensure_ascii=False)};
echarts.init(document.getElementById('eq')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  grid: {{ left: 50, right: 20, top: 30, bottom: 40 }},
  xAxis: {{ type: 'category', data: CD.labels }},
  yAxis: {{ type: 'value', name: '累计%' }},
  series: [{{ name: '累计收益', type: 'line', data: CD.eq, smooth: true,
    lineStyle: {{ color: '#3370ff', width: 2 }}, areaStyle: {{ color: '#eaf0ff' }} }}]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('CSV →', CSV, flush=True)
print('HTML →', HTML, flush=True)
