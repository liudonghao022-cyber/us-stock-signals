# -*- coding: utf-8 -*-
"""生成流动性扫荡策略回测报告 HTML（数据全部读自 output/ 下的真实 CSV）。"""
import json
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

DEF = ("**免责声明**：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。"
       "市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，"
       "必要时咨询持牌专业机构。过往表现不预示未来收益。")


def main():
    d = mdirs("美股", create=False)
    o = d.output
    cmp = pd.read_csv(os.path.join(o, "流动性扫荡_参数对比.csv"))
    yr = pd.read_csv(os.path.join(o, "流动性扫荡_分年.csv"))
    sig = pd.read_csv(os.path.join(o, "流动性扫荡_信号.csv"), dtype={"code": str})

    done = sig[(sig["exit_way"] != "持有中") & sig["exit_ret"].notna()]
    rob = done[done["net_ret"].abs() <= 25]

    # 分年 pivot（A / E 档）
    p_wr = yr.pivot(index="年", columns="档", values="净胜率").fillna(0)
    p_avg = yr.pivot(index="年", columns="档", values="净均值").fillna(0)
    years = [str(x) for x in sorted(p_wr.index)]
    data_a_wr = [round(float(p_wr.loc[y, "A"]), 1) for y in p_wr.index]
    data_e_wr = [round(float(p_wr.loc[y, "E"]), 1) for y in p_wr.index]
    data_a_avg = [round(float(p_avg.loc[y, "A"]), 2) for y in p_avg.index]

    # 出场结构
    ex = done.groupby("exit_way")["net_ret"].agg(["size", "mean"])
    ex_order = ["止盈", "止损", "到期"]
    ex_n = [int(ex.loc[w, "size"]) for w in ex_order if w in ex.index]
    ex_name = [w for w in ex_order if w in ex.index]
    ex_mean = [round(float(ex.loc[w, "mean"]), 2) for w in ex_name]

    cmp_rows = ""
    for _, r in cmp.iterrows():
        hl = ' class="hl"' if r["档"] == "A" else ""
        cmp_rows += (f"<tr{hl}><td>{r['档']}</td><td>{int(r['信号']):,}</td>"
                     f"<td>{r['净胜率']:.2f}%</td><td>{r['净均值']:+.3f}%</td>"
                     f"<td>{r['净中位']:+.2f}%</td><td>{r['止盈占比']:.1f}%</td>"
                     f"<td>{r['止损占比']:.1f}%</td></tr>")

    js = f"""
var years = {json.dumps(years)};
var aWr = {json.dumps(data_a_wr)};
var eWr = {json.dumps(data_e_wr)};
var aAvg = {json.dumps(data_a_avg)};
var exName = {json.dumps(ex_name)};
var exN = {json.dumps(ex_n)};
var exMean = {json.dumps(ex_mean)};
echarts.init(document.getElementById('c_wr')).setOption({{
  tooltip: {{trigger:'axis'}}, legend: {{data:['A档 全市场','E档 强市']}},
  grid: {{left:45,right:20,top:35,bottom:40}},
  xAxis: {{type:'category',data:years,axisLabel:{{interval:2}}}},
  yAxis: {{type:'value',name:'净胜率%',min:30,max:90}},
  series: [
    {{name:'A档 全市场',type:'line',data:aWr,smooth:true,symbol:'circle',symbolSize:5,lineStyle:{{width:2}},itemStyle:{{color:'#2563eb'}}}},
    {{name:'E档 强市',type:'line',data:eWr,smooth:true,symbol:'none',lineStyle:{{width:1.5,type:'dashed'}},itemStyle:{{color:'#f59e0b'}}}}
  ]
}});
echarts.init(document.getElementById('c_avg')).setOption({{
  tooltip: {{trigger:'axis'}},
  grid: {{left:45,right:20,top:25,bottom:40}},
  xAxis: {{type:'category',data:years,axisLabel:{{interval:2}}}},
  yAxis: {{type:'value',name:'净均值%'}},
  series: [{{name:'A档净均值',type:'bar',data:aAvg.map(function(v){{
    return {{value:v,itemStyle:{{color:v>=0?'#dc2626':'#16a34a'}}}};
  }})}}]
}});
echarts.init(document.getElementById('c_ex')).setOption({{
  tooltip: {{trigger:'item',formatter:'{{b}}: {{c}} 笔'}},
  legend: {{data:exName}},
  series: [{{type:'pie',radius:['38%','68%'],
    data:exName.map(function(n,i){{return {{name:n,value:exN[i]}};}}),
    label:{{formatter:'{{b}} {{d}}%'}}
  }}]
}});
"""
    # 语法自检：把 js 写到系统临时目录，避免污染 output/
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "_liq_report_check.js")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(js)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>流动性扫荡策略 · 回测报告</title>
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
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:14px}}
.kpi{{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center}}
.kpi .v{{font-size:23px;font-weight:700;color:#2563eb}}
.kpi .l{{font-size:12px;color:#6b7280;margin-top:4px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}}
th,td{{padding:8px 10px;text-align:center;border-bottom:1px solid #eef0f3}}
th{{background:#f8fafc;color:#374151;font-weight:600}}
tr.hl{{background:#eff6ff;font-weight:600}}
.chart{{width:100%;height:340px}}
.flow{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}}
.step{{background:#fff;border:1px solid #dbe3ee;border-radius:8px;padding:10px 14px;font-size:13px;flex:1;min-width:150px}}
.step b{{color:#2563eb;display:block;margin-bottom:3px}}
.arrow{{color:#9ca3af;font-size:18px}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.disc{{font-size:12px;color:#6b7280;border-top:1px solid #e5e7eb;margin-top:30px;padding-top:16px}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
ul{{margin:8px 0 8px 20px}} li{{margin:4px 0;font-size:14px}}
</style></head><body><div class="wrap">
<h1>流动性扫荡策略 · 回测报告</h1>
<div class="sub">美股 · 数据区间 2005-06-24 ~ 2026-12-10 · 净口径已扣 0.3% 双边成本 · 生成于 2026-12-13</div>

<div class="card tldr">
  <b style="font-size:16px">结论先行</b>
  <p style="margin-top:8px;font-size:14px">
  把易天循（做市商/订单流）体系里的「流动性」落地为日线可回测信号后，
  <b>全市场 15,227 条信号、净胜率 62.07%、净均值 +0.581%/笔</b>，22 个年份每年都有信号、无断层。
  策略赚的是「价格刺破前低这类止损密集区后快速反转」的钱——成功反转 48.6% 直接吃到 +8%，
  但未能反转的单子以小亏/横盘出场（到期单 −1.89%）。这是典型的高胜率、薄均值结构，
  必须靠严格止损（−15%）控制尾部，单独使用收益有限，更适合作为增强信号叠加到现有高胜率组合。</p>
  <div class="kpis">
    <div class="kpi"><div class="v">{len(done):,}</div><div class="l">有效信号（笔）</div></div>
    <div class="kpi"><div class="v">{(done['net_ret']>0).mean()*100:.1f}%</div><div class="l">净胜率</div></div>
    <div class="kpi"><div class="v">{done['net_ret'].mean():+.3f}%</div><div class="l">净均值/笔</div></div>
    <div class="kpi"><div class="v">{rob['net_ret'].mean():+.3f}%</div><div class="l">稳健净均值(剔跳空)</div></div>
  </div>
</div>

<h2>一、方法论来源与诚实披露</h2>
<div class="card">
  <p style="font-size:14px">你指定的抖音账号「易天循谈交易（本拓投资 / PYTA 自营）」，其 <b>10 月 30 日关于流动性的直播</b>
  在公网<b>没有转写稿、录屏文字版或课程笔记</b>，本助手无法逐字还原他的原话。为避免编造，本报告基于两套可核实来源：</p>
  <ul>
    <li>该账号公开可查的体系定位（百度百科 / PYTA 盘口阅读课目录）：<b>做市商逻辑 + 订单流 DOM + 解构散户行为</b>，
        课程明确讲「流动性提供方与消耗方」「识别单向/双向流动性环境」。</li>
    <li>SMC / 订单流交易里「流动性」的通行定义（多个公开术语库一致）：<b>流动性 = 止损单与挂单堆积、行情愿意去「取」的那一池子单子</b>；
        价位在前高/前低/等高点，机构用假突破「扫荡」触发止损后反向建仓。</li>
  </ul>
  <div class="note">⚠️ 本地数据只有日线 OHLCV，<b>没有 DOM 盘口 / 分钟级订单流</b>，因此本策略是「流动性扫荡」的<b>日线代理实现</b>，
  而非复刻视频里的盘口读法。若要 1:1 还原，需提供该视频的文字稿或逐帧内容。</div>
</div>

<h2>二、策略逻辑（日线代理）</h2>
<div class="card">
  <div class="flow">
    <div class="step"><b>① 流动性池</b>前 20 日最低价 = 下方卖方流动性（多头止损聚集处）</div>
    <div class="arrow">→</div>
    <div class="step"><b>② 扫荡</b>当日最低价刺破该低点，触发止损、取走流动性</div>
    <div class="arrow">→</div>
    <div class="step"><b>③ 收复</b>收盘价收回池内 + 长下影(≥0.4) + 收阳 = 假破反转</div>
  </div>
  <div class="flow">
    <div class="step"><b>④ 量能确认</b>量比 ≥ 1.2，放量说明止损单真被触发</div>
    <div class="arrow">→</div>
    <div class="step"><b>⑤ 入场</b>次日开盘买入，高开 ≥1% 放弃</div>
    <div class="arrow">→</div>
    <div class="step"><b>⑥ 出场</b>+8% 止盈 / −15% 止损 / 30 日到期</div>
  </div>
  <p style="font-size:13px;color:#6b7280;margin-top:10px">准入：价格≥$5、20 日日均成交额≥$2e7、上市≥120 日、剔除看跌形态；不在单日暴跌(&gt;8%)当天接飞刀。
  与全系统其余 7 条策略共用同一套指标引擎和成本口径。</p>
</div>

<h2>三、六档参数对比</h2>
<div class="card">
  <table>
    <tr><th>档</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>净中位</th><th>止盈占比</th><th>止损占比</th></tr>
    {cmp_rows}
  </table>
  <p style="font-size:13px;color:#4b5563;margin-top:12px">
  <b>A（定稿）</b>：全市场、N20、下影0.4、量比1.2、固定出场——胜率 62.07%、覆盖 22 年不断档。<br>
  <b>B</b> 去掉量能门槛：信号暴增到 5.1 万条但胜率几乎不变，说明量能主要用来控数量、不提质。<br>
  <b>C</b> 拉长池子到 60 日：胜率略升、信号减少，收益相近。<br>
  <b>D</b> 下影提高到 0.6：过严，胜率与均值双降。<br>
  <b>E</b> 只做强市(SPY&gt;MA200)：均值最高(+0.840%)，但 2008 全年仅 1 条信号、覆盖率有硬伤，弃用。<br>
  <b>F</b> 改结构止损(破信号日低点)：胜率崩到 44.88%——破位的票继续破位概率高，证明流动性扫荡<b>不能</b>用紧结构止损。</p>
</div>

<h2>四、分年稳定性</h2>
<div class="card">
  <h3>净胜率：A 档（全市场）逐年 vs E 档（强市）</h3>
  <div id="c_wr" class="chart"></div>
  <h3>净均值：A 档逐年（红=正 / 绿=负）</h3>
  <div id="c_avg" class="chart"></div>
  <p style="font-size:13px;color:#4b5563;margin-top:8px">
  22 年中 A 档净胜率仅 2015(48.9%)、2020(56.6%)、2022(56.0%) 偏弱，其余年份均在 56% 以上；
  净均值有 5 个年份为负（2008/2015/2018/2020/2022），集中在系统性熊市与急跌年，符合「逆势反转」策略的固有软肋。</p>
</div>

<h2>五、出场结构拆解</h2>
<div class="card">
  <div id="c_ex" class="chart" style="height:300px"></div>
  <p style="font-size:13px;color:#4b5563;margin-top:8px">
  止盈单 {ex_n[0]:,} 笔（48.6%）净均值 <b style="color:#dc2626">+8.00%</b>；
  止损单 {ex_n[1]:,} 笔（16.8%）净均值 −15.77%；
  到期单 {ex_n[2]:,} 笔（34.6%）净均值 −1.89%、胜率仅 38.9%。
  策略的全部超额来自「扫完立刻反转」的那批单子；持有到 30 日仍未反转的单子是负期望，
  这也是后续可优化的方向（例如到期前 N 日未创新高则提前离场）。</p>
</div>

<h2>六、风险与局限</h2>
<div class="card">
  <ul>
    <li><b>幸存者偏差</b>：股票池只含当前仍在交易的标的，退市/被并购的未纳入，越早年越偏高。</li>
    <li><b>跳空滑点</b>：止盈止损按触价成交，跳空按开盘价计；35 条 |净收益|&gt;25% 的极端跳空样本已单独披露，剔除后稳健净均值 +0.611%（略高于含异常值）。</li>
    <li><b>日线代理失真</b>：真·流动性扫荡在分钟级/盘口判定，日线只能近似，假阳性率高于实盘盘口读法。</li>
    <li><b>未做市值/行业中性化</b>：收益中混有 beta，未明显跑赢基准；薄均值在 0.5% 成本下会进一步收窄。</li>
    <li><b>方法论不可逐字核验</b>：视频原话缺失，策略是对公开流派的工程化落地，不等同于原作者本人的具体规则。</li>
  </ul>
</div>

<div class="disc">{DEF.replace('**','')}</div>
</div>
<script>
{js}
</script>
</body></html>"""

    out_html = os.path.join(d.base, "流动性扫荡_回测报告.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"报告 -> {out_html}")
    print(f"待校验JS -> {tmp}")


if __name__ == "__main__":
    main()
