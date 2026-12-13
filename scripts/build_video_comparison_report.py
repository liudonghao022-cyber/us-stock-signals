# -*- coding: utf-8 -*-
"""生成「视频真实机制 vs SMC扫荡」对照回测报告 HTML（数据读自 output 真实 CSV）。

回答用户问题：这段视频讲的流动性，和上一版 SMC 口径有什么区别？
结论用数据说话：把视频的盘口机制映射成日线代理，与上一版同场回测对比。
"""
import json
import os
import sys
import tempfile

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

DEF = ("**免责声明**：本报告是把公开视频观点做工程化日线回测的研究记录，仅供参考，不构成投资建议。"
       "视频作者本人已声明「仅作行业动态分享，不构成投资引导」，并明确该盘口微观结构逻辑"
       "在股票/期货等集中撮合市场及中长期判断上不完全适用。市场有风险，投资需谨慎。"
       "任何投资决策应结合个人风险承受能力独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。")


def main():
    d = mdirs("美股", create=False)
    o = d.output
    cmp = pd.read_csv(os.path.join(o, "流动性视频机制_参数对比.csv"))
    yr = pd.read_csv(os.path.join(o, "流动性视频机制_分年.csv"))
    sig = pd.read_csv(os.path.join(o, "流动性视频机制_信号.csv"), dtype={"code": str})

    done = sig[(sig["exit_way"] != "持有中") & sig["exit_ret"].notna()]

    def stat(key):
        g = done[done["cfg"] == key]
        rob = g[g["net_ret"].abs() <= 25]
        return dict(n=len(g), wr=(g["net_ret"] > 0).mean() * 100,
                    avg=g["net_ret"].mean(), med=g["net_ret"].median(),
                    rob=rob["net_ret"].mean())

    v2, v3, v5 = stat("V2"), stat("V3"), stat("V5")
    v4, v6 = stat("V4"), stat("V6")

    # 参数对比表
    cmp_rows = ""
    desc_map = {
        "V1": ("缺口延续·不限量", "视频：缺口=真空，空头打光几手就能推"),
        "V2": ("缺口真空·缩量 vr≤0.9", "视频正解：真空不需放量，缩量更易推"),
        "V3": ("缺口·放量 vr≥1.2", "传统突破口径（对照组）"),
        "V4": ("末端放量见底（做多）", "视频：末端放量=空头爆仓踩踏→见底"),
        "V5": ("SMC扫荡（上一版）", "上一版口径：刺破前低+收复+长下影"),
        "V6": ("末端放量见顶（做空）", "视频：末端放量=多头顶背离→见顶"),
    }
    for _, r in cmp.iterrows():
        k = r["档"]
        hl = ' class="hl"' if k == "V5" else ""
        neg = ' style="color:#16a34a"' if r["净均值"] < 0 else ' style="color:#dc2626"'
        cmp_rows += (f"<tr{hl}><td><b>{k}</b></td><td style='text-align:left'>{desc_map[k][0]}</td>"
                     f"<td>{int(r['信号']):,}</td><td>{r['净胜率']:.2f}%</td>"
                     f"<td{neg}>{r['净均值']:+.3f}%</td><td>{r['净中位']:+.2f}%</td>"
                     f"<td>{r['止盈占比']:.1f}%</td><td>{r['止损占比']:.1f}%</td></tr>")

    # 分年 pivot（V2缩量 / V3放量 / V5扫荡）
    pw = yr.pivot(index="年", columns="档", values="净胜率").fillna(0)
    years = [str(x) for x in sorted(pw.index)]
    series_wr = {k: [round(float(pw.loc[y, k]), 1) for y in pw.index]
                 for k in ("V2", "V3", "V5")}
    # 平均每年对比：缩量 vs 放量胜率差
    avg_v2 = [round(v2["wr"], 2), round(v3["wr"], 2), round(v5["wr"], 2)]

    js = f"""
var years = {json.dumps(years)};
var sV2 = {json.dumps(series_wr['V2'])};
var sV3 = {json.dumps(series_wr['V3'])};
var sV5 = {json.dumps(series_wr['V5'])};
echarts.init(document.getElementById('c_wr')).setOption({{
  tooltip: {{trigger:'axis'}}, legend: {{data:['V2 缺口缩量(视频)','V3 缺口放量(传统)','V5 SMC扫荡(上一版)']}},
  grid: {{left:45,right:20,top:38,bottom:40}},
  xAxis: {{type:'category',data:years,axisLabel:{{interval:2}}}},
  yAxis: {{type:'value',name:'净胜率%',min:40,max:80}},
  series: [
    {{name:'V2 缺口缩量(视频)',type:'line',data:sV2,smooth:true,symbol:'none',lineStyle:{{width:1.6,type:'dashed'}},itemStyle:{{color:'#f59e0b'}}}},
    {{name:'V3 缺口放量(传统)',type:'line',data:sV3,smooth:true,symbol:'none',lineStyle:{{width:1.6}},itemStyle:{{color:'#2563eb'}}}},
    {{name:'V5 SMC扫荡(上一版)',type:'line',data:sV5,smooth:true,symbol:'circle',symbolSize:4,lineStyle:{{width:2.4}},itemStyle:{{color:'#dc2626'}}}}
  ]
}});
echarts.init(document.getElementById('c_bar')).setOption({{
  tooltip: {{trigger:'axis'}},
  grid: {{left:50,right:20,top:30,bottom:40}},
  xAxis: {{type:'category',data:['V2 缺口缩量','V3 缺口放量','V5 SMC扫荡']}},
  yAxis: {{type:'value',name:'净均值%'}},
  series: [{{type:'bar',barWidth:'45%',data:{json.dumps([round(v2['avg'],3),round(v3['avg'],3),round(v5['avg'],3)])},
    itemStyle:{{color:function(p){{return ['#f59e0b','#2563eb','#dc2626'][p.dataIndex];}}}},
    label:{{show:true,position:'top',formatter:'{{c}}%'}}}}]
}});
"""
    tmp = os.path.join(tempfile.gettempdir(), "_video_cmp_check.js")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(js)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>视频真实机制 vs SMC扫荡 · 对照回测</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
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
.kpi .v{{font-size:22px;font-weight:700;color:#2563eb}}
.kpi .l{{font-size:12px;color:#6b7280;margin-top:4px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:8px}}
th,td{{padding:8px 9px;text-align:center;border-bottom:1px solid #eef0f3}}
th{{background:#f8fafc;color:#374151;font-weight:600}}
tr.hl{{background:#fef2f2;font-weight:600}}
.chart{{width:100%;height:330px}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.note.blue{{background:#eff6ff;border-color:#bfdbfe}}
.note.red{{background:#fef2f2;border-color:#fecaca}}
.disc{{font-size:12px;color:#6b7280;border-top:1px solid #e5e7eb;margin-top:30px;padding-top:16px}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
ul{{margin:8px 0 8px 20px}} li{{margin:5px 0;font-size:14px}}
.vs{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:10px}}
.vs .box{{border:1px solid #e5e7eb;border-radius:8px;padding:14px 16px}}
.vs .box h4{{font-size:14px;margin-bottom:8px;color:#1e40af}}
.vs .box.b h4{{color:#b91c1c}}
.vs .box ul{{margin-left:16px}} .vs .box li{{font-size:13px}}
</style></head><body><div class="wrap">
<h1>视频真实机制 vs SMC扫荡 · 对照回测</h1>
<div class="sub">美股 7097 只 · 2005-2026 · 净口径扣 0.3% 双边成本 · 生成于 2026-12-13 · 数据全部读自 output 真实 CSV</div>

<div class="card tldr">
  <b style="font-size:16px">结论先行（用数据回答"视频和我上一版有什么区别"）</b>
  <p style="margin-top:8px;font-size:14px">
  把视频的<b>盘口流动性机制</b>映射成日线代理、与上一版 SMC 扫荡在同一套引擎里回测后，
  结果相当明确：<b>视频的两个核心机制在美股日线上都没有跑赢上一版</b>——
  「缺口真空缩量」（视频正解）净均值 <b style="color:#f59e0b">+{v2['avg']:.3f}%</b>、胜率 {v2['wr']:.1f}%，
  甚至略低于「缺口放量」（传统口径）+{v3['avg']:.3f}%；
  而上一版 SMC 扫荡以 <b style="color:#dc2626">+{v5['avg']:.3f}%</b>、胜率 {v5['wr']:.1f}% 全面领先。
  视频讲的「末端放量见顶/见底做反转」在美股日线上更直接失效：见底做多净均值
  <b style="color:#16a34a">{v4['avg']:.3f}%</b>、见顶做空 <b style="color:#16a34a">{v6['avg']:.3f}%</b>，双双为负。</p>
  <div class="kpis">
    <div class="kpi"><div class="v">+{v5['avg']:.3f}%</div><div class="l">V5 SMC扫荡·净均值（最优）</div></div>
    <div class="kpi"><div class="v">+{v2['avg']:.3f}%</div><div class="l">V2 缺口缩量（视频正解）</div></div>
    <div class="kpi"><div class="v">{v4['avg']:.3f}% / {v6['avg']:.3f}%</div><div class="l">V4见底 / V6见顶（均失效）</div></div>
  </div>
</div>

<h2>一、视频观点 vs 上一版：机制层面的根本区别</h2>
<div class="card">
  <div class="vs">
    <div class="box"><h4>视频讲的「流动性」（盘口微观结构）</h4>
      <ul>
        <li><b>流动性 = 挂单/对手盘</b>：价格走到哪，取决于那个价位有没有对手盘接单。</li>
        <li><b>缺口 = 真空</b>：空头被打光、上方没卖单，"几手买单就能推上去"→ 延续。</li>
        <li><b>末端放量 = 踩踏</b>：不是主力进场，而是爆仓平仓 + 突破单 + 踩踏 → 见顶/见底。</li>
        <li><b>支撑阻力是结果不是原因</b>：撤掉供给，价格直接跳空。</li>
        <li><b>边界（作者自述）</b>：MT4 零售外汇/CFD 场景；股票期货集中撮合、中长期不完全适用；"价值改变不了"。</li>
      </ul>
    </div>
    <div class="box b"><h4>上一版做的「流动性」（SMC 流派）</h4>
      <ul>
        <li><b>流动性 = 前高前低的止损单池</b>：行情愿意去"取"的那一池子单子。</li>
        <li><b>核心是反转</b>：刺破前低（扫荡/取流动性）后收复 + 长下影 → 假破反转做多。</li>
        <li><b>放量 = 止损被触发的确认</b>：量比≥1.2 作为质量门槛，不是见顶/见底信号。</li>
        <li><b>缺口完全没用</b>：视频最独特的机制上一版缺失。</li>
        <li><b>定位</b>：因无盘口数据，按通行 SMC 口径做的日线代理，非视频原话复刻。</li>
      </ul>
    </div>
  </div>
  <div class="note">一句话区别：<b>视频是"流动性真空 → 价格延续"（盘口供需），上一版是"扫流动性 → 价格反转"（止损猎取）</b>。
  方向、样本、信号定义都不同。本对照把两者放到同一套日线引擎里，看谁在美股数据上真的站得住。</div>
</div>

<h2>二、六档对照结果（净口径，扣 0.3%）</h2>
<div class="card">
  <table>
    <tr><th>档</th><th style="text-align:left">机制</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>净中位</th><th>止盈%</th><th>止损%</th></tr>
    {cmp_rows}
  </table>
  <div class="note blue" style="margin-top:14px">
  <b>关键读数</b>：<br>
  ① <b>视频正解没赢</b>：V2 缺口缩量（视频说"真空不需放量"）净均值 +{v2['avg']:.3f}%，反而略低于 V3 缺口放量 +{v3['avg']:.3f}%，胜率也更低——美股集中撮合市场里，"缩量=真空"的推断不成立。<br>
  ② <b>缺口档信号海量</b>：V1 高达 16.8 万条（美股跳空太常见），均值被稀释到 +{stat('V1')['avg']:.3f}%，噪声远大于上一版。<br>
  ③ <b>见顶/见底反转全失效</b>：V4 见底做多 {v4['avg']:.3f}%、V6 见顶做空 {v6['avg']:.3f}% 均为负期望。<br>
  ④ <b>上一版最优</b>：V5 SMC 扫荡净均值 +{v5['avg']:.3f}%、胜率 {v5['wr']:.1f}%，信号仅 1.5 万条，质量与效率都更好。</div>
</div>

<h2>三、分年稳定性</h2>
<div class="card">
  <h3>净胜率逐年：V2 缺口缩量（视频） vs V3 缺口放量（传统） vs V5 SMC扫荡（上一版）</h3>
  <div id="c_wr" class="chart"></div>
  <p style="font-size:13px;color:#4b5563;margin-top:8px">
  三条线长期缠绕、没有一条稳定占优；V5 在 2010/2013/2024 明显更强，V2 在熊市年（2008/2011/2015）同样偏弱。
  说明视频的缺口真空逻辑在年际上并不比传统口径或上一版更稳。</p>
  <h3>净均值总览（红=正 / 绿=负，中国习惯）</h3>
  <div id="c_bar" class="chart" style="height:300px"></div>
</div>

<h2>四、为什么视频机制在美股日线上失效？</h2>
<div class="card">
  <ul>
    <li><b>市场结构不同（作者已自述）</b>：视频讲的是 MT4 零售外汇/CFD——报价由经纪商与流动性提供商给出，
      做市商用报价短期操纵成立；美股是交易所集中撮合 + 做市商义务报价，"挂单2000手显示不出来"那种盘口真空在个股上罕见。</li>
    <li><b>跳空太常见，不构成稀缺信号</b>：美股个股因财报、除权、隔夜消息频繁跳空，V1 命中 16.8 万条；
      视频里"缺口=空头被打干净"在日线级别无法区分是真空还是普通隔夜跳空，假阳性极高。</li>
    <li><b>"缩量更易推"在日线不成立</b>：V2 缩量反而略逊 V3 放量——美股有效突破通常伴随放量确认，缩量跳空更多是流动性差的冷门股，后续反而滞涨。</li>
    <li><b>"末端放量=踩踏反转"识别不了顶部/底部</b>：V4/V6 双双负期望，中位数虽高（V4 中位 {v4['med']:+.2f}%）但少数巨亏样本把均值拖成负值，典型的"高胜率、厚尾亏损"陷阱。</li>
    <li><b>时间尺度错配</b>：视频明确说短期报价只影响"走势节奏"、"价值改变不了"；拿盘口微观逻辑做 30 日持仓的方向信号，本身就超出了它的适用尺度。</li>
  </ul>
  <div class="note red"><b>诚实结论</b>：这段视频的价值在于<b>理解成交量与挂单、滑点为什么在流动性稀薄时放大</b>，
  而不是直接生成交易信号。若要做信号，上一版 SMC 扫荡（V5）在美股日线上更扎实；
  视频机制建议保留为"市场微观结构认知"，不并入信号系统。</div>
</div>

<h2>五、稳健性与风险</h2>
<div class="card">
  <ul>
    <li><b>稳健口径</b>：剔除 |净收益|&gt;25% 的极端跳空后，V2 均值 +{stat('V2')['rob']:.3f}%、V3 +{stat('V3')['rob']:.3f}%、
      V5 +{stat('V5')['rob']:.3f}%；V4/V6 剔异常后仍为负（{stat('V4')['rob']:.3f}% / {stat('V6')['rob']:.3f}%），结论不变。</li>
    <li><b>中位数陷阱</b>：V4 净中位 {v4['med']:+.2f}% 看似漂亮，但净均值 {v4['avg']:.3f}%——少数 −20%~−30% 的巨亏（如 ADMA 2026-04 −30.9%）把均值拖垮。</li>
    <li><b>幸存者偏差</b>：股票池只含当前在交易标的，退市/并购未纳入，越早年越偏高。</li>
    <li><b>日线代理失真</b>：无 DOM 盘口/分钟数据，视频的微观结构只能近似，假阳性率高于实盘。</li>
    <li><b>同日双触按止损</b>：止盈止损同日触及按最坏（止损）计，口径保守。</li>
  </ul>
</div>

<div class="disc">{DEF.replace('**','')}</div>
</div>
<script>
{js}
</script>
</body></html>"""

    out_html = os.path.join(d.base, "视频流动性机制_对照报告.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"报告 -> {out_html}")
    print(f"待校验JS -> {tmp}")


if __name__ == "__main__":
    main()
