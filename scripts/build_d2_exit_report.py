# -*- coding: utf-8 -*-
"""生成 D2 两档出场净值对比报告（HTML，Chart.js 自包含）。"""
import io
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(BASE, "dashboard", "data", "capsim_d2_compare.js")
with io.open(src, encoding="utf-8") as f:
    s = f.read()
D = json.loads(s[s.index("=") + 1:s.rindex(";")])

# 再降采样一次，控制页面体积
STEP = 3
dates = D["dates"][::STEP]
c8 = D["tp8"][::STEP]
c5 = D["tp5"][::STEP]


def drawdown(curve):
    out, peak = [], curve[0]
    for v in curve:
        peak = max(peak, v)
        out.append(round((v / peak - 1) * 100, 2))
    return out


dd8 = drawdown(c8)
dd5 = drawdown(c5)
m8 = D["metrics"]["TP8/SL-15"]
m5 = D["metrics"]["TP5/SL-12"]


def money(v):
    return "${:,.0f}".format(v)


html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>D2 出场档净值对比 · TP8/SL-15 vs TP5/SL-12</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<style>
body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f7f8fa;color:#1f2937;margin:0;padding:32px}
.wrap{max-width:1080px;margin:0 auto}
h1{font-size:22px;margin:0 0 6px;font-weight:600}
.sub{color:#6b7280;font-size:13px;margin-bottom:24px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px 24px;margin-bottom:20px}
h2{font-size:15px;margin:0 0 14px;font-weight:600}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:20px}
.m{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:14px 16px}
.m .l{font-size:12px;color:#6b7280;margin-bottom:6px}
.m .v{font-size:20px;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:9px 10px;border-bottom:1px solid #eef0f3;text-align:right}
th:first-child,td:first-child{text-align:left}
th{color:#6b7280;font-weight:500;background:#f9fafb}
.up{color:#e0483a}.down{color:#188a5c}
.note{font-size:12px;color:#6b7280;line-height:1.7}
.chartbox{position:relative;height:360px}
.chartbox2{position:relative;height:220px}
.ok{background:#eaf6ef;border-left:3px solid #188a5c;padding:12px 16px;border-radius:6px;font-size:13px;line-height:1.7}
.warn{background:#fff7e6;border-left:3px solid #d97706;padding:12px 16px;border-radius:6px;font-size:13px;line-height:1.7}
</style></head><body><div class="wrap">
<h1>D2 出场档净值对比 · TP8/SL-15 vs TP5/SL-12</h1>
<div class="sub">同一批 __NSIG__ 条 D2 信号 · 本金 $100,000 · 每笔净值 2.5%（40 槽位）· 双边成本 0.3% · 2005-01 ~ 2026-12</div>

<div class="cards">
  <div class="m"><div class="l">TP8 年化</div><div class="v up">__A8__%</div></div>
  <div class="m"><div class="l">TP5 年化</div><div class="v up">__A5__%</div></div>
  <div class="m"><div class="l">TP8 最大回撤</div><div class="v down">__D8__%</div></div>
  <div class="m"><div class="l">TP5 最大回撤</div><div class="v down">__D5__%</div></div>
</div>

<div class="card">
<h2>净值曲线（对数坐标）</h2>
<div class="chartbox"><canvas id="eq" role="img" aria-label="两档出场净值曲线对比">净值曲线</canvas></div>
</div>

<div class="card">
<h2>回撤对比</h2>
<div class="chartbox2"><canvas id="dd" role="img" aria-label="两档出场回撤对比">回撤曲线</canvas></div>
</div>

<div class="card">
<h2>关键指标</h2>
<table>
<thead><tr><th>指标</th><th>TP8 / SL-15（生产）</th><th>TP5 / SL-12（高胜率）</th></tr></thead>
<tbody>
<tr><td>净胜率（逐笔，0.3%）</td><td>59.3%</td><td class="up">65.1%</td></tr>
<tr><td>每笔净均值</td><td class="up">+0.682%</td><td>+0.434%</td></tr>
<tr><td>平均持有日</td><td>21.9 天</td><td>18.9 天</td></tr>
<tr><td>期末权益</td><td class="up">__E8__</td><td>__E5__</td></tr>
<tr><td>总收益率</td><td class="up">__T8__%</td><td>__T5__%</td></tr>
<tr><td>年化</td><td class="up">__A8__%</td><td>__A5__%</td></tr>
<tr><td>最大回撤</td><td>__D8__%</td><td class="up">__D5__%</td></tr>
<tr><td>成交笔数</td><td>__N8__</td><td>__N5__</td></tr>
<tr><td>累计成本</td><td>__C8__</td><td>__C5__</td></tr>
</tbody></table>
</div>

<div class="card">
<div class="warn"><b>核心矛盾：胜率高 ≠ 收益高。</b> TP5 把止盈从 +8% 压到 +5%、止损从 −15% 收到 −12%，净胜率从 59.3% 抬到 65.1%，
但每笔净均值从 +0.682% 降到 +0.434%。换手更快（持有 21.9 → 18.9 天、成交 8,346 → 10,476 笔），
累计成本多付 __DC__，最终年化从 __A8__% 掉到 __A5__%。<b>多出来的 6 个百分点胜率，没有换来一分钱年化。</b></div>
<div class="ok" style="margin-top:12px"><b>TP5 的唯一好处是回撤：</b>从 __D8__% 收窄到 __D5__%（少 6 个百分点）。
如果你更在意净值波动、且能接受年化低 1.5 个点，TP5 才值得换；否则维持 TP8 生产档。</div>
</div>

<div class="card note">
口径：两档用同一批 22,030 条 D2 信号、同一撮合顺序（按建仓日 + 代码）、同一资金规则，唯一变量是出场价与持有天数。
逐日盯市用 signals_d2.js 的 r1~r30 复权路径；成本买入扣 0.15%、卖出扣 0.15%。曲线每 9 个交易日取 1 点显示，指标按全量逐日计算。
生成脚本 <code>scripts/compare_d2_exit_curves.py</code> / <code>scripts/build_d2_exit_report.py</code>。
</div>
</div>
<script>
const dates=__DATES__, c8=__CURVE8__, c5=__CURVE5__, dd8=__DD8__, dd5=__DD5__;
const opt=(log)=>({responsive:true,maintainAspectRatio:false,
  plugins:{legend:{display:true,position:'top',labels:{boxWidth:12,font:{size:12}}}},
  scales:{x:{ticks:{maxTicksLimit:12,font:{size:11},color:'#6b7280'},grid:{display:false}},
          y:{type:log?'logarithmic':'linear',ticks:{color:'#6b7280',font:{size:11},callback:v=>v>=1000?'$'+(v/1000).toFixed(0)+'k':'$'+v},grid:{color:'#eef0f3'}}}}});
new Chart(document.getElementById('eq'),{type:'line',data:{labels:dates,datasets:[
  {label:'TP8 / SL-15（年化 6.07%）',data:c8,borderColor:'#2563eb',backgroundColor:'transparent',borderWidth:1.6,pointRadius:0,tension:.1},
  {label:'TP5 / SL-12（年化 4.60%）',data:c5,borderColor:'#ea580c',backgroundColor:'transparent',borderWidth:1.6,pointRadius:0,tension:.1}]},options:opt(true)});
new Chart(document.getElementById('dd'),{type:'line',data:{labels:dates,datasets:[
  {label:'TP8 / SL-15',data:dd8,borderColor:'#2563eb',backgroundColor:'rgba(37,99,235,.08)',fill:true,borderWidth:1.2,pointRadius:0,tension:.1},
  {label:'TP5 / SL-12',data:dd5,borderColor:'#ea580c',backgroundColor:'rgba(234,88,12,.08)',fill:true,borderWidth:1.2,pointRadius:0,tension:.1}]},options:opt(false)});
</script></body></html>"""

html = (html
        .replace("__NSIG__", str(D["n_sig"]))
        .replace("__A8__", "%.2f" % m8["年化%"]).replace("__A5__", "%.2f" % m5["年化%"])
        .replace("__D8__", "%.1f" % m8["最大回撤%"]).replace("__D5__", "%.1f" % m5["最大回撤%"])
        .replace("__E8__", money(m8["期末权益"])).replace("__E5__", money(m5["期末权益"]))
        .replace("__T8__", "%.1f" % m8["总收益率%"]).replace("__T5__", "%.1f" % m5["总收益率%"])
        .replace("__N8__", str(m8["笔数"])).replace("__N5__", str(m5["笔数"]))
        .replace("__C8__", money(m8["累计成本"])).replace("__C5__", money(m5["累计成本"]))
        .replace("__DC__", money(m5["累计成本"] - m8["累计成本"]))
        .replace("__DATES__", json.dumps(dates))
        .replace("__CURVE8__", json.dumps(c8)).replace("__CURVE5__", json.dumps(c5))
        .replace("__DD8__", json.dumps(dd8)).replace("__DD5__", json.dumps(dd5)))

out = os.path.join(BASE, "D2出场档净值对比_20261205.html")
with io.open(out, "w", encoding="utf-8") as f:
    f.write(html)
print("-> %s (%d KB)" % (out, os.path.getsize(out) // 1024))
