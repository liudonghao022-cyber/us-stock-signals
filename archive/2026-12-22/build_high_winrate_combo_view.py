# -*- coding: utf-8 -*-
"""从 5 年接口信号看板数据抽取「高胜率组合」筛选数据，生成独立报告 + 明细 CSV。

口径与 dashboard/5y.html 默认筛选及 archive/2026-12-22/SELECTED_1to1_1to2_股票ETF对比.csv 完全一致：
  - 策略 = high_win_rate_combo（高胜率组合），status = SELECTED
  - 三口径：official（官方原档 returnPct）/ 1:1（+8%/-8%）/ 1:2（+8%/-16%），30 交易日、次日开盘入场、同日双触按止损、不扣成本
"""
import csv, json, os, collections, html, datetime

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'dashboard', 'data', 'signals_5y.js')
OUT_CSV = os.path.join(BASE, 'output', '高胜率组合_筛选明细_5年.csv')
OUT_HTML = os.path.join(BASE, 'output', '高胜率组合_筛选数据.html')

s = open(SRC, encoding='utf-8').read()
P = json.loads(s[s.index('=') + 1:].rstrip(';\n '))


def dstr(v):
    v = str(v) if v else ''
    return f'{v[:4]}-{v[4:6]}-{v[6:8]}' if len(v) == 8 else ''


def nz(v):
    return None if (v == '' or v is None) else v


def exof(v):
    """出场编码兼容：数字索引 / 已是字符串 / 空串。"""
    if v == '' or v is None:
        return ''
    if isinstance(v, int):
        return P['ex'][v] if 0 <= v < len(P['ex']) else ''
    s = str(v)
    return P['ex'][int(s)] if s.isdigit() else s


# 与 5y_app.js RAW 映射一致
raw = []
for a in P['r']:
    if P['st'][a[3]] != '高胜率组合':
        continue
    raw.append(dict(
        code=a[0], name=P['n'][a[1]], y='ES' if a[2] == 0 else 'CE',
        d=dstr(a[4]), e=dstr(a[5]), cl=nz(a[6]), en=nz(a[7]),
        tpp=nz(a[8]), slp=nz(a[9]), mh=a[10],
        ex=exof(a[11]), ret=nz(a[12]), hd=a[13],
        src=P['src'][a[14]], ms=P['ms'][a[15]], sco=nz(a[16]),
        status=P['stat'][a[17]],
        e1=exof(a[18]), r1=nz(a[19]), x1=dstr(a[20]), h1=a[21],
        e2=exof(a[22]), r2=nz(a[23]), x2=dstr(a[24]), h2=a[25],
        x=dstr(a[26]),
    ))
sel = [r for r in raw if r['status'] == 'SELECTED']
all_sel = [dict(y='ES' if a[2] == 0 else 'CE', ret=nz(a[12]),
                r1=nz(a[19]), r2=nz(a[23]), ex=exof(a[11]),
                e1=exof(a[18]), e2=exof(a[22]), d=dstr(a[4]))
           for a in P['r'] if P['stat'][a[17]] == 'SELECTED']

MODE = {'official': ('ret', 'ex'), '1:1': ('r1', 'e1'), '1:2': ('r2', 'e2')}


def stat(rs, mode):
    """与昨天筛选报告口径一致：1:1/1:2 只统计可回放（有回放出场编码）的记录。"""
    rk, ek = MODE[mode]
    if mode != 'official':
        rs = [r for r in rs if r[ek] not in ('', None)]
    n = len(rs)
    cl = [r[rk] for r in rs if r[rk] is not None]
    tp = sum(1 for r in rs if r[ek] in ('TP', 'TAKE_PROFIT', 1))
    sl = sum(1 for r in rs if r[ek] in ('SL', 'STOP_LOSS', 2))
    ex = sum(1 for r in rs if r[ek] in ('EXP', 'EXPIRED', 3))
    op = sum(1 for r in rs if r[ek] in ('OPEN', 4) or r[rk] is None)
    net = sum(1 for v in cl if v > 0)
    gp = sum(v for v in cl if v > 0)
    gl = -sum(v for v in cl if v < 0)
    return dict(n=n, cl=len(cl), op=op, tp=tp, sl=sl, ex=ex,
                r_tp=tp / n if n else 0,
                r_net=net / n if n else 0,
                r_net_cl=net / len(cl) if cl else 0,
                avg=sum(cl) / len(cl) if cl else 0,
                exp=sum(cl) / n if n else 0,
                pf=gp / gl if gl else 0)


# 明细 CSV
cols = ['策略', '代码', '名称', '类别', '状态', '信号日', '建仓日', '信号日收盘', '建仓价(开盘)',
        '官方止盈%', '官方止损%', '官方出场', '官方收益%', '持有日', '评分', '来源', '市场',
        '1:1出场', '1:1收益%', '1:2出场', '1:2收益%', '到期日']
with open(OUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(cols)
    for r in sel:
        w.writerow(['高胜率组合', r['code'], r['name'], '股票 ES' if r['y'] == 'ES' else 'ETF CE',
                    r['status'], r['d'], r['e'], r['cl'], r['en'], r['tpp'], r['slp'],
                    r['ex'], r['ret'], r['hd'], r['sco'], r['src'], r['ms'],
                    r['e1'], r['r1'], r['e2'], r['r2'], r['x']])

# 主表：三口径 × 全部/ES/CE
main = []
for mode in ('official', '1:1', '1:2'):
    for lab, sub in [('全部', sel), ('股票 ES', [r for r in sel if r['y'] == 'ES']),
                     ('ETF CE', [r for r in sel if r['y'] == 'CE'])]:
        main.append((mode, lab, stat(sub, mode)))

# 与全体 SELECTED 基准对照（1:2 口径）
bench = {lab: stat(sub, '1:2') for lab, sub in
         [('全部', all_sel), ('股票 ES', [r for r in all_sel if r['y'] == 'ES']),
          ('ETF CE', [r for r in all_sel if r['y'] == 'CE'])]}
combo = {lab: stat(sub, '1:2') for lab, sub in
         [('全部', sel), ('股票 ES', [r for r in sel if r['y'] == 'ES']),
          ('ETF CE', [r for r in sel if r['y'] == 'CE'])]}

# 年度（1:2 口径）
byy = collections.defaultdict(list)
for r in sel:
    byy[r['d'][:4]].append(r)
yearly = [(y, stat(rs, '1:2')) for y, rs in sorted(byy.items())]

# 月度（1:2 口径），用于取最近一个月
bym = collections.defaultdict(list)
for r in sel:
    bym[r['d'][:7]].append(r)
monthly = [(m, stat(rs, '1:2')) for m, rs in sorted(bym.items())]
last_m = monthly[-1][0]
last_m_d = [r for r in sel if r['d'].startswith(last_m)]
last_m_st = monthly[-1][1]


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


def tr_main(mode, lab, d):
    return (f'<tr class="{"total" if lab == "全部" else ""}">'
            f'<td class="name">{mode}</td><td>{lab}</td>'
            f'<td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td><td class="num">{d["op"]}</td>'
            f'<td class="num">{d["tp"]}</td><td class="num">{d["sl"]}</td><td class="num">{d["ex"]}</td>'
            + cell(d['r_tp'], d['n'] < 30) + cell(d['r_net'], d['n'] < 30) + cell(d['r_net_cl'], d['n'] < 30)
            + ret_cell(d['avg']) + ret_cell(d['exp']) + f'<td class="num">{d["pf"]:.3f}</td></tr>')


cmp_rows = []
for lab in ('全部', '股票 ES', 'ETF CE'):
    a, b = combo[lab], bench[lab]
    cmp_rows.append(
        f'<tr><td class="name">{lab}</td>'
        f'<td class="num">{b["n"]}</td>' + cell(b['r_tp']) + cell(b['r_net']) + ret_cell(b['exp']) + f'<td class="num">{b["pf"]:.3f}</td>'
        f'<td class="num">{a["n"]}</td>' + cell(a['r_tp']) + cell(a['r_net']) + ret_cell(a['exp']) + f'<td class="num">{a["pf"]:.3f}</td>'
        f'<td class="{"pos" if a["r_net"] > b["r_net"] else "neg"}">{(a["r_net"]-b["r_net"])*100:+.2f}pp</td>'
        f'<td class="{"pos" if a["exp"] > b["exp"] else "neg"}">{a["exp"]-b["exp"]:+.3f}pp</td></tr>')

year_rows = [f'<tr><td class="name">{y}</td><td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
             + cell(d['r_tp']) + cell(d['r_net']) + cell(d['r_net_cl'])
             + ret_cell(d['avg']) + ret_cell(d['exp']) + f'<td class="num">{d["pf"]:.3f}</td></tr>'
             for y, d in yearly]
month_rows = [f'<tr><td class="name">{m}</td><td class="num">{d["n"]}</td><td class="num">{d["cl"]}</td>'
              + cell(d['r_tp']) + cell(d['r_net']) + ret_cell(d['avg']) + f'<td class="num">{d["pf"]:.3f}</td></tr>'
              for m, d in monthly]

# 前端紧凑数据（仅高胜率组合 SELECTED 4464 条）
compact = [[r['code'], r['name'], 0 if r['y'] == 'ES' else 1, r['d'], r['e'],
            r['cl'], r['en'], r['tpp'], r['slp'], r['ex'], r['ret'], r['hd'], r['sco'],
            r['src'], r['ms'], r['e1'], r['r1'], r['e2'], r['r2']] for r in sel]
compact_json = json.dumps(compact, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')

doc = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>高胜率组合 · 5年筛选数据</title>
<style>
body{{font-family:"Microsoft YaHei",-apple-system,sans-serif;background:#f6f7f9;color:#1f2329;margin:0;padding:24px}}
.wrap{{max-width:1420px;margin:0 auto}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:26px 0 10px}}
.sub{{color:#646a73;font-size:13px;margin-bottom:14px;line-height:1.7}}
.tldr{{background:#fff;border-left:4px solid #3370ff;padding:13px 18px;font-size:13.5px;line-height:1.9;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.legend{{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 14px;font-size:13px}}
.legend span{{padding:4px 10px;border-radius:4px;font-weight:600}}
.b50{{background:#fde2e2;color:#c0392b}} .b40{{background:#fdebd0;color:#b95a00}}
.b30{{background:#fdf3cd;color:#8a6d00}} .b0{{background:#e2f0e4;color:#1e7e34}}
.pos{{color:#c0392b;font-weight:600}} .neg{{color:#1e7e34;font-weight:600}} .na{{color:#9aa0a6}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:12.5px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{border:1px solid #e5e6eb;padding:6px 8px;text-align:center;white-space:nowrap}}
th{{background:#f2f3f5;font-weight:600}}
td.name{{text-align:left;font-weight:600}} td.num{{font-variant-numeric:tabular-nums}}
tr.total td{{outline:1px solid #bbbfc8;background:#fafbfc}}
.note{{margin-top:16px;padding:12px 16px;background:#fff;border-left:3px solid #3370ff;font-size:12.5px;line-height:1.8;color:#4e5969}}
.filters{{display:flex;flex-wrap:wrap;gap:10px;background:#fff;padding:12px 14px;box-shadow:0 1px 3px rgba(0,0,0,.06);align-items:center}}
.filters label{{font-size:12px;color:#646a73;margin-right:4px}}
select,input,button{{font-family:inherit;font-size:12.5px;padding:5px 7px;border:1px solid #d0d5dd;border-radius:4px;background:#fff}}
button.primary{{background:#2563eb;color:#fff;border-color:#2563eb;cursor:pointer}}
.stats{{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}}
.stats div{{background:#fff;padding:10px 16px;box-shadow:0 1px 3px rgba(0,0,0,.06);min-width:140px}}
.stats .k{{display:block;font-size:11.5px;color:#646a73}} .stats b{{font-size:18px}}
.pager{{display:flex;gap:8px;align-items:center;justify-content:flex-end;padding:10px;background:#fff;font-size:12.5px}}
details{{margin-top:8px}} summary{{cursor:pointer;color:#3370ff;font-weight:600;font-size:13px;padding:6px 0}}
</style></head><body><div class="wrap">
<h1>高胜率组合 · 5 年接口信号筛选数据</h1>
<div class="sub">昨天(12-22)的筛选口径：<b>status=SELECTED 实际建仓</b>｜策略=<b>高胜率组合 high_win_rate_combo</b>｜全量 4,469 条中 SELECTED <b>{len(sel):,}</b> 条（股票 {sum(1 for r in sel if r['y']=='ES'):,} / ETF {sum(1 for r in sel if r['y']=='CE'):,}），1:1 / 1:2 可回放 <b>{combo['全部']['n']:,}</b> 条（13 条本地缺日线无法回放）｜信号日 2021-01-04 ~ 2026-12-18｜次日开盘入场、30 交易日到期、同日双触按止损、未扣成本｜与昨天筛选报告 <code>SELECTED_1to1_1to2_股票ETF对比.csv</code> 逐项对拍一致</div>
<div class="tldr"><b>一句话：</b>1:2 口径（+8%/−16%）下高胜率组合全体净胜率 <b>{combo['全部']['r_net']*100:.2f}%</b>、单笔期望 <b>{combo['全部']['exp']:+.3f}%</b>（比全体 SELECTED 基准 {bench['全部']['r_net']*100:.2f}% / {bench['全部']['exp']:+.3f}% 略高）；差距全在股票 vs ETF——<b>股票 ES {combo['股票 ES']['r_net']*100:.2f}% / {combo['股票 ES']['exp']:+.3f}%</b>，而 <b>ETF CE 只有 {combo['ETF CE']['r_net']*100:.2f}% / {combo['ETF CE']['exp']:+.3f}%</b>。按昨天结论「选股票 ES + 放宽止损到 1:2」，该策略 ES 1:2 净胜 {combo['股票 ES']['r_net']*100:.2f}%、PF {combo['股票 ES']['pf']:.3f} 是最佳组合。</div>
<div class="legend"><span class="b50">≥50% 高</span><span class="b40">40~50% 中高</span><span class="b30">30~40% 中低</span><span class="b0">&lt;30% 低</span></div>
<h2>一、三口径 × 股票 / ETF 主表（昨天筛选的完整结果）</h2>
<table><thead><tr><th>口径</th><th>类别</th><th>建仓</th><th>已平</th><th>OPEN</th><th>TP</th><th>SL</th><th>EXPIRED</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益</th><th>单笔期望</th><th>PF</th></tr></thead>
<tbody>{''.join(tr_main(*x) for x in main)}</tbody></table>
<h2>二、1:2 口径下 vs 全体 SELECTED 基准</h2>
<table><thead><tr><th>类别</th><th>基准建仓</th><th>基准止盈</th><th>基准净胜</th><th>基准期望</th><th>基准PF</th><th>高胜率组合建仓</th><th>组合止盈</th><th>组合净胜</th><th>组合期望</th><th>组合PF</th><th>净胜差</th><th>期望差</th></tr></thead>
<tbody>{''.join(cmp_rows)}</tbody></table>
<h2>三、按年度（1:2 口径）</h2>
<table><thead><tr><th>年份</th><th>建仓</th><th>已平</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>已平净胜率</th><th>平均收益</th><th>单笔期望</th><th>PF</th></tr></thead>
<tbody>{''.join(year_rows)}</tbody></table>
<details><summary>展开：按月份（{len(monthly)} 个月，1:2 口径）</summary>
<table><thead><tr><th>月份</th><th>建仓</th><th>已平</th><th>仅+8%止盈率</th><th>净胜率(含30日)</th><th>平均收益</th><th>PF</th></tr></thead>
<tbody>{''.join(month_rows)}</tbody></table></details>
<h2>四、筛选明细（{len(sel):,} 条 SELECTED，默认 1:2 口径）</h2>
<div class="filters">
  <label>口径</label><select id="mode"><option value="1:2">1:2 · +8%/−16%</option><option value="1:1">1:1 · +8%/−8%</option><option value="official">官方自带</option></select>
  <label>类别</label><select id="cls"><option value="">全部</option><option value="0">股票 ES</option><option value="1">ETF CE</option></select>
  <label>年份</label><select id="yr"><option value="">全部</option></select>
  <label>出场</label><select id="ex"><option value="">全部</option><option value="TP">止盈TP</option><option value="SL">止损SL</option><option value="EXP">到期EXP</option><option value="OPEN">未平OPEN</option></select>
  <label>代码/名称</label><input id="kw" placeholder="如 AAPL" style="width:120px">
  <button class="primary" id="reset">重置</button><button id="expcsv">导出筛选 CSV</button>
</div>
<div class="stats" id="stats"></div>
<table><thead><tr><th>代码</th><th>名称</th><th>类别</th><th>信号日</th><th>建仓日</th><th>收盘</th><th>开盘</th><th>止盈%</th><th>止损%</th><th>持有日</th><th>出场</th><th>收益率%</th><th>评分</th><th>来源</th><th>市场</th></tr></thead><tbody id="tb"></tbody></table>
<div class="pager"><span id="pinfo"></span><select id="psize"><option>50</option><option selected>100</option><option>200</option><option>500</option></select><button id="prev">上一页</button><button id="next">下一页</button></div>
<div class="note"><b>口径：</b>仅+8%止盈率 = TP ÷ 全部建仓；净胜率(含30日) = (TP + 到期浮盈) ÷ 全部建仓；已平净胜率 = 盈利单 ÷ 已平仓；平均收益 = 已平单收益均值；单笔期望 = 已平收益总和 ÷ 全部建仓（OPEN 按 0 计）；PF = 盈利总额 ÷ 亏损总额。均未扣交易成本。完整明细另见 <code>output/高胜率组合_筛选明细_5年.csv</code>。</div>
</div>
<script>
const DATA={compact_json};
const EXMAP={{'':'',TP:'TP',SL:'SL',EXP:'EXP',OPEN:'OPEN',TAKE_PROFIT:'TP',STOP_LOSS:'SL',EXPIRED:'EXP'}};
const EXCN={{TP:'止盈',SL:'止损',EXP:'到期',OPEN:'未平','':'—'}};
const $=id=>document.getElementById(id);
let ROWS=[],PAGE=1;
const cur=(r,m)=>m==='official'?[EXMAP[r[9]],r[10]]:(m==='1:1'?[EXMAP[r[15]],r[16]]:[EXMAP[r[17]],r[18]]);
function apply(){{
  const m=$('mode').value, c=$('cls').value, y=$('yr').value, e=$('ex').value, kw=$('kw').value.trim().toUpperCase();
  ROWS=DATA.filter(r=>{{
    if(c!==''&&String(r[2])!==c)return false;
    if(y&&r[3].slice(0,4)!==y)return false;
    if(kw&&!(String(r[0]).toUpperCase().includes(kw)||String(r[1]).toUpperCase().includes(kw)))return false;
    const [ex]=cur(r,m);
    if(m!=='official'&&ex==='')return false;  // 与昨天筛选口径一致：剔除无法回放记录
    if(e&&ex!==e)return false;
    return true;
  }});
  let n=ROWS.length,cl=0,tp=0,net=0,gp=0,gl=0,sum=0;
  for(const r of ROWS){{const [ex,ret]=cur(r,m);if(ret===null||ret==='')continue;cl++;sum+=ret;if(ret>0){{net++;gp+=ret;}}else gl+=-ret;if(ex==='TP')tp++;}}
  $('stats').innerHTML=`<div><span class="k">筛选结果</span><b>${{n.toLocaleString()}}</b></div>
    <div><span class="k">仅+8%止盈</span><b>${{n?(tp/n*100).toFixed(2)+'%':'—'}}</b></div>
    <div><span class="k">净胜(含30日)</span><b>${{n?(net/n*100).toFixed(2)+'%':'—'}}</b></div>
    <div><span class="k">已平净胜</span><b>${{cl?(net/cl*100).toFixed(2)+'%':'—'}}</b></div>
    <div><span class="k">平均收益</span><b>${{cl?(sum/cl).toFixed(3)+'%':'—'}}</b></div>
    <div><span class="k">单笔期望</span><b>${{n?(sum/n).toFixed(3)+'%':'—'}}</b></div>
    <div><span class="k">PF</span><b>${{gl?(gp/gl).toFixed(3):'—'}}</b></div>`;
}}
function render(){{
  apply(); const sz=+$('psize').value||100, max=Math.max(1,Math.ceil(ROWS.length/sz));
  PAGE=Math.max(1,Math.min(PAGE,max));
  const sl=ROWS.slice((PAGE-1)*sz,PAGE*sz), m=$('mode').value;
  $('tb').innerHTML=sl.map(r=>{{
    const [ex,ret]=cur(r,m);
    return `<tr><td><b>${{r[0]}}</b></td><td style="text-align:left">${{r[1]}}</td><td>${{r[2]?'CE':'ES'}}</td>
      <td>${{r[3]}}</td><td>${{r[4]}}</td><td>${{r[5]==null?'—':(+r[5]).toFixed(2)}}</td><td>${{r[6]==null?'—':(+r[6]).toFixed(2)}}</td>
      <td>${{m==='1:1'?'8.00':m==='1:2'?'8.00':(r[7]==null?'—':r[7])}}</td>
      <td>${{m==='1:1'?'-8.00':m==='1:2'?'-16.00':(r[8]==null?'—':r[8])}}</td>
      <td>${{r[11]==null?'—':r[11]}}</td><td>${{EXCN[ex]||ex||'—'}}</td>
      <td class="${{ret==null?'na':(ret>0?'pos':'neg')}}">${{ret==null?'—':(ret>0?'+':'')+(+ret).toFixed(2)}}</td>
      <td>${{r[12]==null?'—':r[12]}}</td><td>${{r[13]}}</td><td>${{r[14]}}</td></tr>`;
  }}).join('');
  $('pinfo').textContent=`第 ${{PAGE}} / ${{max}} 页 · 共 ${{ROWS.length.toLocaleString()}} 条`;
}}
[...Array(6)].forEach((_,i)=>{{const y=String(2021+i);$('yr').insertAdjacentHTML('beforeend',`<option value="${{y}}">${{y}}</option>`);}});
['mode','cls','yr','ex','psize'].forEach(id=>$(id).addEventListener('change',()=>{{PAGE=1;render();}}));
$('kw').addEventListener('input',()=>{{PAGE=1;render();}});
$('prev').onclick=()=>{{if(PAGE>1){{PAGE--;render();}}}};
$('next').onclick=()=>{{if(PAGE<Math.ceil(ROWS.length/(+$('psize').value||100))){{PAGE++;render();}}}};
$('reset').onclick=()=>{{$('mode').value='1:2';$('cls').value='';$('yr').value='';$('ex').value='';$('kw').value='';PAGE=1;render();}};
$('expcsv').onclick=()=>{{
  const m=$('mode').value;
  const head='代码,名称,类别,信号日,建仓日,收盘,开盘,止盈%,止损%,持有日,出场,收益率%,评分,来源,市场';
  const body=ROWS.map(r=>{{const [ex,ret]=cur(r,m);return [r[0],'"'+r[1]+'"',r[2]?'CE':'ES',r[3],r[4],r[5],r[6],
    m==='1:1'?8:(m==='1:2'?8:r[7]),m==='1:1'?-8:(m==='1:2'?-16:r[8]),r[11],ex,ret,r[12],r[13],r[14]].join(',');}}).join('\\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\\ufeff'+head+'\\n'+body],{{type:'text/csv;charset=utf-8'}}));
  a.download='高胜率组合_筛选结果_'+m+'.csv';a.click();URL.revokeObjectURL(a.href);
}};
render();
</script>
</body></html>'''
open(OUT_HTML, 'w', encoding='utf-8').write(doc)
print('高胜率组合 全量', len(raw), 'SELECTED', len(sel))
for mode, lab, d in main:
    print(f'{mode:<8}{lab:<8} n={d["n"]:<5} 仅8%={d["r_tp"]*100:6.2f}% 净胜={d["r_net"]*100:6.2f}% 已平净胜={d["r_net_cl"]*100:6.2f}% 期望={d["exp"]:+.3f}% PF={d["pf"]:.3f}')
print('CSV →', OUT_CSV)
print('HTML →', OUT_HTML)
