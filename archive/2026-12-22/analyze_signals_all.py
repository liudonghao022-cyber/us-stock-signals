# -*- coding: utf-8 -*-
"""按 2026 信号报告模板，统计 2021-01-04 ~ 2026-12-18 全历史信号各策略准确率。

数据源: archive/2026-12-22/signals_all.csv（ainvest 策略广场 us-signals 接口全量）
口径与 analyze_signals_2026.py 完全一致：
  - 分母 = status=SELECTED 的实际建仓信号
  - 仅+8%止盈率 = exitReason=TAKE_PROFIT / 全部建仓
  - 净胜率(含30日) = isProfit=1 / 全部建仓
  - 已平净胜率 = isProfit=1 / positionStatus=CLOSED
  - 平均收益 = mean(returnPct over CLOSED)，未扣成本
"""
import csv, os, collections, html

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
OUT = os.path.join(BASE, 'archive', '2026-12-22')
SRC = os.path.join(OUT, 'signals_all.csv')
HTML = os.path.join(BASE, 'output', '5年信号各策略准确率_着色.html')
HTML26 = os.path.join(BASE, 'output', '2026信号各策略准确率_着色.html')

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
status_cnt = collections.Counter(r['status'] for r in rows)
dates = sorted(r['signalDate'] for r in rows if r['signalDate'])


def stat(rs):
    cl = [r for r in rs if r['positionStatus'] == 'CLOSED']
    op = len(rs) - len(cl)
    tp = sum(1 for r in rs if r['exitReason'] == 'TAKE_PROFIT')
    sl = sum(1 for r in rs if r['exitReason'] == 'STOP_LOSS')
    ex = sum(1 for r in rs if r['exitReason'] == 'EXPIRED')
    w = sum(1 for r in rs if r['isProfit'] == '1')
    wc = sum(1 for r in cl if r['isProfit'] == '1')
    rets = [float(r['returnPct']) for r in cl if r['returnPct']]
    gp = sum(x for x in rets if x > 0)
    gl = -sum(x for x in rets if x < 0)
    avg = sum(rets) / len(rets) if rets else 0.0
    return dict(n=len(rs), cl=len(cl), op=op, tp=tp, sl=sl, ex=ex,
                r_tp=tp / len(rs) if rs else 0,
                r_net=w / len(rs) if rs else 0,
                r_net_cl=wc / len(cl) if cl else 0,
                avg=avg, pf=gp / gl if gl else 0.0)


# 分组: 8策略×股票/ETF + 8策略合计 + 股票/ETF合计 + 全体
groups = []
for s in STRAT_CN:
    for ct in ('ES', 'CE'):
        sub = [r for r in sel if r['strategyCode'] == s and r['securityType'] == ct]
        if sub:
            groups.append((STRAT_CN[s], CLASS_CN[ct], sub))
for s in STRAT_CN:
    sub = [r for r in sel if r['strategyCode'] == s]
    groups.append((STRAT_CN[s], '全部', sub))
for ct, label in (('ES', '股票'), ('CE', 'ETF')):
    groups.append(('全体合计', label, [r for r in sel if r['securityType'] == ct]))
groups.append(('全体合计', '全部', sel))

detail = [(name, cls, stat(sub)) for name, cls, sub in groups]

with open(os.path.join(OUT, 'signals_all_winrate.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['策略', '类别', '建仓数', '已平仓', '未到期OPEN', '止盈TP', '止损SL', '到期EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '盈亏比PF'])
    for name, cls, d in detail:
        w.writerow([name, cls, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['pf']:.3f}"])

# 年度
byy = collections.defaultdict(list)
for r in sel:
    byy[r['signalDate'][:4]].append(r)
yearly = [(y, stat(rs)) for y, rs in sorted(byy.items())]
with open(os.path.join(OUT, 'signals_all_yearly.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['年份', '建仓数', '已平仓', '未到期OPEN', '止盈TP', '止损SL', '到期EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '盈亏比PF'])
    for y, d in yearly:
        w.writerow([y, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['pf']:.3f}"])

# 月度
bym = collections.defaultdict(list)
for r in sel:
    bym[r['signalDate'][:7]].append(r)
monthly = [(m, stat(rs)) for m, rs in sorted(bym.items())]
with open(os.path.join(OUT, 'signals_all_monthly.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['月份', '建仓数', '已平仓', '未到期OPEN', '止盈TP', '止损SL', '到期EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%'])
    for m, d in monthly:
        w.writerow([m, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}", f"{d['avg']:.3f}"])


def band(v):
    if v >= 50: return 'b50'
    if v >= 40: return 'b40'
    if v >= 30: return 'b30'
    return 'b0'


def cell(v, small=False):
    if v is None: return '<td class="na">-</td>'
    pct = v * 100
    mark = ' *' if small else ''
    return f'<td class="{band(pct)}">{pct:.2f}%{mark}</td>'


def ret_cell(v):
    cls = 'pos' if v > 0 else ('neg' if v < 0 else 'na')
    return f'<td class="{cls}">{v:+.3f}%</td>'


trs = []
for name, cls, d in detail:
    small = d['n'] < 30
    is_total = name == '全体合计' or cls == '全部'
    trs.append(
        f'<tr class="{"total" if is_total else ""}">'
        f'<td class="name">{html.escape(name)}</td><td>{cls}</td>'
        f'<td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
        f'<td class="num">{d["op"]}</td><td class="num">{d["tp"]}</td>'
        f'<td class="num">{d["sl"]}</td><td class="num">{d["ex"]}</td>'
        + cell(d['r_tp'], small) + cell(d['r_net'], small) + cell(d['r_net_cl'], small)
        + ret_cell(d['avg']) + f'<td class="num">{d["pf"]:.3f}</td></tr>'
    )

ytrs = []
for y, d in yearly:
    ytrs.append(
        f'<tr><td class="name">{y}</td><td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
        f'<td class="num">{d["op"]}</td><td class="num">{d["tp"]}</td><td class="num">{d["sl"]}</td>'
        f'<td class="num">{d["ex"]}</td>'
        + cell(d['r_tp']) + cell(d['r_net']) + cell(d['r_net_cl'])
        + ret_cell(d['avg']) + f'<td class="num">{d["pf"]:.3f}</td></tr>'
    )

mtrs = []
for m, d in monthly:
    mtrs.append(
        f'<tr><td class="name">{m}</td><td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
        f'<td class="num">{d["op"]}</td><td class="num">{d["tp"]}</td><td class="num">{d["sl"]}</td>'
        f'<td class="num">{d["ex"]}</td>'
        + cell(d['r_tp']) + cell(d['r_net']) + cell(d['r_net_cl']) + ret_cell(d['avg']) + '</tr>'
    )

by_pair = {(name, cls): d for name, cls, d in detail}
pair_rows = []
for s in STRAT_CN:
    d_es = by_pair.get((STRAT_CN[s], '股票'))
    d_ce = by_pair.get((STRAT_CN[s], 'ETF'))
    d_all = by_pair.get((STRAT_CN[s], '全部'))
    def blk(d):
        if not d: return '<td class="na">-</td><td class="na">-</td><td class="na">-</td>'
        sm = d['n'] < 30
        return f'<td class="num">{d["n"]}</td>' + cell(d['r_tp'], sm) + cell(d['r_net'], sm)
    pair_rows.append(
        f'<tr><td class="name">{html.escape(STRAT_CN[s])}</td>'
        + blk(d_es) + blk(d_ce)
        + f'<td class="num">{d_all["n"]}</td>' + cell(d_all['r_tp']) + cell(d_all['r_net']) + '</tr>'
    )
d_es = by_pair[('全体合计', '股票')]
d_ce = by_pair[('全体合计', 'ETF')]
d_all = by_pair[('全体合计', '全部')]
pair_rows.append(
    '<tr class="total"><td class="name">全体合计</td>'
    f'<td class="num">{d_es["n"]}</td>' + cell(d_es['r_tp']) + cell(d_es['r_net'])
    + f'<td class="num">{d_ce["n"]}</td>' + cell(d_ce['r_tp']) + cell(d_ce['r_net'])
    + f'<td class="num">{d_all["n"]}</td>' + cell(d_all['r_tp']) + cell(d_all['r_net']) + '</tr>'
)

# 与 2026 单年对照
cmp_rows = []
if os.path.exists(os.path.join(OUT, 'signals_2026_winrate.csv')):
    d26 = {(r['策略'], r['类别']): r for r in csv.DictReader(open(os.path.join(OUT, 'signals_2026_winrate.csv'), encoding='utf-8-sig'))}
    for s in list(STRAT_CN.values()) + ['全体合计']:
        for ct in ['股票', 'ETF', '全部']:
            a = d26.get((s, ct))
            b = by_pair.get((s, ct))
            if not a or not b: continue
            cmp_rows.append(
                f'<tr><td class="name">{html.escape(s)}</td><td>{ct}</td>'
                f'<td class="num">{a["建仓数"]}</td>' + cell(float(a['仅+8%止盈率']), int(a['建仓数']) < 30) + cell(float(a['净胜率(含30日)']), int(a['建仓数']) < 30)
                + f'<td class="num">{b["n"]}</td>' + cell(b['r_tp'], b['n'] < 30) + cell(b['r_net'], b['n'] < 30)
                + f'<td>{ret_cell(b["avg"])}</td></tr>'
            )

doc = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>5年信号各策略准确率（美股规则）</title>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1320px;margin:0 auto}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:16px}}
.legend{{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 16px;font-size:13px}}
.legend span{{padding:4px 10px;border-radius:4px;font-weight:600}}
.b50{{background:#fde2e2;color:#c0392b}} .b40{{background:#fdebd0;color:#b95a00}}
.b30{{background:#fdf3cd;color:#8a6d00}} .b0{{background:#e2f0e4;color:#1e7e34}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 8px;text-align:center}}
th{{background:#f2f3f5;font-weight:600;color:#1f2329;white-space:nowrap}}
td.name{{text-align:left;font-weight:600;white-space:nowrap}} td.num{{font-variant-numeric:tabular-nums}}
tr.total td{{outline:1px solid #bbbfc8;background:#fafbfc}}
.note{{margin-top:18px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
details{{margin-top:8px}} summary{{cursor:pointer;color:#3370ff;font-weight:600;font-size:13px;padding:6px 0}}
</style></head><body><div class="wrap">
<h1>5 年全历史信号 · 各策略准确率（美股出场规则）</h1>
<div class="sub">数据源 ainvest us-signals 接口全量｜信号日 {dates[0]} ~ {dates[-1]}｜共 {len(rows):,} 条记录，其中 SELECTED 实际建仓 {len(sel):,} 条｜出场参数按各策略美股规则（主流 +8% / −15% / 30日）</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<h2>一、各策略：股票 vs ETF 胜率对照</h2>
<table><thead>
<tr><th rowspan="2">策略</th><th colspan="3" style="background:#e8f1ff">股票 ES</th><th colspan="3" style="background:#fff2e8">ETF CE</th><th colspan="3">合计</th></tr>
<tr><th>建仓</th><th>仅+8%止盈</th><th>净胜(含30日)</th><th>建仓</th><th>仅+8%止盈</th><th>净胜(含30日)</th><th>建仓</th><th>仅+8%止盈</th><th>净胜(含30日)</th></tr>
</thead><tbody>{''.join(pair_rows)}</tbody></table>
<h2>二、分策略 × 股票/ETF 完整明细（含已平仓/收益/盈亏比）</h2>
<table><thead><tr><th>策略</th><th>类别</th><th>建仓</th><th>已平</th><th>OPEN</th><th>TP</th><th>SL</th><th>EXPIRED</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益</th><th>盈亏比PF</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table>
<h2>三、按年度</h2>
<table><thead><tr><th>年份</th><th>建仓</th><th>已平</th><th>OPEN</th><th>TP</th><th>SL</th><th>EXPIRED</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益</th><th>盈亏比PF</th></tr></thead>
<tbody>{''.join(ytrs)}</tbody></table>
<h2>四、2026 单年 vs 5 年全历史对照</h2>
<table><thead><tr><th rowspan="2">策略</th><th rowspan="2">类别</th><th colspan="3">2026 单年</th><th colspan="3">5 年全历史</th><th rowspan="2">5年均收</th></tr>
<tr><th>建仓</th><th>仅+8%</th><th>净胜</th><th>建仓</th><th>仅+8%</th><th>净胜</th></tr></thead>
<tbody>{''.join(cmp_rows)}</tbody></table>
<details><summary>展开：按月份明细（{len(monthly)} 个月）</summary>
<table><thead><tr><th>月份</th><th>建仓</th><th>已平</th><th>OPEN</th><th>TP</th><th>SL</th><th>EXPIRED</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益</th></tr></thead>
<tbody>{''.join(mtrs)}</tbody></table></details>
<div class="note">
<b>口径说明：</b>仅统计 status=SELECTED 的实际建仓信号；BELOW_CUTOFF / GAP_SKIP 等未建仓候选不计入（全量状态分布：{', '.join(f'{k} {v:,}' for k, v in status_cnt.most_common())}）。<br>
<b>仅+8%止盈率</b> = exitReason=TAKE_PROFIT ÷ 全部建仓（止盈固定 +8%，弱市反弹为 +6%）。<br>
<b>净胜率(含30日)</b> = isProfit=1 ÷ 全部建仓，即「先摸止盈」+「30日到期收盘浮盈」两类盈利单；分母含未到期 OPEN。<br>
<b>已平净胜率</b> = isProfit=1 ÷ 已平仓，剔除未到期 OPEN，与接口 win-rates 的 winRatePct 口径一致。<br>
<b>* 号</b> = 样本 &lt;30 条，不可当真。平均收益为 returnPct 均值（未扣交易成本），PF = 盈利总额 ÷ 亏损总额。<br>
<b>股票/ETF</b> 按文件 securityType 字段（ES=股票、CE=ETF）。
</div></div></body></html>'''

open(HTML, 'w', encoding='utf-8').write(doc)
print('全量记录', len(rows), 'SELECTED', len(sel), '信号日', dates[0], '~', dates[-1])
print('明细 →', os.path.join(OUT, 'signals_all_winrate.csv'))
print('年度 →', os.path.join(OUT, 'signals_all_yearly.csv'))
print('HTML →', HTML)
