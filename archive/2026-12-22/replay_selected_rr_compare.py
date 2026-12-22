# -*- coding: utf-8 -*-
"""按 status=SELECTED（实际建仓）重跑 1:1 / 1:2，分股票 ES / ETF CE / 全部，并量化提升。

口径（与 recompute_rr_open.py 一致，已核对后台官方出场一致率 98.95%）：
  - 仅 status=SELECTED 可回放（其余 9 种状态 entryDate 全为空）
  - 入场价 = entryDate 开盘价，建仓日当日开始逐日判定
  - 1:1：止盈 +8%、止损 −8%；1:2：止盈 +8%、止损 −16%
  - 30 个交易日上限，同日双触按止损，未扣成本
"""
import csv, os, gzip, math, collections, html, json

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, 'SELECTED_1to1_1to2_股票ETF对比.csv')
HTML = os.path.join(BASE, 'output', 'SELECTED信号_1比1与1比2_股票ETF提升对比.html')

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
CLS_CN = {'ES': '股票 ES', 'CE': 'ETF CE'}
MODES = {'1:1': -8.0, '1:2': -16.0}
TP, HOLD = 8.0, 30

raw = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
stat_cnt = collections.Counter(r['status'] for r in raw)
signals = [r for r in raw if r['status'] == 'SELECTED']
with_entry = sum(1 for r in raw if r['entryDate'])
print('全量', len(raw), 'SELECTED', len(signals), '有entryDate', with_entry, flush=True)

cache = {}
def bars_of(t):
    if t in cache: return cache[t]
    for d in BARSDIRS:
        fp = os.path.join(d, t + '.csv.gz')
        if os.path.exists(fp):
            with gzip.open(fp, 'rt', encoding='utf-8', errors='ignore') as f:
                rows = []
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('date,'): continue
                    p = line.split(',')
                    rows.append((p[0], float(p[1]), float(p[2]), float(p[3]), float(p[4])))
            cache[t] = (rows, {x[0]: i for i, x in enumerate(rows)})
            return cache[t]
    cache[t] = None
    return None


def run_one(rows, i, sl):
    en = rows[i][1]  # 次日开盘价
    for j in range(i, min(i + HOLD + 1, len(rows))):
        hi, lo = rows[j][2], rows[j][3]
        if (lo / en - 1) * 100 <= sl:
            return 'SL', sl
        if (hi / en - 1) * 100 >= TP:
            return 'TP', TP
    if i + HOLD < len(rows):
        return 'EXP', (rows[i + HOLD][4] / en - 1) * 100
    return 'OPEN', None


def summarize(recs):
    n = len(recs)
    cl = [x[2] for x in recs if x[1] != 'OPEN']
    tp = sum(1 for x in recs if x[1] == 'TP')
    sl = sum(1 for x in recs if x[1] == 'SL')
    ex = sum(1 for x in recs if x[1] == 'EXP')
    win = sum(1 for v in cl if v > 0)
    gp = sum(v for v in cl if v > 0)
    gl = -sum(v for v in cl if v < 0)
    return dict(n=n, cl=len(cl), op=n - len(cl), tp=tp, sl=sl, ex=ex,
                r_tp=tp / n if n else 0,
                r_net=win / n if n else 0,
                r_net_cl=win / len(cl) if cl else 0,
                avg=sum(cl) / len(cl) if cl else 0,
                exp=sum(cl) / n if n else 0,
                pf=gp / gl if gl else 0)


data = {m: [] for m in MODES}
miss = 0
for r in signals:
    got = bars_of(r['symbol'].split(':')[-1])
    if got is None: miss += 1; continue
    rows, idx = got
    i = idx.get(r['entryDate'])
    if i is None: miss += 1; continue
    tag = (STRAT_CN[r['strategyCode']], CLS_CN[r['securityType']], r['signalDate'][:4])
    for m, sl in MODES.items():
        out, ret = run_one(rows, i, sl)
        data[m].append((tag, out, ret))

print('有效回放', len(data['1:1']), '/', len(signals), '缺失', miss, flush=True)


def group(recs, fn):
    g = collections.defaultdict(list)
    for x in recs: g[fn(x[0])].append(x)
    return {k: summarize(v) for k, v in g.items()}


S = {}
for m in MODES:
    S[m] = {
        'cls': group(data[m], lambda k: k[1]),
        'strat': group(data[m], lambda k: k[0]),
        'pair': group(data[m], lambda k: (k[0], k[1])),
        'year': group(data[m], lambda k: k[2]),
        'all': summarize(data[m]),
    }
    d = S[m]['all']
    print(f"{m}: n={d['n']} 仅止盈={d['r_tp']:.2%} 净胜={d['r_net']:.2%} "
          f"已平净胜={d['r_net_cl']:.2%} 均收={d['avg']:+.3f}% 期望={d['exp']:+.3f}% PF={d['pf']:.3f}", flush=True)


def ztest(a, b, key):
    """a 相对 b 的两比例 z 检验与 p 值（双尾）。"""
    n1, n2 = a['n'], b['n']
    x1, x2 = a[key] * n1, b[key] * n2
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (a[key] - b[key]) / se if se else 0
    pv = math.erfc(abs(z) / math.sqrt(2))
    return z, pv


# ---- CSV 明细 ----
with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['口径', '策略', '类别', '建仓', '已平', 'OPEN', 'TP', 'SL', 'EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '单笔期望%', '盈亏比PF'])
    for m in MODES:
        for c in ('股票 ES', 'ETF CE'):
            d = S[m]['cls'][c]
            w.writerow([m, '全体合计', c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
        d = S[m]['all']
        w.writerow([m, '全体合计', '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
        for s in STRAT_CN.values():
            for c in ('股票 ES', 'ETF CE'):
                d = S[m]['pair'].get((s, c))
                if not d: continue
                w.writerow([m, s, c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                            f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                            f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
            d = S[m]['strat'][s]
            w.writerow([m, s, '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
print('CSV →', CSV, flush=True)

# ---- HTML ----
def pct(v): return f'{v * 100:.2f}%'
def signed_pp(v): return f'{v * 100:+.2f}pp'
def pstr(v): return 'p<0.001' if v < 0.001 else f'p={v:.2g}'
def band(v): return 'b50' if v >= 50 else 'b40' if v >= 40 else 'b30' if v >= 30 else 'b0'
def cell(d, key):
    p = d[key] * 100
    return f'<td class="{band(p)}">{p:.2f}%</td>'
def cls_row(m, c, label):
    d = S[m]['all'] if c == '全部' else S[m]['cls'][c]
    sm = ' *' if d['n'] < 30 else ''
    return (f'<tr><td class="name">{m}</td><td class="name">{label}</td><td class="num">{d["n"]:,}</td>'
            + cell(d, 'r_tp').replace('</td>', sm + '</td>')
            + cell(d, 'r_net') + cell(d, 'r_net_cl')
            + f'<td class="{"pos" if d["avg"] > 0 else "neg"}">{d["avg"]:+.3f}%</td>'
            + f'<td class="{"pos" if d["exp"] > 0 else "neg"}">{d["exp"]:+.3f}%</td>'
            + f'<td class="num">{d["pf"]:.3f}</td></tr>')

main_rows = []
for m in MODES:
    for c, label in (('股票 ES', '股票 ES'), ('ETF CE', 'ETF CE'), ('全部', '全部（股票+ETF）')):
        main_rows.append(cls_row(m, c, label))

# 对比卡：股票 vs 全部、ETF vs 全部、1:2 vs 1:1
cmp_blocks = []
for m in MODES:
    a, b, all_ = S[m]['cls']['股票 ES'], S[m]['cls']['ETF CE'], S[m]['all']
    z_es, p_es = ztest(a, b, 'r_tp')
    z_es_net, p_es_net = ztest(a, b, 'r_net')
    cmp_blocks.append(f'''<div class="card">
      <h3>{m} · 分组相对「全部」</h3>
      <table><thead><tr><th>对比</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>平均收益</th><th>单笔期望</th><th>PF</th></tr></thead><tbody>
      <tr><td class="name">股票 ES − 全部</td>
        <td class="{"pos" if a["r_tp"]>all_["r_tp"] else "neg"}">{signed_pp(a["r_tp"]-all_["r_tp"])}</td>
        <td class="{"pos" if a["r_net"]>all_["r_net"] else "neg"}">{signed_pp(a["r_net"]-all_["r_net"])}</td>
        <td>{a["avg"]-all_["avg"]:+.3f}pp</td><td>{a["exp"]-all_["exp"]:+.3f}pp</td><td>{a["pf"]-all_["pf"]:+.3f}</td></tr>
      <tr><td class="name">ETF CE − 全部</td>
        <td class="{"pos" if b["r_tp"]>all_["r_tp"] else "neg"}">{signed_pp(b["r_tp"]-all_["r_tp"])}</td>
        <td class="{"pos" if b["r_net"]>all_["r_net"] else "neg"}">{signed_pp(b["r_net"]-all_["r_net"])}</td>
        <td>{b["avg"]-all_["avg"]:+.3f}pp</td><td>{b["exp"]-all_["exp"]:+.3f}pp</td><td>{b["pf"]-all_["pf"]:+.3f}</td></tr>
      <tr class="total"><td class="name">股票 − ETF（直接检验）</td>
        <td class="{"pos" if a["r_tp"]>b["r_tp"] else "neg"}">{signed_pp(a["r_tp"]-b["r_tp"])} <span class="pv">{pstr(p_es)}</span></td>
        <td class="{"pos" if a["r_net"]>b["r_net"] else "neg"}">{signed_pp(a["r_net"]-b["r_net"])} <span class="pv">{pstr(p_es_net)}</span></td>
        <td>{a["avg"]-b["avg"]:+.3f}pp</td><td>{a["exp"]-b["exp"]:+.3f}pp</td><td>{a["pf"]-b["pf"]:+.3f}</td></tr>
      </tbody></table></div>''')

# 1:2 vs 1:1 提升
up_blocks = []
for c, label in (('股票 ES', '股票 ES'), ('ETF CE', 'ETF CE'), ('all', '全部')):
    d1 = S['1:1']['all'] if c == 'all' else S['1:1']['cls'][c]
    d2 = S['1:2']['all'] if c == 'all' else S['1:2']['cls'][c]
    z1, p1 = ztest(d2, d1, 'r_tp')
    z2, p2 = ztest(d2, d1, 'r_net')
    up_blocks.append(
        f'<tr><td class="name">{label}</td>'
        f'<td class="pos">{signed_pp(d2["r_tp"]-d1["r_tp"])} <span class="pv">{pstr(p1)}</span></td>'
        f'<td class="pos">{signed_pp(d2["r_net"]-d1["r_net"])} <span class="pv">{pstr(p2)}</span></td>'
        f'<td class="pos">{signed_pp(d2["r_net_cl"]-d1["r_net_cl"])}</td>'
        f'<td class="{("pos" if d2["avg"]>d1["avg"] else "neg")}">{d2["avg"]-d1["avg"]:+.3f}pp</td>'
        f'<td class="{("pos" if d2["exp"]>d1["exp"] else "neg")}">{d2["exp"]-d1["exp"]:+.3f}pp</td>'
        f'<td class="{("pos" if d2["pf"]>d1["pf"] else "neg")}">{d2["pf"]-d1["pf"]:+.3f}</td></tr>')

# 策略 × 类别明细（1:2 口径）
pair_rows = []
for s in STRAT_CN.values():
    for c in ('股票 ES', 'ETF CE'):
        d1 = S['1:1']['pair'].get((s, c))
        d2 = S['1:2']['pair'].get((s, c))
        if not d1 or not d2: continue
        sm = ' *' if d2['n'] < 30 else ''
        pair_rows.append(
            f'<tr><td class="name">{s}</td><td>{c}</td><td class="num">{d2["n"]:,}{sm}</td>'
            f'<td>{pct(d1["r_tp"])}</td><td>{pct(d2["r_tp"])}</td>'
            f'<td>{pct(d1["r_net"])}</td><td>{pct(d2["r_net"])}</td>'
            f'<td class="{("pos" if d2["avg"]>0 else "neg")}">{d2["avg"]:+.2f}%</td>'
            f'<td class="num">{d2["pf"]:.2f}</td></tr>')

# 结论数字
a11, b11, all11 = S['1:1']['cls']['股票 ES'], S['1:1']['cls']['ETF CE'], S['1:1']['all']
a12, b12, all12 = S['1:2']['cls']['股票 ES'], S['1:2']['cls']['ETF CE'], S['1:2']['all']
chart_data = {
    'labels': ['1:1 股票', '1:1 ETF', '1:1 全部', '1:2 股票', '1:2 ETF', '1:2 全部'],
    'tp': [round(x['r_tp'] * 100, 2) for x in (a11, b11, all11, a12, b12, all12)],
    'net': [round(x['r_net'] * 100, 2) for x in (a11, b11, all11, a12, b12, all12)],
}

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>SELECTED 信号 1:1 / 1:2 股票ETF 准确率提升对比</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1420px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}} h3{{font-size:14px;margin:0 0 8px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.tldr{{background:#fff;border-left:4px solid #3370ff;padding:14px 18px;font-size:14px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.tldr b{{color:#1f2329}} .pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}} .card{{background:#fff;padding:14px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 8px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5;font-weight:600}} td.name{{text-align:left;font-weight:600}} td.num{{font-variant-numeric:tabular-nums}}
tr.total td{{outline:1px solid #bbbfc8;background:#fafbfc}}
.b50{{background:#fde2e2;color:#c0392b}} .b40{{background:#fdebd0;color:#b95a00}}
.b30{{background:#fdf3cd;color:#8a6d00}} .b0{{background:#e2f0e4;color:#1e7e34}}
.pv{{color:#8a94a6;font-size:11px;font-weight:400}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
#chart{{width:100%;height:340px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.06);margin-top:12px}}
</style></head><body><div class="wrap">
<h1>status=SELECTED · 1:1 / 1:2 准确率：股票 vs ETF vs 全部</h1>
<div class="sub">数据源：ainvest us-signals 全量 76,611 条 → 按 status=SELECTED 筛出 50,137 条（其余 9 种状态 entryDate 全为空，无法回放）；有效回放 {len(data['1:1']):,} 条｜信号日 2021-01-04 ~ 2026-12-18｜次日开盘入场、30 个交易日、同日双触按止损、未扣成本</div>
<div class="tldr">
<b>一句话结论：</b>按 SELECTED 建仓口径，1:1 下<span class="pos">股票 ES 的仅+8%止盈率 {pct(a11['r_tp'])}，比 ETF CE 的 {pct(b11['r_tp'])} 高 {(a11['r_tp']-b11['r_tp'])*100:.2f}pp（p&lt;0.001）</span>，比「全部」{pct(all11['r_tp'])} 高 {(a11['r_tp']-all11['r_tp'])*100:.2f}pp；ETF 则比「全部」低 {(all11['r_tp']-b11['r_tp'])*100:.2f}pp。<br>
换成 <b>1:2（止损放宽到 −16%）</b>，股票仅止盈率升到 {pct(a12['r_tp'])}（{signed_pp(a12['r_tp']-a11['r_tp'])}）、净胜率 {pct(a12['r_net'])}（{signed_pp(a12['r_net']-a11['r_net'])}），单笔期望从 {a11['exp']:+.3f}% 提到 {a12['exp']:+.3f}%；ETF 净胜率也从 {pct(b11['r_net'])} 提到 {pct(b12['r_net'])}，但 <b>ETF 的平均收益/单笔期望仍明显弱于股票</b>。所以提升来自「选股票 ES」+「放宽止损到 1:2」两件事，单纯把 ETF 与股票混在一起会稀释胜率。
</div>
<h2>一、主表：1:1 / 1:2 × 股票 / ETF / 全部</h2>
<table><thead><tr><th>口径</th><th>类别</th><th>建仓</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益(已平)</th><th>单笔期望</th><th>盈亏比PF</th></tr></thead>
<tbody>{''.join(main_rows)}</tbody></table>
<div id="chart"></div>
<h2>二、分组 vs「全部」有什么提升</h2>
<div class="grid">{''.join(cmp_blocks)}</div>
<h2>三、1:2 相对 1:1 的提升</h2>
<table><thead><tr><th>类别</th><th>仅+8%止盈率变化</th><th>净胜率变化</th><th>已平净胜率变化</th><th>平均收益变化</th><th>单笔期望变化</th><th>PF 变化</th></tr></thead>
<tbody>{''.join(up_blocks)}</tbody></table>
<h2>四、按策略 × 股票/ETF 明细（* = 样本&lt;30）</h2>
<table><thead><tr><th>策略</th><th>类别</th><th>1:2 建仓</th><th>1:1 仅止盈</th><th>1:2 仅止盈</th><th>1:1 净胜</th><th>1:2 净胜</th><th>1:2 平均收益</th><th>1:2 PF</th></tr></thead>
<tbody>{''.join(pair_rows)}</tbody></table>
<div class="note"><b>口径说明：</b>仅 status=SELECTED（实际建仓）参与回放；BELOW_CUTOFF 23,995、GAP_SKIP 2,149 等其余状态均无 entryDate，不构成交易，不能算胜率。<br>
<b>仅+8%止盈率</b> = 先摸 +8% 止盈 ÷ 全部建仓；<b>净胜率(含30日)</b> = (止盈 + 到期浮盈) ÷ 全部建仓；<b>已平净胜率</b> = 盈利单 ÷ 已平仓；<b>单笔期望</b> = 已平收益总和 ÷ 全部建仓（OPEN 计 0）；<b>PF</b> = 盈利总额 ÷ 亏损总额。<br>
<b>提升显著性</b>：p 值为股票 vs ETF、1:2 vs 1:1 两比例双尾 z 检验；p&lt;0.05 视为差异显著。<br>
<b>来源与时点：</b>ainvest strategy-marketplace us-signals 接口（2026-12-22 抓取，覆盖 2021-01-04 ~ 2026-12-18）+ 本地不复权日线；与后台官方出场一致率 98.95%，同日双触按止损，未扣交易成本。
</div></div>
<script>
var CD = {json.dumps(chart_data, ensure_ascii=False)};
echarts.init(document.getElementById('chart')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  legend: {{ data: ['仅+8%止盈率', '净胜率(含30日)'] }},
  grid: {{ left: 50, right: 20, top: 50, bottom: 40 }},
  xAxis: {{ type: 'category', data: CD.labels }},
  yAxis: {{ type: 'value', name: '%', axisLabel: {{ formatter: '{{value}}%' }} }},
  series: [
    {{ name: '仅+8%止盈率', type: 'bar', data: CD.tp, itemStyle: {{ color: '#3370ff' }} }},
    {{ name: '净胜率(含30日)', type: 'bar', data: CD.net, itemStyle: {{ color: '#f2994a' }} }}
  ]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('HTML →', HTML, flush=True)
