# -*- coding: utf-8 -*-
"""基于 5 年全历史信号 signals_all.csv，统计最近一个月信号准确率。

口径沿用 analyze_signals_all.py：
  - 分母 = status=SELECTED 的实际建仓信号
  - 仅+8%止盈率 = exitReason=TAKE_PROFIT / 全部建仓
  - 净胜率(含30日) = isProfit=1 / 全部建仓（分母含未到期 OPEN）
  - 已平净胜率 = isProfit=1 / positionStatus=CLOSED
  - 平均收益 = mean(returnPct over CLOSED)，未扣成本；PF = 盈利总额/亏损总额
"""
import csv, os, collections, html, datetime

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
OUT = os.path.join(BASE, 'archive', '2026-12-22')
SRC = os.path.join(OUT, 'signals_all.csv')
CSV_OUT = os.path.join(OUT, 'signals_recent_month.csv')
HTML_OUT = os.path.join(BASE, 'output', '5年数据_最近一个月信号准确率.html')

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
dates = sorted(r['signalDate'] for r in rows if r['signalDate'])
END = datetime.date.fromisoformat(dates[-1])
START = END - datetime.timedelta(days=30)  # 滚动最近一个月（含末日，共31天自然日）
WINDOWS = [
    ('最近一个月(滚动30天)', START.isoformat(), END.isoformat()),
    ('12月至今', '2026-12-01', END.isoformat()),
    ('11月整月', '2026-11-01', '2026-11-30'),
    ('前3个月(8~10月)', '2026-08-01', '2026-10-31'),
    ('5年全历史', dates[0], dates[-1]),
]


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
                op_rate=op / len(rs) if rs else 0,
                avg=avg, pf=gp / gl if gl else 0.0)


def in_win(r, a, b):
    return bool(r['signalDate']) and a <= r['signalDate'] <= b


def groups_for(win_rows, detail=True):
    sel = [r for r in win_rows if r['status'] == 'SELECTED']
    gs = []
    if detail:
        for s in STRAT_CN:
            for ct in ('ES', 'CE'):
                sub = [r for r in sel if r['strategyCode'] == s and r['securityType'] == ct]
                if sub:
                    gs.append((STRAT_CN[s], CLASS_CN[ct], sub))
    for s in STRAT_CN:
        sub = [r for r in sel if r['strategyCode'] == s]
        gs.append((STRAT_CN[s], '全部', sub))
    for ct, label in (('ES', '股票'), ('CE', 'ETF')):
        gs.append(('全体合计', label, [r for r in sel if r['securityType'] == ct]))
    gs.append(('全体合计', '全部', sel))
    return sel, gs


results = {}
for wname, a, b in WINDOWS:
    sub = [r for r in rows if in_win(r, a, b)]
    sel, gs = groups_for(sub, detail=(wname.startswith('最近一个月')))
    results[wname] = (sub, sel, [(name, cls, stat(rs)) for name, cls, rs in gs])

# 打印控制台摘要
for wname, a, b in WINDOWS:
    sub, sel, gs = results[wname]
    tot = next(d for n, c, d in gs if n == '全体合计' and c == '全部')
    print(f"\n=== {wname} {a}~{b} | 全信号 {len(sub)} SELECTED {tot['n']} | "
          f"仅+8% {tot['r_tp']*100:.2f}% 净胜(含OPEN) {tot['r_net']*100:.2f}% "
          f"已平净胜 {tot['r_net_cl']*100:.2f}% OPEN {tot['op']}({tot['op_rate']*100:.1f}%) "
          f"均收 {tot['avg']:+.3f}% PF {tot['pf']:.3f} ===")
    if wname.startswith('最近一个月'):
        for n, c, d in gs:
            if c == '全部' or n == '全体合计':
                print(f"  {n:<14}{c:<4} n={d['n']:<5} cl={d['cl']:<4} op={d['op']:<4} "
                      f"TP={d['r_tp']*100:6.2f}% 净胜={d['r_net']*100:6.2f}% "
                      f"已平净胜={d['r_net_cl']*100:6.2f}% 均收={d['avg']:+7.3f}% PF={d['pf']:.3f}")

# 落 CSV（最近一个月完整分组 + 多窗口对照）
sub, sel, gs = results[WINDOWS[0][0]]
with open(CSV_OUT, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['窗口', '策略', '类别', '建仓数', '已平仓', '未到期OPEN', 'OPEN占比',
                '止盈TP', '止损SL', '到期EXPIRED', '仅+8%止盈率', '净胜率(含30日)',
                '已平净胜率', '平均收益%', '盈亏比PF'])
    for wname, _, _ in WINDOWS:
        for n, c, d in results[wname][2]:
            w.writerow([wname, n, c, d['n'], d['cl'], d['op'], f"{d['op_rate']:.4f}",
                        d['tp'], d['sl'], d['ex'], f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}",
                        f"{d['r_net_cl']:.4f}", f"{d['avg']:.3f}", f"{d['pf']:.3f}"])


def band(v):
    if v >= 50: return 'b50'
    if v >= 40: return 'b40'
    if v >= 30: return 'b30'
    return 'b0'


def cell(v, small=False):
    if v is None: return '<td class="na">-</td>'
    return f'<td class="{band(v*100)}">{v*100:.2f}%{" *" if small else ""}</td>'


def ret_cell(v):
    return f'<td class="{"pos" if v > 0 else ("neg" if v < 0 else "na")}">{v:+.3f}%</td>'


def tr(name, cls, d, bold=False):
    sm = d['n'] < 30
    return (f'<tr class="{"total" if bold else ""}">'
            f'<td class="name">{html.escape(name)}</td><td>{cls}</td>'
            f'<td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
            f'<td class="num">{d["op"]}</td><td class="num">{d["op_rate"]*100:.1f}%</td>'
            f'<td class="num">{d["tp"]}</td><td class="num">{d["sl"]}</td><td class="num">{d["ex"]}</td>'
            + cell(d['r_tp'], sm) + cell(d['r_net'], sm) + cell(d['r_net_cl'], sm)
            + ret_cell(d['avg']) + f'<td class="num">{d["pf"]:.3f}</td></tr>')


# 主表：最近一个月 分策略×股票/ETF
by_pair = {(n, c): d for n, c, d in gs}
pair_rows = []
for s in STRAT_CN:
    d_es, d_ce, d_all = by_pair.get((STRAT_CN[s], '股票')), by_pair.get((STRAT_CN[s], 'ETF')), by_pair.get((STRAT_CN[s], '全部'))
    def blk(d):
        if not d: return '<td class="na">-</td><td class="na">-</td><td class="na">-</td>'
        return f'<td class="num">{d["n"]}</td>' + cell(d['r_tp'], d['n'] < 30) + cell(d['r_net_cl'], d['n'] < 30)
    pair_rows.append('<tr><td class="name">' + html.escape(STRAT_CN[s]) + '</td>'
                     + blk(d_es) + blk(d_ce) + blk(d_all) + '</tr>')
d_es, d_ce, d_all = by_pair[('全体合计', '股票')], by_pair[('全体合计', 'ETF')], by_pair[('全体合计', '全部')]
pair_rows.append('<tr class="total"><td class="name">全体合计</td>'
                 + f'<td class="num">{d_es["n"]}</td>' + cell(d_es['r_tp']) + cell(d_es['r_net_cl'])
                 + f'<td class="num">{d_ce["n"]}</td>' + cell(d_ce['r_tp']) + cell(d_ce['r_net_cl'])
                 + f'<td class="num">{d_all["n"]}</td>' + cell(d_all['r_tp']) + cell(d_all['r_net_cl']) + '</tr>')

strat_rows = [tr(n, c, d, bold=(n == '全体合计' or c == '全部')) for n, c, d in gs if c == '全部' or n == '全体合计']
win_rows = []
for wname, a, b in WINDOWS:
    d = next(dd for n, c, dd in results[wname][2] if n == '全体合计' and c == '全部')
    win_rows.append(f'<tr class="{"total" if wname == WINDOWS[0][0] else ""}">'
                    f'<td class="name">{wname}</td><td>{a} ~ {b}</td>'
                    f'<td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
                    f'<td class="num">{d["op"]}</td><td class="num">{d["op_rate"]*100:.1f}%</td>'
                    + cell(d['r_tp']) + cell(d['r_net']) + cell(d['r_net_cl'])
                    + ret_cell(d['avg']) + f'<td class="num">{d["pf"]:.3f}</td></tr>')

status_cnt = collections.Counter(r['status'] for r in sub)
doc = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>5年数据 · 最近一个月信号准确率</title>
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
.warn{{margin-top:12px;padding:12px 16px;background:#fff8e6;border-left:3px solid #e6a23c;font-size:12.5px;line-height:1.8;color:#6b4e00}}
</style></head><body><div class="wrap">
<h1>5 年信号数据 · 最近一个月信号准确率（美股出场规则）</h1>
<div class="sub">数据源 archive/2026-12-22/signals_all.csv（2021-01-04 ~ 2026-12-18，76,611 条）｜最近一个月 = {START} ~ {END}（按信号日，滚动 30 天）｜全量状态：{', '.join(f'{k} {v:,}' for k, v in status_cnt.most_common())}</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<div class="warn"><b>⚠ 右删失提醒：</b>最近一个月信号中 {d_all['op']}/{d_all['n']} 条（{d_all['op_rate']*100:.1f}%）尚未到期（OPEN，30 日持仓周期未满）。「净胜率(含30日)」把它们算进分母会显著低估真实水平，<b>请优先看「已平净胜率」</b>；「仅+8%止盈率」同样受持仓时间短影响。</div>
<h2>一、多窗口对照（全体 SELECTED）</h2>
<table><thead><tr><th>窗口</th><th>信号日范围</th><th>建仓</th><th>已平</th><th>OPEN</th><th>OPEN占比</th><th>仅+8%止盈率</th><th>净胜率(含OPEN)</th><th>已平净胜率</th><th>平均收益</th><th>PF</th></tr></thead>
<tbody>{''.join(win_rows)}</tbody></table>
<h2>二、最近一个月：各策略 股票 vs ETF 准确率</h2>
<table><thead>
<tr><th rowspan="2">策略</th><th colspan="3" style="background:#e8f1ff">股票 ES</th><th colspan="3" style="background:#fff2e8">ETF CE</th><th colspan="3">合计</th></tr>
<tr><th>建仓</th><th>仅+8%止盈</th><th>已平净胜</th><th>建仓</th><th>仅+8%止盈</th><th>已平净胜</th><th>建仓</th><th>仅+8%止盈</th><th>已平净胜</th></tr>
</thead><tbody>{''.join(pair_rows)}</tbody></table>
<h2>三、最近一个月：完整明细（含未到期占比 / 收益 / PF）</h2>
<table><thead><tr><th>策略</th><th>类别</th><th>建仓</th><th>已平</th><th>OPEN</th><th>OPEN占比</th><th>TP</th><th>SL</th><th>EXPIRED</th><th>仅+8%止盈率</th><th>净胜率(含OPEN)</th><th>已平净胜率</th><th>平均收益</th><th>PF</th></tr></thead>
<tbody>{''.join(strat_rows)}</tbody></table>
<div class="note">
<b>口径：</b>只算 status=SELECTED 的实际建仓信号；仅+8%止盈率 = exitReason=TAKE_PROFIT ÷ 全部建仓（弱市反弹为 +6%）；净胜率(含30日) = isProfit=1 ÷ 全部建仓；已平净胜率 = isProfit=1 ÷ positionStatus=CLOSED（与接口 win-rates 口径一致）；平均收益为 returnPct 均值、未扣成本；PF = 盈利总额 ÷ 亏损总额。<br>
<b>* 号</b> = 样本 &lt;30 条，不可当真。股票/ETF 按 securityType 字段（ES=股票、CE=ETF）。
</div></div></body></html>'''
open(HTML_OUT, 'w', encoding='utf-8').write(doc)
print('\nCSV →', CSV_OUT)
print('HTML →', HTML_OUT)
