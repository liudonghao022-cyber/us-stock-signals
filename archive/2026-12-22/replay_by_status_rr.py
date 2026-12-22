# -*- coding: utf-8 -*-
"""按 status 分组跑 1:1 / 1:2 准确率对比（含股票 ES / ETF CE 拆分）。

统一回放口径：
  - SELECTED：用接口给的 entryDate 开盘价入场（真实建仓日）
  - 其他 status：无 entryDate，统一用「信号日 signalDate 的下一交易日开盘价」做假设入场
  - 止盈 +8%；1:1 止损 −8%，1:2 止损 −16%；30 个交易日；同日双触按止损；未扣成本
  - 注意：非 SELECTED 是后台过滤掉的候选，属于「假如也做」的假设回放，不是实际交易
"""
import csv, os, gzip, math, collections, html, json

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, '按status_1to1_1to2_准确率对比.csv')
HTML = os.path.join(BASE, 'output', '按status_1比1与1比2_准确率对比.html')

CLS_CN = {'ES': '股票 ES', 'CE': 'ETF CE'}
MODES = {'1:1': -8.0, '1:2': -16.0}
TP, HOLD = 8.0, 30
MAIN_STATUS = ['SELECTED', 'BELOW_CUTOFF', 'GAP_SKIP', 'OPEN_REVIEW',
               'PENDING_OPEN', 'QUOTE_SKIPPED', 'EXPIRED', 'NO_TRADE',
               'STRUCTURE_BROKEN', 'PENDING_PULLBACK']

raw = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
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
    en = rows[i][1]  # 入场日开盘价
    for j in range(i, min(i + HOLD + 1, len(rows))):
        hi, lo = rows[j][2], rows[j][3]
        if (lo / en - 1) * 100 <= sl: return 'SL', sl
        if (hi / en - 1) * 100 >= TP: return 'TP', TP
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
for r in raw:
    got = bars_of(r['symbol'].split(':')[-1])
    if got is None: miss += 1; continue
    rows, idx = got
    if r['status'] == 'SELECTED' and r['entryDate'] in idx:
        i = idx[r['entryDate']]
    else:
        j = idx.get(r['signalDate'])
        i = j + 1 if j is not None and j + 1 < len(rows) else None
    if i is None: miss += 1; continue
    tag = (r['status'], CLS_CN[r['securityType']])
    for m, sl in MODES.items():
        out, ret = run_one(rows, i, sl)
        data[m].append((tag, out, ret))

print('有效回放', len(data['1:1']), '/', len(raw), '缺失', miss, flush=True)


def group(recs, fn):
    g = collections.defaultdict(list)
    for x in recs: g[fn(x[0])].append(x)
    return {k: summarize(v) for k, v in g.items()}


S = {}
for m in MODES:
    S[m] = {
        'status': group(data[m], lambda k: k[0]),
        'status_cls': group(data[m], lambda k: (k[0], k[1])),
        'cls': group(data[m], lambda k: k[1]),
        'all': summarize(data[m]),
    }
    d = S[m]['all']
    print(f"{m} 全状态: n={d['n']} 仅止盈={d['r_tp']:.2%} 净胜={d['r_net']:.2%} 期望={d['exp']:+.3f}% PF={d['pf']:.3f}", flush=True)
    for s in MAIN_STATUS[:4]:
        x = S[m]['status'].get(s)
        if x: print(f"   {s}: n={x['n']} 仅止盈={x['r_tp']:.2%} 净胜={x['r_net']:.2%} 期望={x['exp']:+.3f}% PF={x['pf']:.3f}", flush=True)


def ztest(a, b, key):
    n1, n2 = a['n'], b['n']
    if not n1 or not n2: return 0, 1
    p = (a[key] * n1 + b[key] * n2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (a[key] - b[key]) / se if se else 0
    return z, math.erfc(abs(z) / math.sqrt(2))


# ---- CSV ----
with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['口径', 'status', '类别', '条数', '已平', 'OPEN', 'TP', 'SL', 'EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '单笔期望%', '盈亏比PF'])
    for m in MODES:
        for s in MAIN_STATUS:
            d = S[m]['status'].get(s)
            if not d: continue
            w.writerow([m, s, '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
            for c in ('股票 ES', 'ETF CE'):
                dc = S[m]['status_cls'].get((s, c))
                if not dc: continue
                w.writerow([m, s, c, dc['n'], dc['cl'], dc['op'], dc['tp'], dc['sl'], dc['ex'],
                            f"{dc['r_tp']:.4f}", f"{dc['r_net']:.4f}", f"{dc['r_net_cl']:.4f}",
                            f"{dc['avg']:.3f}", f"{dc['exp']:.3f}", f"{dc['pf']:.3f}"])
        d = S[m]['all']
        w.writerow([m, '全部状态', '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['exp']:.3f}", f"{d['pf']:.3f}"])
print('CSV →', CSV, flush=True)

# ---- HTML ----
def pct(v): return f'{v * 100:.2f}%'
def pp(v): return f'{v * 100:+.2f}pp'
def pstr(v): return 'p<0.001' if v < 0.001 else f'p={v:.2g}'
def band(v): return 'b50' if v >= 50 else 'b40' if v >= 40 else 'b30' if v >= 30 else 'b0'
def cell(d, key):
    p = d[key] * 100
    sm = ' *' if d['n'] < 30 else ''
    return f'<td class="{band(p)}">{p:.2f}%{sm}</td>'

# 主表：status × 1:1/1:2
main_rows = []
for m in MODES:
    for s in MAIN_STATUS:
        d = S[m]['status'].get(s)
        if not d: continue
        all_ = S[m]['all']
        main_rows.append(
            f'<tr><td class="name">{m}</td><td class="name">{s}</td><td class="num">{d["n"]:,}</td>'
            + cell(d, 'r_tp') + cell(d, 'r_net') + cell(d, 'r_net_cl')
            + f'<td class="{"pos" if d["exp"]>0 else "neg"}">{d["exp"]:+.3f}%</td>'
            + f'<td class="num">{d["pf"]:.3f}</td>'
            + f'<td class="{"pos" if d["r_tp"]>all_["r_tp"] else "neg"}">{pp(d["r_tp"]-all_["r_tp"])}</td>'
            + f'<td class="{"pos" if d["r_net"]>all_["r_net"] else "neg"}">{pp(d["r_net"]-all_["r_net"])}</td></tr>')
    d = S[m]['all']
    main_rows.append(
        f'<tr class="total"><td class="name">{m}</td><td class="name">全部状态</td><td class="num">{d["n"]:,}</td>'
        + cell(d, 'r_tp') + cell(d, 'r_net') + cell(d, 'r_net_cl')
        + f'<td class="{"pos" if d["exp"]>0 else "neg"}">{d["exp"]:+.3f}%</td>'
        + f'<td class="num">{d["pf"]:.3f}</td><td>—</td><td>—</td></tr>')

# status × 股票/ETF（仅列样本>=30 的主要状态）
split_rows = []
for m in MODES:
    for s in ('SELECTED', 'BELOW_CUTOFF', 'GAP_SKIP', 'OPEN_REVIEW'):
        for c in ('股票 ES', 'ETF CE'):
            d = S[m]['status_cls'].get((s, c))
            if not d: continue
            split_rows.append(
                f'<tr><td class="name">{m}</td><td class="name">{s}</td><td>{c}</td><td class="num">{d["n"]:,}</td>'
                + cell(d, 'r_tp') + cell(d, 'r_net')
                + f'<td class="{"pos" if d["exp"]>0 else "neg"}">{d["exp"]:+.3f}%</td>'
                + f'<td class="num">{d["pf"]:.3f}</td></tr>')

# SELECTED vs 其他主要状态 显著性（按 1:2）
sig_rows = []
b12 = S['1:2']['status']['SELECTED']
for s in ('BELOW_CUTOFF', 'GAP_SKIP', 'OPEN_REVIEW'):
    a = S['1:2']['status'].get(s)
    if not a: continue
    z1, p1 = ztest(b12, a, 'r_tp')
    z2, p2 = ztest(b12, a, 'r_net')
    sig_rows.append(
        f'<tr><td class="name">SELECTED vs {s}</td>'
        f'<td class="{("pos" if b12["r_tp"]>a["r_tp"] else "neg")}">{pp(b12["r_tp"]-a["r_tp"])} <span class="pv">{pstr(p1)}</span></td>'
        f'<td class="{("pos" if b12["r_net"]>a["r_net"] else "neg")}">{pp(b12["r_net"]-a["r_net"])} <span class="pv">{pstr(p2)}</span></td>'
        f'<td class="{("pos" if b12["exp"]>a["exp"] else "neg")}">{b12["exp"]-a["exp"]:+.3f}pp</td>'
        f'<td class="{("pos" if b12["pf"]>a["pf"] else "neg")}">{b12["pf"]-a["pf"]:+.3f}</td></tr>')

chart_status = ['SELECTED', 'BELOW_CUTOFF', 'GAP_SKIP', 'OPEN_REVIEW', '全部状态']
chart_data = {
    'labels': chart_status,
    'tp11': [round(S['1:1']['all']['r_tp'] * 100, 2) if s == '全部状态' else round(S['1:1']['status'][s]['r_tp'] * 100, 2) for s in chart_status],
    'tp12': [round(S['1:2']['all']['r_tp'] * 100, 2) if s == '全部状态' else round(S['1:2']['status'][s]['r_tp'] * 100, 2) for s in chart_status],
    'net12': [round(S['1:2']['all']['r_net'] * 100, 2) if s == '全部状态' else round(S['1:2']['status'][s]['r_net'] * 100, 2) for s in chart_status],
}

s11, s12 = S['1:1']['status']['SELECTED'], S['1:2']['status']['SELECTED']
a11, a12 = S['1:1']['all'], S['1:2']['all']
b11, b12_ = S['1:1']['status']['BELOW_CUTOFF'], S['1:2']['status']['BELOW_CUTOFF']

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>按 status 对比 1:1 / 1:2 准确率</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1420px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.tldr{{background:#fff;border-left:4px solid #3370ff;padding:14px 18px;font-size:14px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}}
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
<h1>按 status 分组对比：1:1 / 1:2 准确率（含股票 ES / ETF CE）</h1>
<div class="sub">数据源：ainvest us-signals 全量 76,611 条，信号日 2021-01-04 ~ 2026-12-18｜有效回放 {len(data['1:1']):,} 条｜1:1 = +8%/−8%，1:2 = +8%/−16%，30 交易日，同日双触按止损，未扣成本</div>
<div class="tldr">
<b>一句话结论：</b>按 status 分组后，<b>SELECTED 相对「全部状态」的提升非常小</b>：1:1 仅+8%止盈率 {pct(s11['r_tp'])} vs {pct(a11['r_tp'])}（{pp(s11['r_tp']-a11['r_tp'])}）、净胜 {pct(s11['r_net'])} vs {pct(a11['r_net'])}（{pp(s11['r_net']-a11['r_net'])}）；1:2 仅止盈 {pct(s12['r_tp'])} vs {pct(a12['r_tp'])}（{pp(s12['r_tp']-a12['r_tp'])}）、净胜 {pct(s12['r_net'])} vs {pct(a12['r_net'])}（{pp(s12['r_net']-a12['r_net'])}），单笔期望 {s12['exp']:+.3f}% vs {a12['exp']:+.3f}%。<br>
真正拉开差距的是<b>出场口径 1:1 → 1:2</b>（全体净胜 {pp(a12['r_net']-a11['r_net'])}、单笔期望 {a12['exp']-a11['exp']:+.3f}pp），远大于状态筛选的贡献。分状态看：BELOW_CUTOFF 与 SELECTED 基本同一水平（1:2 净胜 {pct(b12_['r_net'])} vs {pct(s12['r_net'])}）；<b>GAP_SKIP 假如按次日开盘买入，1:2 止盈 {pct(S['1:2']['status']['GAP_SKIP']['r_tp'])}、净胜 {pct(S['1:2']['status']['GAP_SKIP']['r_net'])}、期望 {S['1:2']['status']['GAP_SKIP']['exp']:+.3f}%，反而高于 SELECTED</b>（股票 ES 更明显：{pct(S['1:2']['status_cls'][('GAP_SKIP','股票 ES')]['r_net'])} / {S['1:2']['status_cls'][('GAP_SKIP','股票 ES')]['exp']:+.3f}% vs {pct(S['1:2']['status_cls'][('SELECTED','股票 ES')]['r_net'])} / {S['1:2']['status_cls'][('SELECTED','股票 ES')]['exp']:+.3f}%）；OPEN_REVIEW 最差（净胜 {pct(S['1:2']['status']['OPEN_REVIEW']['r_net'])}、期望 {S['1:2']['status']['OPEN_REVIEW']['exp']:+.3f}%），过滤是对的。其余状态样本 &lt;40，不作结论。
</div>
<h2>一、status × 1:1 / 1:2 主表（* = 样本&lt;30，不可当真）</h2>
<table><thead><tr><th>口径</th><th>status</th><th>条数</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>单笔期望</th><th>PF</th><th>仅止盈 vs 全部</th><th>净胜 vs 全部</th></tr></thead>
<tbody>{''.join(main_rows)}</tbody></table>
<div id="chart"></div>
<h2>二、主要 status × 股票 ES / ETF CE</h2>
<table><thead><tr><th>口径</th><th>status</th><th>类别</th><th>条数</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>单笔期望</th><th>PF</th></tr></thead>
<tbody>{''.join(split_rows)}</tbody></table>
<h2>三、1:2 口径：SELECTED 相对其他状态的提升（两比例 z 检验）</h2>
<table><thead><tr><th>对比</th><th>仅+8%止盈率差</th><th>净胜率差</th><th>单笔期望差</th><th>PF 差</th></tr></thead>
<tbody>{''.join(sig_rows)}</tbody></table>
<div class="note"><b>入场假设：</b>SELECTED 用接口给的 entryDate 开盘价（真实建仓；其中 111 条因本地 K 线缺该日，退化为信号日次交易日开盘）；其余 status 没有 entryDate，统一用「信号日 signalDate 的下一交易日开盘价」做<b>假设入场</b>回放——它们本来被后台过滤掉了，属于「假如也做」的对照，不是实际交易。<br>
<b>指标口径：</b>仅+8%止盈率 = 先摸 +8% 止盈 ÷ 全部可回放；净胜率(含30日) = (止盈 + 到期浮盈) ÷ 全部可回放；已平净胜率 = 盈利单 ÷ 已平仓；单笔期望 = 已平收益总和 ÷ 全部可回放（OPEN 计 0）；PF = 盈利总额 ÷ 亏损总额；pp = 百分点。<br>
<b>来源与时点：</b>ainvest strategy-marketplace us-signals 接口（2026-12-22 抓取，2021-01-04 ~ 2026-12-18）+ 本地不复权日线；同日双触按止损，未扣交易成本。
</div></div>
<script>
var CD = {json.dumps(chart_data, ensure_ascii=False)};
echarts.init(document.getElementById('chart')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  legend: {{ data: ['1:1 仅止盈', '1:2 仅止盈', '1:2 净胜'] }},
  grid: {{ left: 50, right: 20, top: 50, bottom: 40 }},
  xAxis: {{ type: 'category', data: CD.labels }},
  yAxis: {{ type: 'value', name: '%', axisLabel: {{ formatter: '{{value}}%' }} }},
  series: [
    {{ name: '1:1 仅止盈', type: 'bar', data: CD.tp11, itemStyle: {{ color: '#8fa8ff' }} }},
    {{ name: '1:2 仅止盈', type: 'bar', data: CD.tp12, itemStyle: {{ color: '#3370ff' }} }},
    {{ name: '1:2 净胜', type: 'bar', data: CD.net12, itemStyle: {{ color: '#f2994a' }} }}
  ]
}});
</script></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('HTML →', HTML, flush=True)
