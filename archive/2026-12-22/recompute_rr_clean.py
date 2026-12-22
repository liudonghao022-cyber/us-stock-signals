# -*- coding: utf-8 -*-
"""独立重算：5年全历史信号 1:1 / 1:2 两套口径，分股票 ES 与 ETF CE。

不复用任何旧脚本与旧结果，也不读取信号文件自带的 takeProfitPct / stopLossPct / maxHoldingDays。
统一规则：
  - 建仓日 entryDate 收盘价入场
  - 止盈 +8%（TP=+8%）
  - 1:1 止损 -8%，1:2 止损 -16%
  - 持有上限 30 个交易日，到期按第 30 日收盘结算
  - 同日同时触及止盈止损 → 按止损
  - 不扣交易成本
"""
import csv, os, gzip, collections, html

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIRS = [os.path.join(BASE, 'data', 'bars'),
            os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')]
OUT = os.path.join(BASE, 'archive', '2026-12-22')
CSV = os.path.join(OUT, 'recompute_rr_clean.csv')
HTML = os.path.join(BASE, 'output', '5年信号_1比1与1比2_独立重算_股票ETF.html')

STRAT = {
    'smc_pullback': 'D1 · MA60回踩',
    'smc_hug': 'D2 · MA60缠绕',
    'liquidity_sweep': '流动性扫荡',
    'high_win_rate_combo': '高胜率组合',
    'select_shape': '每日精选',
    'breakout_and_retest': 'K7 · 突破回踩',
    'weak_market_rebound': '弱市反弹',
    'morning_star': 'K6 · 早晨之星',
}
CLS = {'ES': '股票 ES', 'CE': 'ETF CE'}
TP, SL_11, SL_12, HOLD = 8.0, -8.0, -16.0, 30

# 1. 只读建仓信号的最小字段
raw = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
signals = [r for r in raw if r['status'] == 'SELECTED']
print('原始记录', len(raw), 'SELECTED', len(signals), flush=True)

# 2. 独立加载本地不复权日线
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
                    rows.append((p[0], float(p[2]), float(p[3]), float(p[4])))
            cache[t] = (rows, {x[0]: i for i, x in enumerate(rows)})
            return cache[t]
    cache[t] = None
    return None


def run_one(rows, i, sl):
    """从 i 日收盘价入场，遍历后续最多 HOLD 日。"""
    entry = rows[i][3]
    for k in range(i + 1, min(i + HOLD + 1, len(rows))):
        _, hi, lo, _ = rows[k]
        if (lo / entry - 1) * 100 <= sl:
            return 'SL', sl
        if (hi / entry - 1) * 100 >= TP:
            return 'TP', TP
    if i + HOLD < len(rows):
        return 'EXP', (rows[i + HOLD][3] / entry - 1) * 100
    return 'OPEN', None


def summarize(recs):
    n = len(recs)
    cl = [x for x in recs if x[1] != 'OPEN']
    tp = sum(1 for x in recs if x[1] == 'TP')
    sl = sum(1 for x in recs if x[1] == 'SL')
    ex = sum(1 for x in recs if x[1] == 'EXP')
    rets = [x[2] for x in cl]
    win = sum(1 for v in rets if v > 0)
    gp = sum(v for v in rets if v > 0)
    gl = -sum(v for v in rets if v < 0)
    return dict(n=n, cl=len(cl), op=n - len(cl), tp=tp, sl=sl, ex=ex,
                r_tp=tp / n if n else 0,
                r_net=win / n if n else 0,
                r_net_cl=win / len(cl) if cl else 0,
                avg=sum(rets) / len(rets) if rets else 0,
                pf=gp / gl if gl else 0)


data = {'1:1': [], '1:2': []}
miss = 0
for r in signals:
    t = r['symbol'].split(':')[-1]
    got = bars_of(t)
    if got is None: miss += 1; continue
    rows, idx = got
    i = idx.get(r['entryDate'])
    if i is None: miss += 1; continue
    tag = (STRAT[r['strategyCode']], CLS[r['securityType']], r['signalDate'][:4])
    data['1:1'].append((tag,) + run_one(rows, i, SL_11))
    data['1:2'].append((tag,) + run_one(rows, i, SL_12))

print('有效回放', len(data['1:1']), '缺失', miss, flush=True)


def group(recs, fn):
    g = collections.defaultdict(list)
    for x in recs: g[fn(x[0])].append(x)
    return {k: summarize(v) for k, v in g.items()}


S = {}
for mode in ('1:1', '1:2'):
    S[mode] = {
        'pair': group(data[mode], lambda k: (k[0], k[1])),
        'strat': group(data[mode], lambda k: k[0]),
        'cls': group(data[mode], lambda k: k[1]),
        'year': group(data[mode], lambda k: k[2]),
        'all': summarize(data[mode]),
    }
    d = S[mode]['all']
    print(f"{mode}: n={d['n']} TP={d['tp']} SL={d['sl']} EXP={d['ex']} OPEN={d['op']} "
          f"仅止盈={d['r_tp']:.2%} 净胜={d['r_net']:.2%} 已平净胜={d['r_net_cl']:.2%} "
          f"均收={d['avg']:+.3f}% PF={d['pf']:.3f}", flush=True)

with open(CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['口径', '策略', '类别', '建仓', '已平', 'OPEN', 'TP', 'SL', 'EXPIRED',
                '仅+8%止盈率', '净胜率(含30日)', '已平净胜率', '平均收益%', '盈亏比PF'])
    for mode in ('1:1', '1:2'):
        for (s, c), d in sorted(S[mode]['pair'].items()):
            w.writerow([mode, s, c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        for s, d in sorted(S[mode]['strat'].items()):
            w.writerow([mode, s, '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        for c, d in sorted(S[mode]['cls'].items()):
            w.writerow([mode, '全体合计', c, d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                        f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                        f"{d['avg']:.3f}", f"{d['pf']:.3f}"])
        d = S[mode]['all']
        w.writerow([mode, '全体合计', '全部', d['n'], d['cl'], d['op'], d['tp'], d['sl'], d['ex'],
                    f"{d['r_tp']:.4f}", f"{d['r_net']:.4f}", f"{d['r_net_cl']:.4f}",
                    f"{d['avg']:.3f}", f"{d['pf']:.3f}"])


def band(v): return 'b50' if v >= 50 else 'b40' if v >= 40 else 'b30' if v >= 30 else 'b0'
def cell(d, k):
    if d is None: return '<td class="na">-</td>'
    p = d[k] * 100
    return f'<td class="{band(p)}">{p:.2f}{" *" if d["n"] < 30 else ""}%</td>'
def blk(d):
    if d is None: return '<td class="na">-</td>' * 6
    return (f'<td class="num">{d["n"]}</td>' + cell(d, 'r_tp') + cell(d, 'r_net')
            + cell(d, 'r_net_cl')
            + f'<td class="{"pos" if d["avg"] > 0 else "neg"}">{d["avg"]:+.2f}%</td>'
            + f'<td class="num">{d["pf"]:.2f}</td>')

main_rows = []
for s in STRAT.values():
    main_rows.append(f'<tr><td class="name">{html.escape(s)}</td>'
                     + blk(S['1:1']['pair'].get((s, '股票 ES')))
                     + blk(S['1:1']['pair'].get((s, 'ETF CE')))
                     + blk(S['1:2']['pair'].get((s, '股票 ES')))
                     + blk(S['1:2']['pair'].get((s, 'ETF CE'))) + '</tr>')
main_rows.append('<tr class="total"><td class="name">全体合计</td>'
                 + blk(S['1:1']['cls'].get('股票 ES')) + blk(S['1:1']['cls'].get('ETF CE'))
                 + blk(S['1:2']['cls'].get('股票 ES')) + blk(S['1:2']['cls'].get('ETF CE')) + '</tr>')

cls_rows = []
for c in ('股票 ES', 'ETF CE', '全部'):
    cls_rows.append(f'<tr><td class="name">{c}</td>'
                    + blk(S['1:1']['cls'].get(c) if c != '全部' else S['1:1']['all'])
                    + blk(S['1:2']['cls'].get(c) if c != '全部' else S['1:2']['all']) + '</tr>')

doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>5年信号 1:1 vs 1:2 独立重算（股票/ETF）</title><style>
body{{font-family:"Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1600px;margin:0 auto}} h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px}}
.legend{{display:flex;gap:10px;margin:12px 0 16px;font-size:13px}}
.legend span{{padding:4px 10px;border-radius:4px;font-weight:600}}
.b50{{background:#fde2e2;color:#c0392b}} .b40{{background:#fdebd0;color:#b95a00}}
.b30{{background:#fdf3cd;color:#8a6d00}} .b0{{background:#e2f0e4;color:#1e7e34}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}} .na{{color:#9aa0a6}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 7px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5}} td.name{{text-align:left;font-weight:600}}
td.num{{font-variant-numeric:tabular-nums}} tr.total td{{outline:1px solid #bbbfc8;background:#fafbfc}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
</style></head><body><div class="wrap">
<h1>5 年全历史信号 · 1:1 vs 1:2 独立重算（分股票 ES / ETF CE）</h1>
<div class="sub">从 signals_all.csv 原始 SELECTED 信号与本地不复权日线独立重算｜统一 +8% 止盈、30 交易日到期｜1:1 止损 −8%、1:2 止损 −16%｜不读取信号自带止盈止损参数、不扣成本｜有效回放 {len(data['1:1']):,} / {len(signals):,} 条</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<h2>一、股票 ES vs ETF CE：各策略两套口径对照</h2>
<table><thead>
<tr><th rowspan="2">策略</th><th colspan="6" style="background:#eef3ff">1:1（+8% / −8%）· 股票 ES</th><th colspan="6" style="background:#eef3ff">1:1（+8% / −8%）· ETF CE</th><th colspan="6" style="background:#fff2e8">1:2（+8% / −16%）· 股票 ES</th><th colspan="6" style="background:#fff2e8">1:2（+8% / −16%）· ETF CE</th></tr>
<tr>{''.join('<th>'+x+'</th>' for x in ['建仓','仅+8%','净胜','已平净胜','均收','PF']*4)}</tr>
</thead><tbody>{''.join(main_rows)}</tbody></table>
<h2>二、股票 ES / ETF CE 汇总</h2>
<table><thead>
<tr><th rowspan="2">类别</th><th colspan="6" style="background:#eef3ff">1:1（+8% / −8%）</th><th colspan="6" style="background:#fff2e8">1:2（+8% / −16%）</th></tr>
<tr>{''.join('<th>'+x+'</th>' for x in ['建仓','仅+8%','净胜','已平净胜','均收','PF']*2)}</tr>
</thead><tbody>{''.join(cls_rows)}</tbody></table>
<div class="note"><b>规则：</b>建仓日（entryDate）收盘价入场；后续 30 个交易日内先触及 +8% 为止盈、先触及 −8%/−16% 为止损；同日双触按止损；未触发则第 30 日收盘结算；OPEN 为 K 线不足 30 日未到期单，保留在全口径分母中。<br>
<b>仅+8%</b> = 先摸 +8% 且未先破止损 ÷ 全部建仓；<b>净胜</b> = 只赢（止盈 + 30日到期浮盈）÷ 全部建仓；<b>已平净胜</b> = 盈利平仓 ÷ 已平仓；<b>均收</b> = 已平仓平均收益%；<b>PF</b> = 盈利总额 ÷ 亏损总额；<b>*</b> = 样本 &lt;30 条。<br>
本次为完全独立重算：统一参数、不采用信号自带 takeProfitPct / stopLossPct / maxHoldingDays，因此弱市反弹等策略与此前按自带参数回放的结果会不同。</div>
</div></body></html>'''
open(HTML, 'w', encoding='utf-8').write(doc)
print('CSV →', CSV)
print('HTML →', HTML)
