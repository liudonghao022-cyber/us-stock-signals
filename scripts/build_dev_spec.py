# -*- coding: utf-8 -*-
"""生成《美股信号策略·开发拆解规格书》HTML。
内容权威源：选股条件总表.md / 信号字段规范.json / 开发交接说明.html / 各 scripts。
每个策略统一五块：怎么做的 / 公式 / 每条件用到的基础指标 / 需要的基础指标 / 输出什么。
"""
import io, os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "开发拆解规格书.html")

CSS = """
:root{
  --bg:#f5f6f8; --card:#fff; --ink:#1f2430; --sub:#5b6472; --line:#e3e6eb;
  --accent:#2a5bd7; --accent-soft:#eaf0ff; --ok:#1a9e5c; --ok-bg:#e8f8ef;
  --warn:#c8870a; --warn-bg:#fff6e0; --bad:#d63a3a; --bad-bg:#fdecec;
  --code:#f2f4f7; --ml:#7c3aed; --ml-bg:#f3ecff;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  font-size:14px;line-height:1.65}
.wrap{max-width:1200px;margin:0 auto;padding:28px 20px 80px}
header{background:linear-gradient(135deg,#1f3a6e,#2a5bd7);color:#fff;border-radius:14px;
  padding:28px 32px;box-shadow:0 6px 20px rgba(31,58,110,.18)}
header h1{margin:0 0 8px;font-size:25px}
header p{margin:4px 0;opacity:.93;font-size:13px}
.badge{display:inline-block;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3);
  padding:3px 11px;border-radius:20px;font-size:12px;margin:10px 6px 0 0}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;
  padding:22px 26px;margin-top:18px}
h2{font-size:19px;margin:0 0 14px;padding-bottom:10px;border-bottom:2px solid var(--accent-soft)}
h3{font-size:16px;margin:20px 0 8px;color:var(--accent)}
h4{font-size:14px;margin:16px 0 6px;color:#334}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--code);font-weight:600}
td.c,th.c{text-align:center}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-family:Consolas,Monaco,monospace;font-size:12px;color:#b00}
pre{background:#1f2430;color:#dfe6f2;border-radius:9px;padding:14px 16px;overflow:auto;
  font-size:12.5px;line-height:1.55}
pre code{background:none;color:inherit;padding:0}
.tag{display:inline-block;padding:1px 8px;border-radius:12px;font-size:11px;font-weight:600;white-space:nowrap}
.t-ok{background:var(--ok-bg);color:var(--ok)}
.t-warn{background:var(--warn-bg);color:var(--warn)}
.t-bad{background:var(--bad-bg);color:var(--bad)}
.t-blue{background:var(--accent-soft);color:var(--accent)}
.t-ml{background:var(--ml-bg);color:var(--ml)}
.note{background:var(--accent-soft);border-left:4px solid var(--accent);padding:10px 14px;
  border-radius:6px;margin:12px 0;font-size:13px}
.warnbox{background:var(--bad-bg);border-left:4px solid var(--bad);padding:10px 14px;
  border-radius:6px;margin:12px 0;font-size:13px}
.mlbox{background:var(--ml-bg);border-left:4px solid var(--ml);padding:10px 14px;
  border-radius:6px;margin:12px 0;font-size:13px}
.small{font-size:12px;color:var(--sub)}
ul.clean{margin:6px 0;padding-left:20px} ul.clean li{margin:4px 0}
.strat{border:1px solid var(--line);border-left:5px solid var(--accent);border-radius:10px;
  padding:14px 18px;margin:18px 0;background:#fcfcfd}
.strat.ml{border-left-color:var(--ml)}
.strat > h3{margin-top:0;font-size:17px}
.blk{margin:12px 0}
.blk>.lbl{display:inline-block;font-weight:700;color:#fff;background:var(--accent);
  padding:2px 10px;border-radius:6px;font-size:12px;margin-bottom:4px}
.blk.ml>.lbl{background:var(--ml)}
.flow{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:10px 0;font-size:12.5px}
.flow .n{background:var(--accent-soft);color:var(--accent);border:1px solid #cddaff;
  padding:5px 10px;border-radius:7px;font-weight:600}
.flow .n.ml{background:var(--ml-bg);color:var(--ml);border-color:#d9c4ff}
.flow .arrow{color:var(--sub)}
.toc{columns:2;column-gap:32px} .toc a{color:var(--accent);text-decoration:none;font-size:13px}
.toc a:hover{text-decoration:underline}
.metric{font-family:Consolas,Monaco,monospace;background:#eef2f8;padding:1px 5px;border-radius:4px;font-size:12px;color:#1a3f8c}
.foot{text-align:center;color:var(--sub);font-size:12px;margin-top:26px}
.kicker{font-size:12px;letter-spacing:1px;color:var(--accent);font-weight:700;text-transform:uppercase}
"""

def tbl(headers, rows, cls=""):
    h = "".join("<th%s>%s</th>" % ((' class="'+cls+'"') if cls else "", x) for x in headers)
    body = []
    for r in rows:
        body.append("<tr>" + "".join("<td%s>%s</td>" % ((' class="'+cls+'"') if cls else "", c) for c in r) + "</tr>")
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (h, "".join(body))

def blk(label, content, ml=False):
    return '<div class="blk%s"><span class="lbl">%s</span>%s</div>' % (" ml" if ml else "", label, content)

def P(s): return "<p>%s</p>" % s

parts = []
parts.append('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
parts.append('<title>美股信号策略 · 开发拆解规格书</title><style>%s</style></head><body><div class="wrap">' % CSS)

# ============ 头部 ============
parts.append('''<header>
<div class="kicker">Developer Specification · 逐策略拆解</div>
<h1>美股信号策略 · 开发拆解规格书</h1>
<p>把每个策略「怎么做出来 / 公式 / 用到的基础指标 / 需要哪些基础指标 / 输出什么」拆开揉碎，供开发直接实现。</p>
<p><b>口径基准日 2026-12-14</b> · 高胜率组合已剔除机器学习的「每日精选」，只由固定规则策略构成。</p>
<span class="badge">7 独立策略</span><span class="badge">+ 扫荡信号源</span><span class="badge">1 集合策略（combo/R8 同规则）</span>
<span class="badge">权威源：选股条件总表.md</span>
</header>''')

# ============ 目录 ============
parts.append('''<section><h2>目录</h2><div class="toc">
<a href="#global">A · 全局约定与公共基础指标</a>
<a href="#fields">B · 输出字段总表（信号日/建仓日/止盈止损点…）</a>
<a href="#engine">C · 入场/出场引擎（所有策略共用）</a>
<a href="#v3">1 · V3 多头策略</a>
<a href="#k7">2 · K7 箱体突破回踩</a>
<a href="#k6">3 · K6 早晨之星</a>
<a href="#d1">4 · D1 MA60 突破回踩</a>
<a href="#d2">5 · D2 MA60 缠绕突破</a>
<a href="#daily">6 · 每日精选 DAILY（机器学习）</a>
<a href="#rebound">7 · 弱市反弹</a>
<a href="#sweep">8 · 流动性扫荡（独立信号源）</a>
<a href="#combo">9 · 高胜率组合 / R8（集合策略）</a>
<a href="#exits">D · 出场规则一页对照</a>
</div></section>''')

# ============ A 全局约定 + 公共基础指标 ============
parts.append('<section id="global"><h2>A · 全局约定与公共基础指标</h2>')

parts.append('<h3>A.1 符号约定</h3>')
parts.append(tbl(["写法","含义"], [
 ["<code>C / O / H / L / V</code>","当日<b>收盘/开盘/最高/最低/成交量</b>（复权后）"],
 ["<code>prevC</code>","前一交易日收盘 = C[−1]"],
 ["<code>MA5/10/20/60/120/200</code>","收盘价的 N 日简单移动平均（MA120/200 部分策略另算）"],
 ["<code>VMA5</code>","成交量的 5 日均值"],
 ["<code>X[−n]</code>","该指标 n 个交易日之前的值，如 MA20[−5]"],
 ["<code>pct</code>","当日涨跌幅 = C/prevC − 1"],
 ["<code>body</code> / <code>range</code>","实体 C−O / 振幅 H−L"],
 ["<code>上影</code> / <code>下影</code>","H−max(O,C) / min(O,C)−L"],
 ["<code>vr</code>","量比 = 当日成交量 / 5 日均量"],
]))
parts.append('''<div class="note"><b>价格口径（最容易踩的坑）</b>：<code>收盘 = adjclose</code>（复权）；<code>开/高/低 = 原始价 × (adjclose/close)</code>。
成交额 <code>adv20</code> 例外，用<b>未复权</b>价×量才是真实金额。收益一律用复权价算，展示价用原始价。</div>''')

parts.append('<h3>A.2 公共基础指标（先实现这些，7 个策略都靠它们）</h3>')
parts.append(tbl(["指标","公式","用在哪"], [
 ['<span class="metric">MA5/10/20/60</span>',"收盘简单均线 <code>C.rolling(N).mean()</code>","全部策略"],
 ['<span class="metric">MA120/MA200</span>',"收盘简单均线","D1/D2 的 MA60&gt;MA120；反弹与 ML 的市场状态"],
 ['<span class="metric">MACD (DIF/DEA/MCD)</span>',"<code>DIF=EMA12−EMA26</code>；<code>DEA=EMA9(DIF)</code>；<code>MCD=2×(DIF−DEA)</code>；EMA 用 adjust=False","V3 动能、K6 第⑧条、ML 特征"],
 ['<span class="metric">atr20 振幅口径</span>',"<code>mean((H−L)/prevC, 20)</code>","V3 准入 atr20≤4%"],
 ['<span class="metric">atr20 TR 口径</span>',"<code>mean(max(H−L,|H−prevC|,|L−prevC|), 20)</code>","每日精选/反弹的止盈止损、看板 at 字段"],
 ['<span class="metric">adv20</span>',"<code>mean(原始收盘 × 成交量, 20)</code>","流动性门槛 2000 万美元"],
 ['<span class="metric">vr 量比</span>',"<code>成交量 / MA5(成交量)</code>","量能、D2/D1 缩量、反弹放量、扫荡"],
 ['<span class="metric">gain60</span>',"<code>C/C[−60] − 1</code>","过热剔除（V3/D2≤40%）"],
 ['<span class="metric">RSI14</span>',"<code>100 − 100/(1+up/dn)</code>，up/dn 为涨跌额 EMA(α=1/14)","反弹超跌判定、ML 特征0"],
 ['<span class="metric">KDJ (K/D/J)</span>',"<code>RSV=(C−min(L,9))/(max(H,9)−min(L,9))×100</code>；K=RSV.ewm(1/3)；D=K.ewm(1/3)；J=3K−2D","ML 特征1/2/3"],
 ['<span class="metric">布林下轨</span>',"<code>MA20 − 2×std20</code>","反弹「收盘站回下轨」"],
 ['<span class="metric">pos40</span>',"<code>clip((C−min(C,40))/(max(C,40)−min(C,40)),0,1)</code>，缺数据 fillna(1)","红三兵平台顶部判断"],
 ['<span class="metric">顶背离 top_div</span>',"<code>C≥max(C,60) 且 DIF &lt; 0.98×max(DIF,60)</code>","V3 评分扣 5 分"],
]))
parts.append('''<div class="warnbox"><b>两套 ATR 绝对不能混用</b>：振幅口径 <code>(H−L)/前收</code>（V3 准入）与真实波幅 TR 口径 <code>max(H−L,|H−前收|,|L−前收|)</code>（每日精选/反弹止损止盈）是两个东西。跨策略比较 ATR 会全错。</div>''')

parts.append('<h3>A.3 K/E 形态公式（代号字典，条件表里引用）</h3>')
parts.append('<p class="small">四个字母族：<b>T</b>=趋势（能否进池）、<b>M/V</b>=动能量能（仅 V3）、<b>K</b>=K线形态（哪天扣扳机）、<b>E</b>=看跌形态（一票否决）。</p>')
parts.append('<h4>趋势 T1~T4</h4>')
parts.append(tbl(["代号","判定式","谁用"], [
 ['T1 站上双均线',"<code>C &gt; MA20 且 MA20 &gt; MA60</code>","V3、K7 必过"],
 ['T2 均线在上行',"<code>MA20 &gt; MA20[−5] 且 MA60 ≥ MA60[−5]</code>","仅 V3"],
 ['T3 多头排列',"<code>MA5 &gt; MA10 &gt; MA20 &gt; MA60</code>","仅 V3（也是评分项）"],
 ['T4 没离 MA60 太远',"<code>C/MA60 &lt; 1.10</code>","V3、K7 必过"],
]))
parts.append('<h4>动能 M1~M3 + 量能 V1（仅 V3）</h4>')
parts.append(tbl(["代号","判定式"], [
 ['M1 零轴上方金叉',"<code>DIF &gt; DEA 且 DIF &gt; −0.05</code>（0.05 是绝对价格、照抄）"],
 ['M2 红柱放大',"<code>MCD &gt; 0 且 MCD &gt; MCD[−1]</code>"],
 ['M3 快线上翘',"<code>DIF &gt; DIF[−1]</code>"],
 ['V1 量比区间',"<code>1.5×VMA5 &lt; V &lt; 4.0×VMA5</code>（V3 池门槛表里是 5，评分用 4）"],
]))
parts.append('<h4>K 线形态 K1~K5（K6/K7 各成策略，见其章节）</h4>')
parts.append(tbl(["代号","精确规则","用途"], [
 ['K1 大阳线',"<code>pct ≥ max(3%, 1.5×atr20)</code> 且 C&gt;O 且 body/range&gt;0.60","V3 触发+评分保底10"],
 ['K2 看涨吞没',"C&gt;O 且 prevC&lt;O[−1] 且 C&gt;O[−1] 且 O&lt;prevC","V3 触发+评分15"],
 ['K3 红三兵',"连3天 C&gt;O 且 C&gt;prevC；排除 40日横盘顶部（rng40≤10% 且 |drift40|≤0 且 pos40≥0.90）","V3 触发+评分15"],
 ['K4 一阳穿多线',"O&lt;min(MA5,MA10,MA20) 且 C&gt;max(...) 且 body/O&gt;2%","V3 触发+评分10"],
 ['K5 多方炮',"阳[−2]&阴[−1]&阳[0]；C&gt;C[−2]；V[−1]&lt;0.9×VMA5[−1]；V&gt;V[−1]","只加分不触发（评分15）"],
]))
parts.append('<h4>看跌形态 E1~E5（命中任一即剔除，不产生分数）</h4>')
parts.append(tbl(["代号","判定式"], [
 ['E1 高位大阴线',"C&lt;O 且 pct&lt;−3% 且 C&lt;MA5/10/20 且 (prevC&gt;MA5[−1] 或 prevC&gt;MA10[−1])"],
 ['E2 三只乌鸦',"连续3天 C&lt;O 且 C&lt;prevC"],
 ['E3 看跌吞没',"C&lt;O 且 prevC&gt;O[−1] 且 C&lt;O[−1] 且 O&gt;prevC"],
 ['E4 乌云盖顶',"C&lt;O 且 prevC&gt;O[−1] 且 O&gt;prevC 且 C&lt;(O[−1]+prevC)/2"],
 ['E5 长上影',"上影≥2×|body| 且 上影/prevC&gt;3% 且 |body|/range&lt;0.30"],
 ['一字板 yizi',"H==L 且 pct&gt;9% → 剔除"],
 ['停牌 halt',"V≤0 → 剔除"],
 ['过热 overheat',"gain60&gt;40% → 剔除"],
]))
parts.append('</section>')

# ============ B 输出字段总表 ============
parts.append('<section id="fields"><h2>B · 输出字段总表（每条信号要吐出什么）</h2>')
parts.append('''<div class="note">每行 = 一条信号。字段定义权威源 <code>信号字段规范.json</code>（41 目标字段 + 10 补充字段）。
开发产出统一 CSV/JS：<code>dashboard/data/signals*.js</code>，格式 <code>window.__SIGNALS_XXX=[{...},...]</code>。</div>''')
parts.append('<h3>B.1 必填核心字段（41 个目标字段的骨架）</h3>')
parts.append(tbl(["标准字段","中文","类型","来源映射 / 口径","覆盖"], [
 ['symbol','代码','string','<code>c / code</code>（ticker，非内部 symbol）','100%'],
 ['market_id','市场ID','string','<b>公司内部字段，由开发按内部规则填</b>（现有 b 仅交易所 NYSE/Nasdaq）','开发填入'],
 ['name','名称','string','<code>n / name</code>','100%'],
 ['signal_date','<b>信号日</b>','date','<code>d / date</code>','100%'],
 ['entry_date','<b>建仓日</b>','date','<code>e / entry_date</code>，通常 = 信号日+1（停牌会跳）','约100%（DAILY 3条空）'],
 ['entry_price','<b>建仓价</b>','float','<code>en / entry</code>，建仓日开盘','约100%'],
 ['take_profit_price','<b>止盈价格</b>','float','<code>tpx</code> = 由 tpp×建仓价生成（四类口径见 D 章）','按策略口径'],
 ['stop_loss_price','<b>止损价格</b>','float','<code>slx</code> = 由 slp×建仓价生成','按策略口径'],
 ['score','分数','float','<code>s / score</code>；无评分或空值一律填 0（D1 恒0、K6 原空→填0）','100%'],
 ['ret_d0 … ret_d30','0~30日收益%','float×31','<code>r0…r30</code>：建仓后第 h 日收盘相对建仓价收益%','100%'],
 ['signal_name','信号名称','string','<code>p / tp</code>（形态名，如 D2缠绕/早晨之星/红三兵）','100%'],
]))
parts.append('''<div class="warnbox"><b>r0~r30 必须按统一口径补算</b>：<code>r{h} = 复权收盘[j+h] / 复权开盘[j] − 1</code>，j=建仓日。
<b>r0 是建仓日当天收盘</b>，天然包含当天开盘到收盘的涨跌，不是 0。SWEEP 必须按此口径补算，不允许特例。</div>''')

parts.append('<h3>B.2 补充字段（强烈建议必填，集合策略排序依赖）</h3>')
parts.append(tbl(["标准字段","中文","类型","用途 / 来源"], [
 ['source','信号源标识','string','<code>src / stg</code>（D2/K6/DAILY/REBOUND/combo/R8 有；D1/V3/K7 需补）— <b>组合按优先级排序必需</b>'],
 ['market_state','市场状态','enum(strong|weak)','由 signal_date 查 <code>市场状态_spy.csv</code> 的 ok 列（SPY复权收盘&gt;MA200）— <b>R8 强弱市分流必需</b>'],
 ['take_profit_pct','止盈%','float','<code>tpp / tp_pct</code>，便于复算核验'],
 ['stop_loss_pct','止损%','float','<code>slp / sl_pct</code>'],
 ['exit_return','出场收益%','float','<code>ex / exit_ret</code>（净收益 = 出场收益 − 0.3）'],
 ['exit_day','持有天数','int','<code>exd / exit_day</code>'],
 ['exit_way','出场方式','string','<code>exw</code>（止盈/止损/到期/结构止损）'],
 ['exit_date','出场日','date','<code>exdt</code>'],
 ['volume_ratio','量比','float','<code>vr</code>，条件复核'],
 ['close','信号日收盘','float','<code>cl / close</code>，条件复核'],
]))

parts.append('<h3>B.3 看板内部字段（signals*.js 特有，开发产出需保留）</h3>')
parts.append(tbl(["字段","含义","口径陷阱"], [
 ['<code>c / n / b</code>',"代码/名称/板块","c 是 ticker"],
 ['<code>cl / en</code>',"信号日收盘 / 建仓开盘","<b>口径按文件不同</b>（原始/复权混用），见 B.4"],
 ['<code>ex / exd / exw</code>',"出场收益% / 持有交易日 / 出场方式","ex 是<b>毛收益</b>，净收益前端减成本"],
 ['<code>s</code>',"评分","K6=null、D1=0，非统一量表，跨策略比分数无意义"],
 ['<code>tpp / slp</code>',"止盈/止损百分比","动态档每人不同，不能当常数"],
 ['<code>tpx / slx</code>',"止盈/止损绝对价","<b>不要自己拿 en×(1+tpp) 重算</b>"],
 ['<code>p / pa / tp</code>',"触发形态/全部形态/展示形态","p 含「突破回踩」的行属 K7"],
 ['<code>vr / at / dm / g6 / pc</code>',"量比/ATR20%/距MA60%/60日涨幅%/当日涨幅%","at 是 TR 口径"],
 ['<code>ad</code>',"20日均成交额（万美元）","原始价×量，非复权"],
]))
parts.append('<h3>B.4 各文件「展示价」口径对照（最易踩坑）</h3>')
parts.append(tbl(["数据文件","cl 信号日收盘","en 建仓开盘","tpx/slx 基准价"], [
 ['signals.js（V3/K7）','原始价','原始价','原始开盘价×(1+tpp)'],
 ['signals_k6.js','原始价','原始价','原始开盘价'],
 ['signals_d1.js','原始价','原始价','原始开盘价'],
 ['signals_d2.js','<b>复权价</b>','<b>复权价</b>','复权开盘价'],
 ['signals_daily.js','原始价','原始价','<b>复权开盘价</b>（唯一 en 与 tpx 不同口径）'],
 ['signals_rebound.js','<b>复权价</b>','<b>原始价</b>','原始开盘价'],
 ['signals_combo.js','继承来源行','继承来源行','继承来源行'],
]))
parts.append('''<div class="note"><b>开发三条铁律</b>：① 算收益只用 bars 复权价，不要把 en 当基准；② 展示用 en、判止盈止损用 tpx/slx，二者不互推；③ r0 是建仓日当天收盘。</div>''')
parts.append('</section>')

# ============ C 引擎 ============
parts.append('<section id="engine"><h2>C · 入场 / 出场引擎（所有策略共用）</h2>')
parts.append('<h3>C.1 入场引擎 <code>lib/engine.py::rows_from_d</code></h3>')
parts.append('<pre><code>i = 信号日在 bars 的下标 ; j = i + 1\n若 j 越界              → 丢弃 (no_next)\n若 V[j] ≤ 0           → 丢弃 (次日停牌)\n若 O[j]/C[i] − 1 ≥ 3% → 丢弃 (高开不追；每日精选/反弹是 1%)\nentry = O[j]（复权开盘） ; entry_date = date[j]</code></pre>')
parts.append(tbl(["约定","说明"], [
 ['建仓日 = d+1','不是次日收盘、不是当日收盘，全部按次日<b>开盘</b>'],
 ['<code>limit_skip=False</code>','<b>一字板不跳过</b>（现行设置，与旧文档相反，别按 A 股习惯加过滤）'],
 ['高开放弃线','V3/K7/K6/D1/D2/扫荡 ≥3%；每日精选/反弹 ≥1%'],
 ['价格一律复权','收益率用复权价，展示的 cl/en 才用原始价'],
]))
parts.append('<h3>C.2 出场引擎（V3/K7/K6/D1/D2/扫荡共用；精选/反弹参数不同）</h3>')
parts.append('<pre><code>for m in range(j, j + HOLD):          # HOLD=30，反弹=10\n    if L[m] &lt;= sl_px:                   # ① 先判止损\n        px = O[m] if O[m] &lt;= sl_px else sl_px   # 跳空穿越按开盘成交\n        return (px/entry − 1), m−j+1, "止损"\n    if H[m] &gt;= tp_px:                   # ② 再判止盈\n        px = O[m] if O[m] &gt;= tp_px else tp_px\n        return (px/entry − 1), m−j+1, "止盈"\n到期：m = j + HOLD − 1，按 C[m] 收盘卖</code></pre>')
parts.append('''<div class="warnbox"><b>两个必须照抄的细节</b>：① 同日双触<b>先判止损</b>；② 跳空穿越时成交价取<b>开盘价</b>不是止盈止损价。少了这两条，胜率会系统性偏高。</div>''')
parts.append('<h3>C.3 参数总表（唯一真源 <code>lib/profiles.py::PROFILE_V3</code>，别在脚本里写死）</h3>')
parts.append(tbl(["组","参数","当前值","作用"], [
 ['池/价格','min_price / max_price','3 / 1000','股价区间（原始价）'],
 ['池/流动性','min_adv','2e7','20日均成交额下限（美元）'],
 ['池/历史','min_bars','60','最少 bar 数（K7 另需 252）'],
 ['池/波动','atr_max','0.04','atr20（振幅口径）上限'],
 ['池/过热','gain60_max','0.40','60日涨幅上限'],
 ['池/位置','dist_ma60_max','0.10','C/MA60−1 上限（T4）'],
 ['池/冷却','cooldown_days/shock_pct/shock_gap','3 / 8% / 5%','近3日大跌/跳空剔除'],
 ['市场','use_market_ma / require_spy','False / True','2026-12-05 起关闭 MA200 过滤'],
 ['量能','vol_ratio_lo / vol_ratio_hi','1.5 / 5.0','V3 量比区间'],
 ['成交','entry / gap_skip / limit_skip','next_open / 3% / False','次日开盘买 / 高开放弃 / 一字板不跳'],
 ['箱体','break_win/height/drift','40 / 0.12 / 0.10','K7 箱体三件套'],
 ['突破','break_min_pct / k7_max_brk','2% / 3%','突破区间 top×1.02~1.03'],
 ['确认','k7_confirm_pct/min_ma60/max_vr/cool','1% / 4.5% / 2.0 / 5','K7 确认四件套+冷却'],
]))
parts.append('</section>')

def strat_head(anchor, num, title, tags, ml=False):
    taghtml = " ".join('<span class="tag %s">%s</span>' % (c,t) for t,c in tags)
    return '<div class="strat%s" id="%s"><h3>%s · %s %s</h3>' % (" ml" if ml else "", anchor, num, title, taghtml)

def strat_end():
    return '</div>'

# ============ 1 V3 ============
parts.append(strat_head("v3","1","V3 多头策略（路径 A）",[("看板 v3","t-blue"),("纯规则","t-ok"),("6,224条/58.2%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("先过基础门槛与干净排除 → 判趋势 T1~T4 + 动能 M1~M3 + 量能 V1 全部为真 → 命中触发形态 K1/K2/K3/K4 四选一 → 出信号。入选是布尔条件，<b>不看分数</b>。") +
  '<div class="flow"><span class="n">基础门槛</span><span class="arrow">→</span><span class="n">E1~E5排除</span><span class="arrow">→</span><span class="n">T1&T2&T3&T4</span><span class="arrow">→</span><span class="n">M1&M2&M3</span><span class="arrow">→</span><span class="n">V1</span><span class="arrow">→</span><span class="n">K1|K2|K3|K4</span><span class="arrow">→</span><span class="n">次日开盘买</span></div>'))
parts.append(blk("② 条件公式", tbl(["环节","条件"], [
 ['基础门槛',"<code>bar_no≥60</code>；股价3~1000美元；<code>adv20≥2,000万</code>；<code>atr20(振幅)≤4%</code>；<code>gain60≤40%</code>；<code>C/MA60−1≤10%</code>"],
 ['干净排除',"不含 E1~E5；近3日无≥8%大跌或≥5%跳空；非ST/权证/ETN；一字板/停牌剔除"],
 ['市场',"<b>无过滤</b>（2026-12-05 关闭原「等权&amp;SPY 双绿」）"],
 ['趋势',"<code>T1: C&gt;MA20&gt;MA60</code>；<code>T2: MA20&gt;MA20[−5] 且 MA60≥MA60[−5]</code>；<code>T3: MA5&gt;MA10&gt;MA20&gt;MA60</code>；<code>T4: C/MA60&lt;1.10</code>"],
 ['动能',"<code>M1: DIF&gt;DEA 且 DIF&gt;−0.05</code>；<code>M2: MCD&gt;0 且 &gt;MCD[−1]</code>；<code>M3: DIF&gt;DIF[−1]</code>"],
 ['量能',"<code>1.5×VMA5 &lt; V &lt; 5×VMA5</code>"],
 ['触发形态',"K1 大阳线 / K2 看涨吞没 / K3 红三兵 / K4 一阳穿多线 四选一"],
])))
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['基础门槛','<span class="metric">bar_no</span> <span class="metric">C</span> <span class="metric">adv20</span> <span class="metric">atr20(振幅)</span> <span class="metric">gain60</span> <span class="metric">MA60</span>'],
 ['T1~T4','<span class="metric">C</span> <span class="metric">MA5/10/20/60</span>（含 5 日前值）'],
 ['M1~M3','<span class="metric">DIF</span> <span class="metric">DEA</span> <span class="metric">MCD</span>（MACD 族）'],
 ['V1','<span class="metric">V</span> <span class="metric">VMA5</span>'],
 ['K1','<span class="metric">pct</span> <span class="metric">atr20</span> <span class="metric">body</span> <span class="metric">range</span>'],
 ['K2/K3/K4','<span class="metric">O</span> <span class="metric">C</span> <span class="metric">pos40</span> <span class="metric">MA5/10/20</span>'],
 ['E1~E5','<span class="metric">C/O/H/L</span> <span class="metric">MA5/10/20</span> <span class="metric">prevC</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLCV</span> <span class='metric'>复权价</span> <span class='metric'>MA5/10/20/60</span> <span class='metric'>MACD(DIF/DEA/MCD)</span> <span class='metric'>atr20(振幅口径)</span> <span class='metric'>adv20</span> <span class='metric'>VMA5/量比</span> <span class='metric'>gain60</span> <span class='metric'>pos40</span> ")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日 signal_date','条件全部满足的交易日 d'],
 ['建仓日 entry_date','d+1 开盘；高开≥3% 放弃；停牌跳过；一字板不跳'],
 ['建仓价 entry_price','建仓日复权开盘（展示用原始 en）'],
 ['止盈价/止损价','<code>+8% / −15%</code> → tpx=en×1.08、slx=en×0.85（原始开盘口径）'],
 ['到期','持满 30 个交易日收盘卖'],
 ['同日双触','先判止损'],
 ['score','100分制，<b>75~100</b>（中位85）；只用于排序展示，不用于选股'],
 ['路径 r0~r30','建仓后 0~30 日累计收益%'],
 ['source','V3（D1/V3/K7 需在输出时补该字段）'],
])))
parts.append('''<div class="note"><b>100 分怎么拼</b>（<code>lib/indicators.py</code>）：趋势35 = T3(+15)+MA60上行(+10)+贴近MA60(+10)；动能30 = DIF&gt;DEA且DIF&gt;0(+15)+M2(+10)+非顶背离(+5)；形态25 = K2/K3/K5(+15)+K4(+10)+K1保底10；量能10 = vr∈[1.5,3](+10) 或 (3,4](+5)。<b>分数高反而收益差</b>（95以上档净均值−0.540%），分数只做 K7 通道B门槛/排序/展示。</div>''')
parts.append(strat_end())

# ============ 2 K7 ============
parts.append(strat_head("k7","2","K7 箱体突破回踩（路径 B）",[("看板 k7","t-blue"),("纯规则","t-ok"),("1,046条/56.0%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("在 MA5 平滑序列上识别 40 日箱体 → 等收盘突破箱顶 2~3% → 突破后 1~5 日回踩到箱顶附近 → 确认日收阳放量站回 → 出信号。<b>不叠加 V3 的趋势/动能/量能条件</b>，入场布尔是 <code>T1 &amp; T4 &amp; K7</code>。")))
parts.append('<div class="flow"><span class="n">识别箱体40日</span><span class="arrow">→</span><span class="n">突破top×1.02~1.03</span><span class="arrow">→</span><span class="n">回踩1~5日 L≤level×1.015</span><span class="arrow">→</span><span class="n">确认日收阳+1%+vr≤2</span><span class="arrow">→</span><span class="n">通道A或B(≥70分)</span></div>')
parts.append(blk("② 条件公式", tbl(["环节","精确规则"], [
 ['基础门槛',"同 V3，但额外 <code>bar_no≥252</code>（至少一年行情）"],
 ['箱体',"<code>base=MA5(C)</code>，回看40根：<code>top=max(base[-40:])</code>、<code>bot=min</code>、<code>hgt=(top−bot)/bot≤12%</code>；上沿波峰≥2；40根净漂移≤10%"],
 ['通道 A',"满足箱体 + 箱底波谷≥2（<code>L≤bot×1.01</code>）— 真踩箱底，不看分数"],
 ['通道 B',"满足箱体 + <code>L≤top−0.70×(top−bot)</code> 次数≥2 + 至少1次深踩，且 <b>score≥70</b>"],
 ['突破日',"<code>top×1.02 &lt; C ≤ top×1.03</code>（冲太猛不算）"],
 ['回踩到位',"突破后第1~5根，<code>L ≤ level×1.015</code>"],
 ['确认日',"<code>C≥level</code>、收阳、<code>pct≥1%</code>、<code>C≥MA60×1.045</code>、<code>vr≤2.0</code>"],
 ['冷却',"同票 5 个交易日不重复出信号"],
])))
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['箱体','<span class="metric">C</span> <span class="metric">MA5</span> <span class="metric">L</span>（局部极值/波峰波谷）'],
 ['通道A/B','<span class="metric">L</span> <span class="metric">top/bot</span> <span class="metric">score</span>（仅B）'],
 ['突破/回踩/确认','<span class="metric">C</span> <span class="metric">L</span> <span class="metric">O</span> <span class="metric">MA60</span> <span class="metric">vr</span> <span class="metric">pct</span>'],
 ['T1/T4','<span class="metric">C</span> <span class="metric">MA20</span> <span class="metric">MA60</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权)</span> <span class='metric'>MA5/20/60</span> <span class='metric'>V/量比</span> <span class='metric'>score(与V3共用)</span>。箱体逻辑全在 <code>lib/indicators.py</code> L193-278，照抄别改判断口径。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','确认日 d（突破后第1~5根内）'],
 ['建仓日','d+1 开盘；高开≥3% 放弃'],
 ['建仓价','建仓日原始开盘'],
 ['止盈价','+8% → tpx=原始开盘×1.08'],
 ['止损价','<b>结构止损</b> = max(箱体下沿, −15%)（下沿比−15%还低则按−15%兜底）'],
 ['到期','30 个交易日收盘卖'],
 ['score','与 V3 同一套100分，值域<b>20~100</b>（中位70）；<b>仅通道B门槛≥70</b>，K7 命中不给形态分；不排序不截断'],
 ['source','K7'],
])))
parts.append('''<div class="warnbox"><b>最易写错</b>：K7 入场是 <code>T1 &amp; T4 &amp; K7</code>，不是 V3 全套。回踩期多头排列与 MACD 必然被破坏，硬套 V3 条件会一条信号都出不来。算例：HNI 2026-11-25 score=60 照样出信号（走通道A）。</div>''')
parts.append(strat_end())

# ============ 3 K6 ============
parts.append(strat_head("k6","3","K6 早晨之星",[("看板 k6","t-blue"),("纯规则","t-ok"),("658条/56.1%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("三根 K 线底部反转形态（大跌阴线 → 小星线 → 大阳线）。形态主体 10 条全中，影线/低点两条通道二选一。2026-12-06 起放开「低点替代通道」，不再要求 13 条全中。<b>不打分</b>。")))
parts.append(blk("② 条件公式", tbl(["环节","条件（k6_* 参数在 lib/profiles.py）"], [
 ['基础门槛',"<code>bar_no≥60</code>、股价3~1000、成交额≥2000万、gain60≤40%、非停牌/一字/暴跌；<b>不检查</b> E1~E5、ATR上限、距MA60距离；无市场过滤"],
 ['形态主体(全中)',"① T−2 阴线实体≥2%；② T−1 开盘∈T−2收盘±1%；③ T−1开盘≥当日最低；④ T−1最低≤近20日最低×1.05；⑥ T收阳且 <code>C≥T−2收盘+0.667×(T−2开盘−T−2收盘)</code>；⑧ T−1 MCD&lt;0 且 T的MCD&gt;T−1的；⑨ 实体比 T/T−2∈[0.60,1.20]；⑪ T量比≥0.9；⑫⑬ 代码里关闭(=不限)，<b>不要实现</b>"],
 ['标准影线通道',"⑤ T−2与T最低≥T−1最低+0.75×(T−1开盘−T−1最低)；⑦ T−1下影≥2×T−1实体；⑩ T−1下影≥0.70×max(T实体,T−2实体)"],
 ['低点替代通道',"<code>L(T−1)≤L(T−2)×0.98</code> 且 <code>L(T−1)≤L(T)×0.98</code>（星线比左右都低≥2%）→ 此时 ⑤⑦⑩ <b>全豁免</b>"],
])))
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['形态主体','<span class="metric">O/H/L/C 三根</span> <span class="metric">body实体</span> <span class="metric">MCD</span> <span class="metric">vr</span> <span class="metric">近20日最低</span>'],
 ['影线通道','<span class="metric">上影/下影</span> <span class="metric">三根最低价</span>'],
 ['低点替代','<span class="metric">L(T−2)/L(T−1)/L(T)</span>（复权）'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权,三根)</span> <span class='metric'>MACD(MCD)</span> <span class='metric'>量比vr</span> <span class='metric'>20日最低</span>。星线最低价要落盘用于结构止损。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','第 T 根（大阳线那天）'],
 ['建仓日','路径A(647条)：d+1开盘 且高开&lt;3%；路径B(11条)：高开≥3% 则3日内收盘≤d收盘×1.01 当日收盘买'],
 ['建仓价','按成交日价；若买入价已低于止损价则放弃该信号'],
 ['止盈价','+8% → tpx=开盘×1.08'],
 ['止损价','<b>结构止损</b> = max(星线最低价, −15%)'],
 ['到期','30 个交易日收盘卖'],
 ['score','<b>null（不打分、不排序）</b>；输出规范里无评分统一填0'],
 ['触发通道','条件明细注明「标准影线通道 / 低点替代通道」及三根最低价实测'],
])))
parts.append(strat_end())

# ============ 4 D1 ============
parts.append(strat_head("d1","4","D1 MA60 突破回踩",[("看板 d1","t-blue"),("纯规则","t-ok"),("49,562条/58.6%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("近 30 日上穿 MA60 后第一次回踩到 MA60 附近，缩量收阳站回。信号量最大（近5万条）。只用 9 条硬条件 AND 筛选，<b>不看分数、无股价/成交额/ATR门槛</b>。")))
parts.append(blk("② 条件公式", tbl(["环节","条件"], [
 ['基础门槛',"<code>¬excluded</code>、<code>gain60≤40%</code>、非一字非停牌、<code>bar_no≥252</code>、历史≥260根。<b>无股价/成交额/ATR/市值门槛</b>"],
 ['① 上穿',"近30日内出现 <code>C&gt;MA60</code> 且前一日 <code>C≤MA60</code>"],
 ['② 守住',"上穿后每天 <code>C/MA60−1 &gt; −3%</code>（从未深跌破）"],
 ['③ 回踩',"首次回踩 <code>L≤MA60×1.02</code> 且 <code>C≥MA60×0.99</code>"],
 ['④ 缩量',"<code>0.5≤量比≤1.5</code>，且上穿以来至少一天量比&lt;0.8"],
 ['⑤ 形态',"四选一：阳线 / 下影≥1.5×实体 / 大阳线 / 看涨吞没"],
 ['⑥ 位置',"<code>C ≥ 近120日最高×0.80</code>"],
 ['⑦ 干净',"无 E1~E5"],
 ['⑧ 多头',"<code>C &gt; MA60 &gt; MA120</code>"],
 ['冷却/市场',"同票10个交易日；<b>无MA200过滤、无非普通股过滤</b>"],
])))
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['上穿/守住/回踩/多头','<span class="metric">C</span> <span class="metric">L</span> <span class="metric">MA60</span> <span class="metric">MA120</span> <span class="metric">近120日最高</span>'],
 ['缩量','<span class="metric">vr 量比</span>（含历史每日值）'],
 ['形态/干净','<span class="metric">O/C/L</span> <span class="metric">body</span> <span class="metric">E1~E5</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权)</span> <span class='metric'>MA60/MA120</span> <span class='metric'>量比vr</span> <span class='metric'>gain60</span> <span class='metric'>近120日最高</span> <span class='metric'>E1~E5</span>。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','首次回踩确认日 d'],
 ['建仓日','d+1 开盘；高开≥3% 放弃；停牌跳过'],
 ['建仓价','建仓日原始开盘'],
 ['止盈价/止损价','<code>+8% / −15%</code> → tpx=原始开盘×1.08、slx=×0.85'],
 ['到期','30 个交易日收盘卖'],
 ['score','<b>恒为 0</b>（纯硬条件无连续量可加权），输出规范填0'],
 ['source','D1（需补该字段）'],
])))
parts.append('''<div class="note">D1 净胜率 58.6% 但每笔仅 +0.315%、盈亏比0.80，扣0.5%成本年化转负−0.60%——「高胜率≠赚钱」的典型。组合里因分数恒0被 D2 严格压制，只做垫底补位。</div>''')
parts.append(strat_end())

# ============ 5 D2 ============
parts.append(strat_head("d2","5","D2 MA60 缠绕突破",[("看板 d2","t-blue"),("纯规则","t-ok"),("22,061条/59.2%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("股价贴着 MA60 横盘缠绕 ≥7 天 → 最近2日站上 MA60 且不追高 → 多头排列 → 按5项加权打分 → 每天按分数取前5只。<b>唯一一条「分数决定入选」的策略</b>。")))
parts.append('<div class="flow"><span class="n">缠绕≥7天</span><span class="arrow">→</span><span class="n">站上MA60</span><span class="arrow">→</span><span class="n">不追高≤5%</span><span class="arrow">→</span><span class="n">C&gt;MA60&gt;MA120</span><span class="arrow">→</span><span class="n">5项打分</span><span class="arrow">→</span><span class="n">每日取前5</span></div>')
parts.append(blk("② 条件公式", tbl(["环节","条件"], [
 ['基础门槛',"<code>r60≤40%</code>、股价≥5、成交额≥2000万、<code>bar_no≥252</code>、<code>¬excluded</code>、当日涨跌幅&lt;30%、历史≥260根。<b>无ATR上限、无MA200过滤</b>"],
 ['① 缠绕',"近10日中 <code>|C/MA60−1|≤3%</code> 的天数≥7"],
 ['② 站上',"最近2日 <code>C&gt;MA60</code>"],
 ['③ 不追高',"最近2日 <code>C/MA60−1≤5%</code>"],
 ['④ 多头',"<code>C&gt;MA60&gt;MA120</code>"],
 ['排序',"按日期、分数降序，<b>每天最多取5只</b>（日均4.4条）"],
])))
parts.append('<div class="blk"><span class="lbl">评分公式（0~100，脚本 build_d2_ma60_hug.py）</span><pre><code>dev   = C / MA60 − 1\ncnt   = 近10日 |dev| ≤ 3% 的天数\nvr    = 当日成交量 / 5日均量\nslope = MA60 / MA60[−10] − 1\n\nscore = 30 × min(cnt/10, 1)                    # ① 缠绕天数\n      + 25 × max(0, 1 − |dev|/0.03)            # ② 贴线度(3%内圈)\n      + 15 × max(0, 1 − min(vr,2)/2)           # ③ 量能(vr越小越高,≥2归零)\n      + 15 × max(0, 1 − |dev|/0.05)            # ④ 位置(放宽5%再算)\n      + 15 × min(max(slope/0.05, 0), 1)        # ⑤ MA60十日斜率</code></pre></div>')
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['缠绕/站上/不追高','<span class="metric">C</span> <span class="metric">MA60</span>（dev=C/MA60−1）'],
 ['多头','<span class="metric">MA120</span>'],
 ['评分①④⑤','<span class="metric">dev</span> <span class="metric">MA60斜率</span>（dev 用了两次，共40分，权重最大）'],
 ['评分③','<span class="metric">vr 量比</span>（单边，vr≥2归零，vr=0.1也满分）'],
 ['门槛','<span class="metric">gain60</span> <span class="metric">adv20</span> <span class="metric">E1~E5</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权)</span> <span class='metric'>MA60/MA120</span> <span class='metric'>vr量比</span> <span class='metric'>gain60</span> <span class='metric'>adv20</span> <span class='metric'>E1~E5</span>。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','站上 MA60 的确认日 d'],
 ['建仓日','d+1 开盘；高开≥3% 放弃'],
 ['建仓价','建仓日<b>复权</b>开盘（cl/en 均为复权口径）'],
 ['止盈价/止损价','<code>+8% / −15%</code> → tpx=复权开盘×1.08、slx=×0.85'],
 ['到期','30 个交易日收盘卖'],
 ['score','5项加权，值域 <b>23.6~87.8</b>（中位71）——<b>每天按分数取前5</b>，分数低直接消失'],
 ['source','D2'],
])))
parts.append('''<div class="note"><b>组合主力的原因</b>：D2 分数 23~88 而 D1 恒 0，名义同档实际 D2 严格优先，占组合 88.4%。出场变体 TP5/SL−12 胜率能到 65.1% 但年化从 6.07% 掉到 4.60%，已否决。</div>''')
parts.append(strat_end())

# ============ 6 DAILY (ML) ============
parts.append(strat_head("daily","6","每日精选 DAILY（机器学习 · 已从组合剔除）",[("看板 daily","t-blue"),("ML","t-ml"),("27,493条/47.1%","t-warn")], ml=True))
parts.append('''<div class="mlbox"><b>这是 8 个信号源里唯一用机器学习训练的</b>：逻辑回归 + walk-forward 滚动训练，训练集 <code>output/daily_ml.npz</code>（177MB，2,268,123 样本 × 21 特征）。
<b>2026-12-14 起已从高胜率组合/R8 剔除</b>（用户要求组合只用固定规则）；DAILY 作为独立策略保留、可单独查看。</div>''')
parts.append(blk("① 怎么做出来的（含训练）", P("从候选池算 21 特征 → 用历史标签训练逻辑回归 → walk-forward 分4段滚动预测 → 概率降序每天强市取前8/弱市前3 → 六道过滤 → 次日开盘买。", ), ml=True))
parts.append('<div class="flow"><span class="n">候选池</span><span class="arrow">→</span><span class="n ml">21特征+标签</span><span class="arrow">→</span><span class="n ml">逻辑回归walk-forward训练</span><span class="arrow">→</span><span class="n ml">概率打分</span><span class="arrow">→</span><span class="n">6道过滤</span><span class="arrow">→</span><span class="n">强8/弱3</span><span class="arrow">→</span><span class="n">次日开盘买</span></div>')
parts.append(blk("② 条件公式 / 训练参数", tbl(["环节","条件 / 参数"], [
 ['候选池',"<code>股价≥5</code>、<code>adv20≥2000万</code>、<code>atr20(TR)≤5%</code>、<code>bar_no≥120</code>、<code>¬excluded</code>、<code>C&gt;MA60</code>、<code>gain60≤40%</code>、历史≥140根；实时版另要 MACD红柱&gt;0且放大"],
 ['标签 y',"未来30日内 <code>最高价≥建仓价×1.08</code> 且 <code>最低价&gt;建仓价×0.85</code> → 正样本；同时触碰按先止损算负样本"],
 ['模型',"逻辑回归 <code>lr=0.15, l2=1e-4, 400次迭代</code>，类别加权(正0.5/pos、负0.5/(1−pos))，训练集 z-score 标准化并 <code>clip(±6)</code>"],
 ['walk-forward',"4段滚动：训练2005-2009→预测2010-2013→训练2005-2013→预测2014-2017→…→2022-2026（每段只用之前数据，全样本外）"],
 ['采样口径',"候选日之后须还有≥31根bar(<code>j+30&lt;len</code>)；次日高开≥1%的样本<b>不入库</b>（与实盘一致）"],
 ['六道过滤',"① MACD红柱走弱剔除(<code>X[:,-1]&lt;0.5</code>)；② 十字星/小实体/跳空≥0.5%剔除；③ 近5日涨&gt;15% 或 C/MA60−1&gt;25%剔除；④ <b>量比&gt;1.1</b>(放量确认)；⑤ 同股冷却6日；⑥ 强市≤8/弱市≤3；⑦ 实时只看最近40交易日"],
 ['自动糙度','候选日之后须还有≥31根bar(<code>j+30&lt;len</code>)；次日高开≥1%的样本<b>不入库</b>（与实盘一致）'],
]), ml=True))
parts.append('<div class="blk ml"><span class="lbl">21 个特征（列序即 daily_ml.npz 的 X 列序，不可调换）</span><table><thead><tr><th>#</th><th>特征</th><th>公式</th></tr></thead><tbody>' + "".join(
 '<tr><td class="c">%s</td><td>%s</td><td>%s</td></tr>' % r for r in [
 ('0','RSI14','diff=C.diff()；up=diff.clip(lower=0).ewm(1/14)；dn=(−diff.clip(upper=0)).ewm(1/14)；100−100/(1+up/dn)'),
 ('1','K','RSV=(C−min(L,9))/(max(H,9)−min(L,9))×100；K=RSV.ewm(1/3)'),
 ('2','D','D=K.ewm(1/3)'),('3','J','3K−2D'),
 ('4','DIF%','DIF/C×100（除价格做量纲归一）'),('5','MCD%','MCD/C×100'),
 ('6','距MA20','C/MA20−1'),('7','距MA60','C/MA60−1'),('8','均线乖离','MA20/MA60−1'),
 ('9','ATR20','振幅口径 mean((H−L)/前收)，非TR'),('10','量比vr','V/MA5(V)'),
 ('11','成交额','log10(max(adv20,1))'),('12','20日涨幅','C/C[−20]−1'),('13','60日涨幅','C/C[−60]−1'),
 ('14','20日位置','(C−min(L,20))/(max(H,20)−min(L,20))'),('15','距60日高','C/max(H,60)−1'),
 ('16','股价量纲','log10(max(C,0.01))'),('17','市场状态','市场状态.csv 的 ok 列 → 1.0/0.0'),
 ('18','底背离','C≤min(C,20)×1.001 且 DIF&gt;DIF[−20] 且 DIF&lt;0 → 1.0'),
 ('19','距MA10','C/MA10−1'),('20','红柱放大','MCD&gt;0 且 MCD≥MCD[−1] → 1.0（同时当形态过滤器用）'),
 ]) + '</tbody></table></div>')
parts.append(blk("③ 每个条件/特征用到的基础指标", tbl(["环节","依赖的基础指标"], [
 ['候选池','<span class="metric">C</span> <span class="metric">adv20</span> <span class="metric">atr20(TR)</span> <span class="metric">MA60</span> <span class="metric">gain60</span> <span class="metric">MACD红柱</span>'],
 ['特征0~3','<span class="metric">RSI14</span> <span class="metric">KDJ</span>（需 H/L/C 9日）'],
 ['特征4~5,18,20','<span class="metric">DIF/DEA/MCD</span>'],
 ['特征6~9,19','<span class="metric">MA10/20/60</span> <span class="metric">atr20</span>'],
 ['特征10~17','<span class="metric">vr</span> <span class="metric">adv20</span> <span class="metric">H/L/C</span> <span class="metric">市场状态(等权)</span>'],
 ['训练','<code>output/daily_ml.npz</code> + <code>output/daily_ml_candle.npz</code>（形态过滤）'],
]), ml=True))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLCV(复权)</span> <span class='metric'>MA10/20/60</span> <span class='metric'>MACD</span> <span class='metric'>RSI14</span> <span class='metric'>KDJ</span> <span class='metric'>ATR(TR口径)</span> <span class='metric'>adv20</span> <span class='metric'>vr</span> <span class='metric'>市场状态(等权指数)</span> + <b>训练集 npz（从本地 bars 生成，不依赖外部模型）</b>。", ), ml=True))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','候选日 d（模型概率排序 + 过滤后入选）'],
 ['建仓日','按 SPY 交易日历下一交易日开盘；<b>高开≥1% 放弃</b>（比其它策略3%更严）'],
 ['建仓价','建仓日开盘；tpx 基准用<b>复权开盘</b>（唯一 en 与 tpx 不同口径的文件）'],
 ['止盈价','<b>ATR 动态</b> <code>tp_pct = min(max(4×ATR, 4%), 8%)</code>，夹在4~8%，8%硬顶，中位8.00%'],
 ['止损价','<b>ATR 动态</b> <code>sl_pct = −min(max(2×ATR, 2.5%), 12%)</code>，夹在−2.5%~−12%，中位−7.72%'],
 ['到期','30 个交易日收盘卖'],
 ['score','模型概率×100，值域<b>22~92</b>（中位~60）；强市取前8/弱市取前3。<b>⚠ 与收益相关系数−0.0094，无预测力，别当强度指标</b>'],
 ['source','DAILY'],
]), ml=True))
parts.append('''<div class="warnbox"><b>ML 特有坑</b>：① 系数不落盘——每次现场 fit()，<code>w/b/mu/sd</code> 不存盘，要上线实时打分必须先把它们存成 npz；② 分数高低基本不预示赚多赚少（相关性−0.0094），只是挑 N 只的手段；③ ATR 是 TR 口径，与 V3 准入的振幅口径不同。</div>''')
parts.append(strat_end())

# ============ 7 弱市反弹 ============
parts.append(strat_head("rebound","7","弱市反弹（独立策略）",[("看板 rebound","t-blue"),("纯规则","t-ok"),("922条/51.5%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("市场弱 + 个股超跌 + 当日收阳止跌形态 + 放量/缩量反弹 → 打分取前8只。持有只有 <b>10 天</b>。判定分三层：市场层/个股层/入场层。")))
parts.append(blk("② 条件公式", tbl(["层","条件"], [
 ['市场层',"弱势 = <code>等权指数&lt;MA200 或 SPY&lt;MA200</code>（任一为弱）"],
 ['入场层',"等权当日跌幅 <code>&gt; −1%</code>（不在崩盘日接飞刀）"],
 ['个股门槛',"<code>股价≥5</code>、<code>adv20≥2000万</code>、<code>bar_no≥120</code>、<code>¬excluded</code>、历史≥140根；<code>C/MA200−1≤−20%</code>（2026-12-13由−15%收紧）；近20日 <code>r20≤−12%</code> 或 <code>RSI14≤30</code>；当日跌幅≤−8%；<code>atr20(TR)≤6%</code>"],
 ['形态',"当日收阳，且三选一：下影≥0.4×振幅 / 看涨吞没 / 收盘站回布林下轨"],
 ['量能',"<code>量比≥1.2</code> 或 前一日量比≤0.6"],
 ['打分',"<code>0.5×下影比 + 0.3×min(vr,3)/3 + 0.2×min(−r20/0.3,1)</code>，按日期降序每天取前8"],
])))
parts.append('<pre><code>lower_sh = (min(O,C) − L) / (H − L)\nscore = 0.5 × lower_sh + 0.3 × min(vr,3)/3 + 0.2 × min(−r20/0.30, 1)\n# s 落库时 ×100，实测值域 11~80</code></pre>')
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['市场层/入场层','<span class="metric">等权指数</span> <span class="metric">SPY</span> <span class="metric">MA200</span>（市场状态.csv 与 市场状态_spy.csv）'],
 ['个股门槛','<span class="metric">C</span> <span class="metric">MA200</span> <span class="metric">r20</span> <span class="metric">RSI14</span> <span class="metric">atr20(TR)</span> <span class="metric">adv20</span>'],
 ['形态','<span class="metric">O/C/H/L</span> <span class="metric">布林下轨(MA20−2×std20)</span>'],
 ['量能/打分','<span class="metric">vr 量比</span> <span class="metric">r20</span> <span class="metric">下影比</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权)</span> <span class='metric'>MA20/200</span> <span class='metric'>RSI14</span> <span class='metric'>布林下轨</span> <span class='metric'>atr20(TR)</span> <span class='metric'>vr</span> <span class='metric'>r20</span> <span class='metric'>市场状态(等权+SPY两份)</span>。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','收阳止跌确认日 d'],
 ['建仓日','d+1 开盘；<b>高开≥1% 放弃</b>'],
 ['建仓价','建仓日<b>原始</b>开盘（cl 复权、en 原始，同一行两口径）'],
 ['止盈价','<b>2R</b>（赚的风险是亏的2倍），<b>硬顶 +8%</b>，中位 +7.54%'],
 ['止损价','<code>信号日最低 − 0.3×ATR(TR)</code>，且至少留3%空间 <code>min(止损价, 买入价×0.97)</code>，中位−3.77%'],
 ['到期','<b>10 个交易日</b>（不是30日）收盘卖'],
 ['score','下影/量能/跌幅加权×100，值域<b>11~80</b>，每天取前8（无预测力，只用于超量截断）'],
 ['source','REBOUND'],
])))
parts.append(strat_end())

# ============ 8 SWEEP ============
parts.append(strat_head("sweep","8","流动性扫荡（独立信号源 · 只作组合强市替补）",[("无独立下拉","t-warn"),("纯规则","t-ok"),("15,227条/62.1%","t-ok")]))
parts.append(blk("① 怎么做出来的", P("机构在前低止损单聚集处假突破扫荡取流动性、扫完收回即反转。日线代理：刺破前20日最低 → 当日收回 → 长下影放量收阳。<b>2026-12-13 新增，作为强市第2位替补并入组合，不设独立下拉。</b>")))
parts.append(blk("② 条件公式", tbl(["环节","条件"], [
 ['流动性池',"前 <code>N=20</code> 日最低价 = 下方卖方流动性"],
 ['扫荡',"当日最低 <code>L &lt; 流动性池</code>（刺破触发止损）"],
 ['收复',"当日收盘 <code>C &gt; 流动性池</code>（假破非有效跌破）"],
 ['影线',"下影/振幅 <code>≥ 0.4</code>"],
 ['收阳',"<code>C &gt; O</code>"],
 ['量能',"<code>vr ≥ 1.2</code>（放量=止损单真被触发）"],
 ['准入',"股价≥5、<code>adv20≥2000万</code>、<code>bar_no≥120</code>、<code>¬excluded</code>、历史≥140根、当日跌幅&gt;−8%"],
])))
parts.append(blk("③ 每个条件用到的基础指标", tbl(["条件","依赖的基础指标"], [
 ['池/扫荡/收复','<span class="metric">L</span> <span class="metric">C</span> <span class="metric">前20日最低</span>'],
 ['影线','<span class="metric">下影</span> <span class="metric">振幅(H−L)</span>'],
 ['量能/准入','<span class="metric">vr</span> <span class="metric">adv20</span> <span class="metric">gain60</span>'],
])))
parts.append(blk("④ 需要的基础指标汇总", P("<span class='metric'>OHLC(复权)</span> <span class='metric'>前20日最低</span> <span class='metric'>vr</span> <span class='metric'>adv20</span>。")))
parts.append(blk("⑤ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日','扫荡收复确认日 d'],
 ['建仓日','d+1 开盘；高开≥1% 放弃'],
 ['建仓价','建仓日开盘'],
 ['止盈价/止损价','<code>+8% / −15%</code>（固定档，与V3/D1/D2同）'],
 ['到期','30 个交易日收盘卖'],
 ['score','扫荡强度分（组合强市替补排序用）'],
 ['source','SWEEP'],
 ['路径 r0~r30','<b>必须按统一口径补算</b>（SWEEP 的 npz 路径含缺失，不允许特例）'],
])))
parts.append('''<div class="note">定稿取档 A（N20/下影0.4/量比1.2）。<b>不能用紧结构止损</b>（2R/10日档胜率崩到44.88%）。分年净均值在 2008/2015/2018/2020/2022 五个熊市年为负——逆势反转策略固有软肋。</div>''')
parts.append(strat_end())

# ============ 9 COMBO ============
parts.append('<div class="strat" id="combo"><h3>9 · 高胜率组合 / R8（集合策略 · 1 个） <span class="tag t-ok">生产在用</span> <span class="tag t-blue">15,558条/59.00%</span></h3>')
parts.append('''<div class="note"><b>combo 与 R8 是同一套规则的两个产物</b>（仅 D2 数据源口径略异，约33条选了不同代码），按用户结论<b>合并为 1 个集合策略</b>。<b>2026-12-14 起剔除机器学习的每日精选 DAILY</b>，只由固定规则策略构成。组合<b>不产生新信号</b>，只是把各来源当天信号按优先级排队取前3只，<b>不改任何来源的止盈止损</b>。</div>''')
parts.append(blk("① 怎么做出来的", P("判市场状态(SPY收盘 vs MA200) → 按状态选优先级表 → 把当天所有来源信号按档位排序 → 同档内按分数降序、分数相同按建仓价降序 → 取前3只。弱市不停手，只换来源。")))
parts.append('<div class="flow"><span class="n">判SPY状态</span><span class="arrow">→</span><span class="n">强市表/弱市表</span><span class="arrow">→</span><span class="n">来源信号按档位排序</span><span class="arrow">→</span><span class="n">同档按score↓、en↓</span><span class="arrow">→</span><span class="n">取前3</span></div>')
parts.append('<div class="blk"><span class="lbl">优先级表（PRIO_R8，脚本 build_combo_dashboard.py）</span><pre><code>PRIO = {\n  "strong": {"D2":0, "SWEEP":1, "K6":2, "V3":3, "K7":4, "D1":5},\n  "weak":   {"REBOUND":0, "D2":1, "K6":2, "V3":3, "D1":4},\n}\nTOP_N = 3\n\nbyday[d].append((TIER.get(st,999), -(s or 0), -(en or 0), st, r))\npicked = sorted(byday[d], key=lambda x:(x[0],x[1],x[2]))[:TOP_N]</code></pre></div>')
parts.append(blk("② 关键规则", tbl(["规则","说明"], [
 ['市场状态',"SPY收盘 &gt; MA200 = 强市，否则弱市（读 <code>市场状态_spy.csv</code> 的 ok 列）；状态只换排序、不是开仓闸门"],
 ['强市优先级',"D2 → 扫荡(第2替补) → K6 → V3 → K7 → D1(垫底)"],
 ['弱市优先级',"反弹 → D2 → K6 → V3 → D1(垫底)（无扫荡/K7/DAILY）"],
 ['同档排序',"score 降序；分数相同按<b>建仓价 en 降序</b>（买贵的优先，用户指定口径）"],
 ['s 缺失按0',"K6 的 s=null → 0；D1 恒0"],
 ['取不满N',"当天不足3只就取几只，不跨日补"],
 ['剔除DAILY',"2026-12-14 起 DAILY 不在任何档位表中"],
])))
parts.append(blk("③ 用到的基础指标 / 依赖", P("市场状态（<span class='metric'>SPY MA200</span>）、各来源信号的 <span class='metric'>source</span> / <span class='metric'>score</span> / <span class='metric'>entry_price</span>。组合层本身不重复算技术指标，全部继承来源行。")))
parts.append(blk("④ 输出什么", tbl(["输出项","值 / 规则"], [
 ['信号日/建仓日/建仓价','继承被选中的来源信号（来源怎么定就怎么来）'],
 ['止盈价/止损价','<b>完全按来源策略自己的档位</b>，组合一个点都不改（见 D 章）'],
 ['source / stg','标明来源策略（D2/K6/V3/K7/D1/SWEEP/REBOUND）'],
 ['market_state','strong/weak（组合按此分流）'],
 ['score','继承来源的 s'],
 ['组合总量','15,558 条 / 净胜率 59.00% / 净均值 +0.6546% / 覆盖率 96.18%'],
 ['来源占比','D2 88.4% / D1 3.8% / 反弹 3.5% / 扫荡 2.2% / V3 1.7% / K6 0.4% / K7 0.1%'],
])))
parts.append('''<div class="warnbox"><b>旧固定优先级</code>--prio old</code> 已被 DAILY 剔除后不再是默认</b>：<code>D2=D1→K6→V3→K7→DAILY→反弹</code> 仅作对照开关保留。旧口径组合 15,648/59.05% 是含 DAILY 的历史值。</div>''')
parts.append('</div>')

# ============ D 出场对照 ============
parts.append('<section id="exits"><h2>D · 出场规则一页对照</h2>')
parts.append(tbl(["策略","止盈","止损","到期","同日双触"], [
 ['V3','+8%','−15%','30日','止损'],
 ['K7','+8%','箱体下沿（不低于−15%）','30日','止损'],
 ['K6','+8%','星线最低价（不低于−15%）','30日','止损'],
 ['D1','+8%','−15%','30日','止损'],
 ['D2','+8%','−15%','30日','止损'],
 ['每日精选','4%~8%，中位8%','−2.5%~−12%，中位−7.72%','30日','止损'],
 ['弱市反弹','2R，硬顶+8%','信号日低点−0.3ATR（至少留3%）','<b>10日</b>','止损'],
 ['流动性扫荡','+8%','−15%','30日','止损'],
 ['Combo/R8','按来源（不改）','按来源（不改）','按来源','止损'],
]))
parts.append('''<div class="note"><b>四类出场口径</b>：①固定百分比 D1/D2/V3/SWEEP = +8%/−15%/30日；②形态结构止损 K6/K7 = +8%/星线低点或回踩结构位（与−15%取更紧）；③ML动态 DAILY = 4×ATR 止盈(上限8%)/2×ATR 止损；④反弹 REBOUND = 2R 止盈(上限8%)/低点−0.3ATR 止损(至少3%)。<b>输出层统一</b>：每条信号都给出止盈价/止损价及其百分比，价格按各自口径×建仓价生成，不因策略不同而改变字段结构。</div>''')
parts.append('''<div class="warnbox"><b>胜率是被出场规则造出来的</b>：同一批 D2 信号，止盈从+8%压到+5%、止损从−15%收到−12%，净胜率从59.4%抬到65.1%，但年化从6.07%掉到4.60%。所以7策略一律保住各自原始档位，谁都不许为胜率好看去动止盈。动态止盈止损（89,886条回测）结论：<b>没有一个动态规则全面跑赢现行 +8%/−15%</b>。</div>''')
parts.append('</section>')

# ============ 页脚 ============
parts.append('''<div class="foot">
<p>权威源：<code>选股条件总表.md</code>（1215行）· <code>信号字段规范.json</code> · <code>开发交接说明.html</code> · 各 <code>scripts/*.py</code></p>
<p>口径基准 2026-12-14 · 高胜率组合已剔除 ML 每日精选 · 复现：<code>python scripts/update_daily.py --full</code></p>
<p>⚠ 数据文件（data/、dashboard/data/、output/*.csv|npz）不在 git 仓库，需先跑 fetch_daily.py 抓行情、build_ml_dataset.py 建训练集。</p>
</div>''')

parts.append('</div></body></html>')

html = "\n".join(parts)
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print("已生成:", OUT)
print("字符数:", len(html))
