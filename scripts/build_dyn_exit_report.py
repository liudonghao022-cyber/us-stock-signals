# -*- coding: utf-8 -*-
"""生成动态止盈止损回测报告 HTML（自包含，读 dyn_exit.js / dyn_capital.js）。"""
import io
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "动态止盈止损回测报告_20261205.html")

RULES = [
    ("base", "现行固定档", "+8%/−15%、K7箱底、K6星线、精选ATR、反弹2R"),
    ("hold", "纯持有到期", "不止盈不止损（对照组）"),
    ("ma", "均线支撑", "止损=最近MA/结构位，止盈=前高"),
    ("fib", "斐波那契", "38.2%回撤止损 + 1.618扩展止盈"),
    ("fibcap", "斐波+8%硬顶", "2×ATR动态止损 + 斐波止盈封顶8%"),
    ("atr", "ATR波动", "2×ATR止损 + 2R止盈"),
    ("blend", "结构+ATR取近", "止损取近、止盈取近"),
    ("rmult", "结构+3R", "结构止损 + 3R止盈"),
]
STGS = ["V3", "K7", "K6", "D1", "D2", "DAILY", "REBOUND"]
STG_CN = {"V3": "V3 多头", "K7": "K7 突破回踩", "K6": "K6 早晨之星", "D1": "D1 回踩",
          "D2": "D2 缠绕", "DAILY": "每日精选", "REBOUND": "弱市反弹"}


def load(name):
    with io.open(os.path.join(DATA, name), encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def main():
    dyn = load("dyn_exit.js")
    cap = load("dyn_capital.js")
    sm = {(r["策略"], r["规则"]): r for r in dyn["summary"]}

    rows = []
    for stg in STGS:
        for rk, cn, _ in RULES:
            r = sm.get((stg, rk))
            if not r:
                continue
            base = sm.get((stg, "base"), {})
            d_avg = r["净均值%"] - base.get("净均值%", 0)
            cls = ' class="pick"' if rk == "base" else (' class="dim"' if rk in ("ma", "blend", "rmult") else "")
            rows.append('<tr%s><td>%s</td><td>%s</td><td>%.1f%%</td><td>%+.3f%%</td>'
                        '<td>%+.3f</td><td>%.2f</td><td>%.1f</td></tr>'
                        % (cls, stg, cn, r["净胜率%"], r["净均值%"], d_avg, r["盈亏比"], r["平均持有日"]))

    cap_rows = []
    for stg in STGS:
        b = cap.get(stg + "_base", {})
        f = cap.get(stg + "_fibcap", {})
        dann = f.get("年化%", 0) - b.get("年化%", 0)
        ddd = f.get("最大回撤%", 0) - b.get("最大回撤%", 0)
        cap_rows.append('<tr><td>%s</td><td>%.2f%%</td><td>%.2f%%</td><td class="%s">%+.2fpp</td>'
                        '<td>%.1f%%</td><td>%.1f%%</td><td>%+.1fpp</td></tr>'
                        % (STG_CN[stg], b.get("年化%", 0), f.get("年化%", 0),
                           "up" if dann > 0 else "down", dann,
                           b.get("最大回撤%", 0), f.get("最大回撤%", 0), ddd))

    curves = {}
    for stg in ["D2", "DAILY"]:
        for rk in ("base", "fibcap"):
            curves["%s_%s" % (stg, rk)] = cap.get(stg + "_" + rk, {}).get("curve", [])

    rule_cards = "".join('<div class="rc"><b>%s</b><span>%s</span></div>' % (cn, desc)
                         for _, cn, desc in RULES)

    html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>动态止盈止损 · 七策略回测</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--line:#e3e6ec;--text:#1f2430;--muted:#6b7280;--accent:#2563eb;--up:#d92020;--down:#128a48}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
  font:14px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{padding:20px 28px;background:var(--panel);border-bottom:1px solid var(--line)}
h1{margin:0 0 6px;font-size:21px}h1 small{font-weight:400;color:var(--muted);font-size:12px;margin-left:10px}
.sub{color:var(--muted);font-size:13px}
main{max-width:1180px;margin:0 auto;padding:20px 28px 60px}
section{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:18px}
h2{font-size:17px;margin:0 0 12px;padding-left:9px;border-left:3px solid var(--accent)}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid var(--line);padding:6px 10px;text-align:right}
th{background:#fafbfd;color:#4b5563;text-align:center;white-space:nowrap}
td:nth-child(1),td:nth-child(2){text-align:left}
tr.pick{background:#fff7e6;font-weight:600}tr.dim{color:#9aa2ae}
.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}
.rcards{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:8px}
.rc{background:#fafbfd;border:1px solid var(--line);border-radius:8px;padding:9px 12px}
.rc b{display:block;font-size:13px;color:var(--accent)}.rc span{font-size:12px;color:var(--muted)}
.warn{background:#fff7e6;border:1px solid #fde68a;color:#92400e;border-radius:8px;padding:12px 15px;margin:12px 0;font-size:13px}
.good{background:#eef6ff;border:1px solid #bfdbfe;color:#1e3a8a;border-radius:8px;padding:12px 15px;margin:12px 0;font-size:13px}
.chartbox{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:10px}
.chartbox h3{font-size:13px;margin:0 0 6px;color:#374151}
canvas{width:100%;height:190px}.legend{font-size:12px;color:var(--muted);margin-top:4px}
</style></head><body>
<header><h1>动态止盈止损 · 七策略回测<small>2026-12-05 · 89,886 条信号 · 双边 0.3% · 真实 high/low 触发</small></h1>
<div class="sub">用 MA20/60/120/200 + 斐波那契 + ATR 设计止盈止损规则，逐一回测。<b>结论：现行的 +8%/−15% 已经很好，动态规则没能跑赢。</b></div></header>
<main>

<section><h2>一、测了哪几套规则</h2>
<div class="rcards">__RULE_CARDS__</div>
<div class="warn"><b>全部只用信号日及之前的数据定价</b>，无未来函数。入场用次日开盘，触发用真实每日高低价；同根 K 线双触按止损；跳空按开盘成交；每笔扣 0.3% 成本。</div>
</section>

<section><h2>二、逐笔结果：7 策略 × 8 规则（净口径）</h2>
<table><thead><tr><th>策略</th><th>规则</th><th>净胜率</th><th>净均值/笔</th><th>vs现行</th><th>盈亏比</th><th>持有日</th></tr></thead>
<tbody>__ROWS__</tbody></table>
<div class="sub" style="margin-top:8px">黄色 = 现行档。看 "vs现行" 列：所有 MA/斐波/ATR 动态规则几乎全为负值。</div>
</section>

<section><h2>三、核心结论：现行规则才是最好的</h2>
<div class="good">
<b>没有一个动态规则能全面跑赢现行的 +8%/−15%。</b>
以 D2 为例：现行净均值 +0.692%，而 ATR 止损 +0.335%、斐波 +0.294%、均线 −0.045%。
D1 更明显：现行 +0.317%，ATR +0.200%、均线 −0.189%、斐波 +0.037%。
原因是美股趋势股买入后的正常回撤常常就有 3%~5%，用 2×ATR（约 −3%）做止损会被日内噪音反复打掉——
止损太紧，胜率从 59% 掉到 38%~44%，省下的亏损远不够抵消错过的盈利。
</div>
<div class="warn">
<b>"hold 收益更高"不等于该取消止盈止损。</b>纯持有到期（hold）在 K7/D2/精选上净均值确实更高（如 D2 +0.923% vs 现行 +0.692%），
但胜率更低、回撤更大（资金曲线回撤普遍深 5~10pp）。它是"用胜率和稳定性换收益"，不是免费午餐。
</div>
<div class="warn">
<b>一个必须说明的修正过程：</b>中途发现护栏代码把止损价格写反（<code>min(maxstop,…)</code> 应为 <code>max(maxstop,…)</code>），
导致第一版所有动态规则的止损都被压成 −15%，得出"fibcap 大幅提升"的假结论。修正护栏后重新全量回测，
止损真正按 ATR/结构位定价（−3%~−8%），结论随即反转为"动态规则全面不如现行"。<b>本报告是修正后的最终版。</b>
</div>
</section>

<section><h2>四、资金曲线佐证</h2>
<div class="sub">本金 10 万、每笔净值 2.5%、双边 0.3%、40 槽位、逐日盯市。对比现行 base 与动态 fibcap。</div>
<table style="margin-top:10px"><thead><tr><th>策略</th><th>base年化</th><th>fibcap年化</th><th>变化</th><th>base回撤</th><th>fibcap回撤</th><th>变化</th></tr></thead>
<tbody>__CAP_ROWS__</tbody></table>
<div class="chartbox">
<div><h3>D2 · 净值曲线</h3><canvas id="cD2"></canvas><div class="legend">红=现行　蓝=动态fibcap</div></div>
<div><h3>每日精选 · 净值曲线</h3><canvas id="cDAILY"></canvas><div class="legend">红=现行　蓝=动态fibcap</div></div>
</div>
</section>

<section><h2>五、最终落地</h2>
<table><thead><tr><th style="text-align:left">策略</th><th style="text-align:left">止盈止损规则</th><th style="text-align:left">说明</th></tr></thead><tbody>
<tr><td>V3 / D1 / D2</td><td style="text-align:left">+8% 止盈 / −15% 止损 / 30 日</td><td style="text-align:left">回测证明最优，不改</td></tr>
<tr><td>K7</td><td style="text-align:left">+8% 止盈 / 箱体下沿止损 / 30 日</td><td style="text-align:left">结构止损优于固定百分比</td></tr>
<tr><td>K6</td><td style="text-align:left">+8% 止盈 / 星线低点止损 / 30 日</td><td style="text-align:left">结构止损优于固定百分比</td></tr>
<tr><td>每日精选</td><td style="text-align:left">ATR 夹逼止盈止损 / 30 日</td><td style="text-align:left">4%~8% 止盈、−2.5%~−12% 止损</td></tr>
<tr><td>弱市反弹</td><td style="text-align:left">2R 止盈（硬顶8%）/ 低点−0.3ATR 止损 / 10 日</td><td style="text-align:left">ATR 规则在反弹上略优（+0.822% vs 现行 +0.787%），可考虑但差异小</td></tr>
</tbody></table>
<div class="good" style="margin-top:12px">
<b>用户要的"每个信号都有止盈止损价"已实现：</b>原先 V3/K7/K6/D1 四条策略的看板数据没有 tpx/slx 字段，
现已按上述现行规则补齐（原始价口径，与建仓价 en 一致），表格"止盈/止损价"列和 K 线图上的止盈止损线都会显示。
脚本 <code>scripts/patch_dynamic_stops.py</code> 已纳入每日流水线，默认用 base 规则（回测最优）；
实验动态规则可加 <code>--rule fibcap</code>（不推荐生产）。
</div>
<div class="sub" style="margin-top:10px">数据：<code>output/动态止盈止损回测.csv</code>、<code>output/动态止盈止损_资金曲线对比.csv</code>、<code>output/动态止盈止损_价格样例.csv</code>。
源码：<code>scripts/dynamic_exit_rules.py</code>、<code>scripts/backtest_dynamic_exits.py</code>、<code>scripts/backtest_dyn_capital.py</code>。</div>
</section>

</main>
<script>
const CURVES=__CURVES__;
function draw(id,base,fib){
  const cv=document.getElementById(id),ctx=cv.getContext('2d');
  const W=cv.clientWidth,H=cv.clientHeight;cv.width=W;cv.height=H;ctx.clearRect(0,0,W,H);
  const all=base.concat(fib);let lo=Math.min.apply(null,all.map(p=>p[1])),hi=Math.max.apply(null,all.map(p=>p[1]));
  if(hi===lo){hi=lo+1}const pad={l:10,r:10,t:10,b:10};
  function line(arr,color){ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=2;arr.forEach((p,i)=>{
    const x=pad.l+(W-pad.l-pad.r)*i/Math.max(1,arr.length-1);
    const y=H-pad.b-(H-pad.t-pad.b)*(p[1]-lo)/(hi-lo);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();}
  line(base,'#d92020');line(fib,'#2563eb');
}
draw('cD2',CURVES.D2_base,CURVES.D2_fibcap);
draw('cDAILY',CURVES.DAILY_base,CURVES.DAILY_fibcap);
</script>
</body></html>"""

    html = (html.replace("__RULE_CARDS__", rule_cards)
            .replace("__ROWS__", "".join(rows))
            .replace("__CAP_ROWS__", "".join(cap_rows))
            .replace("__CURVES__", json.dumps(curves, ensure_ascii=False)))
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("已生成 %s" % OUT)


if __name__ == "__main__":
    main()
