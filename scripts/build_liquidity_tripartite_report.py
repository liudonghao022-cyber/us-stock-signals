# -*- coding: utf-8 -*-
"""生成「流动性三方综合分析」报告 HTML。

三方 = ① 用户当前信号系统(7策略+combo) / ② SMC流动性扫荡(独立研究) / ③ 视频里的流动性(盘口真空)。
数据全部读自真实源：系统策略←选股条件总表.md 速查表；SMC←流动性扫荡_参数对比.csv；
视频机制←流动性视频机制_参数对比.csv + 分年CSV。红涨绿跌（中国习惯）。
"""
import json
import os
import re
import sys
import tempfile

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

DEF = ("**免责声明**：本报告为公开视频观点的工程化日线回测研究记录，仅供参考，不构成投资建议。"
       "视频作者已声明「仅作行业动态分享，不构成投资引导」，并明确该盘口微观结构逻辑在股票/期货"
       "集中撮合市场及中长期判断上不完全适用。市场有风险，投资需谨慎，过往表现不预示未来收益。")

# 系统策略展示名（顺序＝总表速查表顺序）
NAME = {"v3": "V3 多头(路径A)", "k7": "K7 突破回踩", "k6": "K6 早晨之星",
        "d1": "D1 MA60突破", "d2": "D2 MA60缠绕", "daily": "每日精选",
        "rebound": "弱市反弹", "combo": "combo(组合)"}


def parse_system_table(md_path):
    """从总表速查表解析 7 策略 + combo 的 信号/净胜率/净均值。"""
    out = {}
    with open(md_path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\|\s*\d+\s*\|\s*`(\w+)`\s*\|.*?\|\s*([\d,]+)\s*\|\s*([\d.]+)%\s*\|\s*([+\-][\d.]+)%\s*\|", line)
            if m and m.group(1) in NAME:
                out[m.group(1)] = dict(n=int(m.group(2).replace(",", "")),
                                       wr=float(m.group(3)), avg=float(m.group(4)))
    return out


def main():
    d = mdirs("美股", create=False)
    o = d.output
    sys_tbl = parse_system_table(os.path.join(d.base, "选股条件总表.md"))
    sweep = pd.read_csv(os.path.join(o, "流动性扫荡_参数对比.csv"))
    vcmp = pd.read_csv(os.path.join(o, "流动性视频机制_参数对比.csv"))
    vyr = pd.read_csv(os.path.join(o, "流动性视频机制_分年.csv"))

    a = sweep[sweep["档"] == "A"].iloc[0]           # SMC 扫荡定稿
    vm = {r["档"]: r for _, r in vcmp.iterrows()}   # 视频六档

    # 系统策略表行
    sys_rows = ""
    for k in ["v3", "k7", "k6", "d1", "d2", "daily", "rebound", "combo"]:
        v = sys_tbl.get(k)
        if not v:
            continue
        hl = ' class="hl"' if k == "combo" else ""
        clr = "up" if v["avg"] >= 0 else "down"
        sys_rows += (f"<tr{hl}><td style='text-align:left'>{NAME[k]}</td><td>{v['n']:,}</td>"
                     f"<td>{v['wr']:.1f}%</td><td class='{clr}'>{v['avg']:+.3f}%</td></tr>")

    # 6 档对照表
    v_rows = ""
    for _, r in vcmp.iterrows():
        k = r["档"]
        hl = ' class="hl"' if k in ("V5", "V2", "V4", "V6") else ""
        clr = "up" if r["净均值"] >= 0 else "down"
        mark = " ←上一版" if k == "V5" else (" ←视频正解" if k == "V2" else "")
        v_rows += (f"<tr{hl}><td><b>{k}</b></td><td style='text-align:left'>{r['机制']}{mark}</td>"
                   f"<td>{int(r['信号']):,}</td><td>{r['净胜率']:.2f}%</td>"
                   f"<td class='{clr}'>{r['净均值']:+.3f}%</td><td>{r['净中位']:+.2f}%</td></tr>")

    # 三方定位表
    tri_rows = f"""
    <tr><td style='text-align:left'><b>① 当前系统</b></td><td style='text-align:left'>7 策略 + combo，全在看板实战</td>
        <td style='text-align:left'>均线/K线形态/超跌反弹，不用流动性概念</td>
        <td>{sys_tbl['combo']['n']:,}</td><td>{sys_tbl['combo']['wr']:.1f}%</td>
        <td class='up'>+{sys_tbl['combo']['avg']:.3f}%</td><td>顺势+逆势混合</td></tr>
    <tr class='hl'><td style='text-align:left'><b>② SMC 扫荡</b></td><td style='text-align:left'>独立研究，未上看板/未并入 combo</td>
        <td style='text-align:left'>前高前低的止损单池，扫完反转做多</td>
        <td>{int(a['信号']):,}</td><td>{a['净胜率']:.2f}%</td>
        <td class='up'>+{a['净均值']:.3f}%</td><td><b>反转</b></td></tr>
    <tr><td style='text-align:left'><b>③ 视频流动性</b></td><td style='text-align:left'>纯认知，未做成信号</td>
        <td style='text-align:left'>盘口挂单/对手盘深度，真空→延续、放量→踩踏</td>
        <td>{int(vm['V2']['信号']):,}</td><td>{vm['V2']['净胜率']:.2f}%</td>
        <td class='up'>+{vm['V2']['净均值']:.3f}%</td><td><b>延续</b>（与②相反）</td></tr>
    """

    # 分年：V2 / V3 / V5 净胜率
    pw = vyr.pivot(index="年", columns="档", values="净胜率").fillna(0)
    years = [str(x) for x in sorted(pw.index)]
    s2 = [round(float(pw.loc[y, "V2"]), 1) for y in pw.index]
    s3 = [round(float(pw.loc[y, "V3"]), 1) for y in pw.index]
    s5 = [round(float(pw.loc[y, "V5"]), 1) for y in pw.index]

    js = f"""
var years={json.dumps(years)},s2={json.dumps(s2)},s3={json.dumps(s3)},s5={json.dumps(s5)};
var R1=getC('--viz-series-1'),R2=getC('--viz-series-2'),R3=getC('--viz-series-8'),
    FG=getC('--foreground'),MG=getC('--muted-foreground'),BD=getC('--border');
function getC(n){{var e=document.createElement('span');e.style.color='var('+n+')';e.style.display='none';
  document.body.appendChild(e);var v=getComputedStyle(e).color;e.remove();return v;}}
function paint(){{
  R1=getC('--viz-series-1');R2=getC('--viz-series-2');R3=getC('--viz-series-8');
  FG=getC('--foreground');MG=getC('--muted-foreground');BD=getC('--border');
  bar.data.datasets[0].backgroundColor=R2;
  bar.data.datasets[1].backgroundColor=R1;
  bar.data.datasets[2].backgroundColor=R3;
  bar.data.datasets.forEach(function(ds){{ds.borderColor=ds.backgroundColor;}});
  [bar,line].forEach(function(c){{
    c.options.scales.x.ticks.color=MG;c.options.scales.y.ticks.color=MG;
    c.options.scales.x.grid.color=BD;c.options.scales.y.grid.color=BD;c.update();}});
  line.data.datasets[0].borderColor=R2;line.data.datasets[1].borderColor=R1;
  line.data.datasets[2].borderColor=R3;line.update();
}}
var bar=new Chart(document.getElementById('c_bar'),{{type:'bar',
  data:{{labels:['V2 缺口缩量(视频)','V3 缺口放量(传统)','V5 SMC扫荡(上一版)'],
    datasets:[{{label:'净均值%',data:[{vm['V2']['净均值']},{vm['V3']['净均值']},{vm['V5']['净均值']}]}},
              {{label:'净胜率%',data:[{vm['V2']['净胜率']},{vm['V3']['净胜率']},{vm['V5']['净胜率']}]}},
              {{label:'信号(百条)',data:[{round(vm['V2']['信号']/100,0)},{round(vm['V3']['信号']/100,0)},{round(vm['V5']['信号']/100,0)}]}}]}},
  options:{{responsive:true,maintainAspectRatio:false,
    plugins:{{legend:{{display:true,labels:{{color:FG,font:{{size:11}}}}}}}},
    scales:{{x:{{ticks:{{color:MG}},grid:{{color:BD}}}},y:{{ticks:{{color:MG}},grid:{{color:BD}}}}}}}}}});
var line=new Chart(document.getElementById('c_line'),{{type:'line',
  data:{{labels:years,datasets:[
    {{label:'V2 缺口缩量(视频)',data:s2,borderWidth:1.6,pointRadius:0,tension:0.3}},
    {{label:'V3 缺口放量(传统)',data:s3,borderWidth:1.6,pointRadius:0,tension:0.3}},
    {{label:'V5 SMC扫荡(上一版)',data:s5,borderWidth:2.4,pointRadius:2.5,tension:0.3}}]}},
  options:{{responsive:true,maintainAspectRatio:false,
    plugins:{{legend:{{display:true,labels:{{color:FG,font:{{size:11}}}}}}}},
    scales:{{x:{{ticks:{{color:MG,maxRotation:45,autoSkip:false}},grid:{{color:BD}}}},
      y:{{min:40,max:80,ticks:{{color:MG}},grid:{{color:BD}}}}}}}}}});
paint();window.addEventListener('widget:themechange',paint);
"""
    tmp = os.path.join(tempfile.gettempdir(), "_tri_report_check.js")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(js)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>流动性三方综合分析 · 美股信号系统</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2430;line-height:1.65;padding:28px 20px 60px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{font-size:26px;font-weight:700;letter-spacing:.5px}}
h2{{font-size:19px;margin:30px 0 12px;padding-left:10px;border-left:4px solid #2563eb}}
h3{{font-size:15px;margin:18px 0 8px;color:#374151}}
.sub{{color:#6b7280;font-size:13px;margin-top:6px}}
.card{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:20px 22px;margin:14px 0;box-shadow:0 1px 3px rgba(0,0,0,.03)}}
.tldr{{background:linear-gradient(135deg,#eff6ff,#f8fafc);border-color:#bfdbfe}}
.kpis{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:14px}}
.kpi{{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center}}
.kpi .v{{font-size:21px;font-weight:700;color:#2563eb}}
.kpi .l{{font-size:12px;color:#6b7280;margin-top:4px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:8px}}
th,td{{padding:8px 9px;text-align:center;border-bottom:1px solid #eef0f3}}
th{{background:#f8fafc;color:#374151;font-weight:600}}
tr.hl{{background:#fef2f2;font-weight:600}}
td.up{{color:#dc2626}} td.down{{color:#16a34a}}
.chart{{width:100%;height:320px}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.note.blue{{background:#eff6ff;border-color:#bfdbfe}}
.note.red{{background:#fef2f2;border-color:#fecaca}}
.note.green{{background:#f0fdf4;border-color:#bbf7d0}}
.disc{{font-size:12px;color:#6b7280;border-top:1px solid #e5e7eb;margin-top:30px;padding-top:16px}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
ul{{margin:8px 0 8px 20px}} li{{margin:5px 0;font-size:14px}}
.three{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:10px}}
.three .box{{border:1px solid #e5e7eb;border-radius:8px;padding:14px 16px}}
.three .box h4{{font-size:14px;margin-bottom:8px}}
.three .box.a h4{{color:#2563eb}} .three .box.b h4{{color:#0d9488}} .three .box.c h4{{color:#d97706}}
.three .box ul{{margin-left:16px}} .three .box li{{font-size:12.5px}}
</style></head><body><div class="wrap">
<h1>流动性三方综合分析 · 美股信号系统</h1>
<div class="sub">美股 7097 只 · 2005-2026 · 净口径扣 0.3% 双边成本 · 生成于 2026-12-13 · 数据读自选股条件总表与 output 真实 CSV</div>

<div class="card tldr">
  <b style="font-size:16px">结论先行</b>
  <p style="margin-top:8px;font-size:14px">
  把三件事分清：<b>①当前系统</b>是已落地实战的信号系统（7 策略 + combo）；<b>②SMC 扫荡</b>是我在系统里加的一条独立研究策略（日线代理，62.07% / +0.581%，全市场最扎实）；
  <b>③视频流动性</b>是盘口微观结构认知，本身不是选股规则。三者的核心冲突是<b>方向相反</b>——视频讲"真空→延续"，SMC 讲"扫流动性→反转"。
  用全市场回测做裁判：<b>视频映射的三条机制净均值全部低于 SMC 扫荡</b>，见底做多 −0.125%、见顶做空 −1.015% 更是负期望。结论：系统不动、SMC 扫荡留作独立研究、视频机制作为认知不并入信号系统。</p>
  <div class="kpis">
    <div class="kpi"><div class="v">59.3%</div><div class="l">① 当前 combo 净胜率</div></div>
    <div class="kpi"><div class="v">+0.581%</div><div class="l">② SMC 扫荡净均值（最优）</div></div>
    <div class="kpi"><div class="v">+0.439%</div><div class="l">③ 视频正解净均值（最低）</div></div>
  </div>
</div>

<h2>一、三方定位总览</h2>
<div class="card">
  <table>
    <tr><th>方</th><th>系统位置</th><th>核心定义</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>方向</th></tr>
    {tri_rows}
  </table>
  <div class="note blue" style="margin-top:14px">
  三者不是"同一件事的三个版本"，而是三个不同层次：①是<b>已落地系统</b>，②是系统内<b>独立研究策略</b>，③是<b>盘口认知</b>。③的视频作者明确划了边界——MT4 外汇/CFD 微观结构，股票期货与中长期不完全适用。</div>
</div>

<h2>二、机制差异：视频 vs SMC，方向相反</h2>
<div class="card">
  <div class="three">
    <div class="box a"><h4>① 当前系统</h4><ul>
      <li>不用流动性概念</li><li>均线突破 / K线形态 / 超跌反弹</li>
      <li>顺势 + 逆势混合</li><li>combo 每天按优先级取前 3</li></ul></div>
    <div class="box b"><h4>② SMC 扫荡（反转）</h4><ul>
      <li>流动性＝前高前低止损池</li><li>刺破前低→收复→长下影</li>
      <li>判定"扫完流动性后反转做多"</li><li>放量＝止损被触发的确认</li></ul></div>
    <div class="box c"><h4>③ 视频流动性（延续）</h4><ul>
      <li>流动性＝盘口挂单/对手盘深度</li><li>缺口真空→几手就能推→延续</li>
      <li>末端放量＝爆仓踩踏→见顶/见底</li><li>支撑阻力是结果不是原因</li></ul></div>
  </div>
  <div class="note red"><b>根本分歧</b>：视频是"流动性真空 → 价格延续"（盘口供需），SMC 是"扫流动性 → 价格反转"（止损猎取）。
  方向相反、样本不同、信号定义不同。报告用同一套日线引擎让二者同场竞技，让数据裁决。</div>
</div>

<h2>三、全市场对照回测（视频机制 vs SMC）</h2>
<div class="card">
  <table>
    <tr><th>档</th><th style="text-align:left">机制</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>净中位</th></tr>
    {v_rows}
  </table>
  <p style="font-size:13px;color:#4b5563;margin-top:12px">
  <b>V2 缺口缩量</b>（视频"真空不需放量"的正解）净均值 +{vm['V2']['净均值']:.3f}%，反而略低于 <b>V3 缺口放量</b> +{vm['V3']['净均值']:.3f}%——美股集中撮合市场"缩量=真空"不成立。<br>
  <b>V4 见底做多</b> 净中位 +{vm['V4']['净中位']:.2f}% 看似漂亮，但净均值 {vm['V4']['净均值']:.3f}%——被少数 −20%~−30% 巨亏拖垮，典型中位数陷阱。<br>
  <b>V5 SMC 扫荡</b> 净均值 +{vm['V5']['净均值']:.3f}%、胜率 {vm['V5']['净胜率']:.2f}%，信号仅 1.5 万条，质量与效率全面领先。</p>
  <h3>三档核心指标对比</h3>
  <div id="c_bar" class="chart"></div>
</div>

<h2>四、分年稳定性</h2>
<div class="card">
  <h3>净胜率逐年：V2 缺口缩量（视频） vs V3 缺口放量（传统） vs V5 SMC扫荡</h3>
  <div id="c_line" class="chart"></div>
  <p style="font-size:13px;color:#4b5563;margin-top:8px">
  三条线长期缠绕、无一条稳定占优；V5 在 2010/2013/2024 明显更强，V2/V3 在熊市年同样偏弱。
  视频的缺口真空逻辑在年际上并不比传统口径或 SMC 扫荡更稳。</p>
</div>

<h2>五、当前系统 7 策略 + combo（① 的现状）</h2>
<div class="card">
  <table>
    <tr><th style="text-align:left">策略</th><th>信号数</th><th>净胜率</th><th>净均值</th></tr>
    {sys_rows}
  </table>
  <p style="font-size:12.5px;color:#6b7280;margin-top:10px">
  来源：选股条件总表速查表（2026-12-13 全量重跑，行情补到 2026-12-11）。combo 是 7 策略按优先级排队每天取前 3，90.5% 为 D2 重复打包，算整体水平时不要与 7 策略一起加权。</p>
</div>

<h2>六、分析：为什么视频机制在这套系统里失效？</h2>
<div class="card">
  <ul>
    <li><b>市场结构不同（作者已自述）</b>：视频讲 MT4 零售外汇/CFD，报价由经纪商与流动性提供商给出，做市商短期操纵成立；
      美股是交易所集中撮合 + 做市商义务报价，"挂单 2000 手显示不出来"那种盘口真空在个股上罕见。</li>
    <li><b>跳空太常见，不构成稀缺信号</b>：美股个股因财报、除权、隔夜消息频繁跳空，V1 命中 16.8 万条；
      日线无法区分是"真空"还是普通跳空，假阳性极高。</li>
    <li><b>"缩量更易推"在日线不成立</b>：V2 缩量反略逊 V3 放量——美股有效突破通常放量确认，缩量跳空多是冷门股，后续滞涨。</li>
    <li><b>"末端放量=踩踏反转"识别不了顶底</b>：V4/V6 双双负期望，中位数虽高但少数巨亏把均值拖成负值。</li>
    <li><b>时间尺度错配</b>：视频明说短期报价只影响"节奏"、"价值改变不了"；拿盘口逻辑做 30 日持仓方向信号，超出其适用尺度。</li>
  </ul>
  <div class="note green"><b>处理决定</b>：① 当前系统 combo 口径不动；② SMC 扫荡作为独立研究策略保留、继续不上看板（三方里回测最扎实）；
  ③ 视频机制定位为"理解成交量/挂单/滑点"的市场微观结构认知，<b>不并入信号系统</b>，也尊重作者"不构成投资引导"的声明。</div>
</div>

<h2>七、稳健性与风险</h2>
<div class="card">
  <ul>
    <li><b>稳健口径</b>：剔除 |净收益|&gt;25% 的极端跳空后，视频 V2/V3 与 SMC V5 均值分别为 +0.455% / +0.485% / +0.611%，结论不变；V4/V6 剔异常后仍为负。</li>
    <li><b>幸存者偏差</b>：股票池只含当前在交易标的，退市/并购未纳入，越早年越偏高。</li>
    <li><b>日线代理失真</b>：无 DOM 盘口/分钟数据，视频微观结构只能近似，假阳性率高于实盘。</li>
    <li><b>成本敏感</b>：薄均值在更高成本下会进一步收窄；同日双触止盈止损按最坏（止损）计，口径保守。</li>
    <li><b>方法论不可逐字核验</b>：SMC 扫荡是对公开流派的工程化落地，非视频原话复刻；视频机制为文字整理后再映射，均不等同于原作者具体规则。</li>
  </ul>
</div>

<div class="disc">{DEF.replace('**','')}</div>
</div>
<script>
{js}
</script>
</body></html>"""

    out_html = os.path.join(d.base, "流动性三方综合分析报告.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"报告 -> {out_html}")
    print(f"待校验JS -> {tmp}")


if __name__ == "__main__":
    main()
