# -*- coding: utf-8 -*-
"""生成《指标登记册》HTML —— 每个指标:登记名称/定义/计算公式/生效参数/归属。

权威源: lib/indicators.py(指标与形态引擎) / lib/profiles.py(PROFILE_V3 生产档)
        lib/hot_filter.py / scripts/build_candle_feat.py / scripts/build_ml_dataset.py
        选股条件总表.md / 信号字段规范.json / 各策略脚本
阈值以【生产代码 V3 档实测值】为准;与旧文档不符的,在末尾"口径差异"章节单列。
"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "指标登记册.html")

CSS = """
:root{
  --bg:#f5f6f8;--card:#fff;--ink:#1f2430;--sub:#5b6472;--line:#e3e6eb;
  --accent:#2a5bd7;--accent-soft:#eaf0ff;--ok:#1a9e5c;--ok-bg:#e8f8ef;
  --warn:#c8870a;--warn-bg:#fff6e0;--bad:#d63a3a;--bad-bg:#fdecec;
  --code:#f2f4f7;--ml:#7c3aed;--ml-bg:#f3ecff;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  font-size:14px;line-height:1.65}
.wrap{max-width:1280px;margin:0 auto;padding:28px 20px 80px}
header{background:linear-gradient(135deg,#1f3a6e,#2a5bd7);color:#fff;border-radius:14px;
  padding:28px 32px}
header h1{margin:0 0 8px;font-size:25px}
header p{margin:4px 0;opacity:.93;font-size:13px}
.badge{display:inline-block;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3);
  padding:3px 11px;border-radius:20px;font-size:12px;margin:10px 6px 0 0}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;
  padding:22px 26px;margin-top:18px}
h2{font-size:19px;margin:0 0 6px;padding-bottom:10px;border-bottom:2px solid var(--accent-soft)}
h3{font-size:16px;margin:20px 0 8px;color:var(--accent)}
.desc{color:var(--sub);font-size:13px;margin:6px 0 12px}
table{border-collapse:collapse;width:100%;font-size:12.5px;margin:10px 0}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--code);font-weight:600;white-space:nowrap}
tr:nth-child(even) td{background:#fafbfc}
td.nm{white-space:nowrap;font-weight:600;color:#1a3f8c}
td.nm .en{display:block;font-weight:400;font-size:11px;color:var(--sub);margin-top:2px}
td.cd{white-space:nowrap}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-family:Consolas,Monaco,monospace;
  font-size:11.5px;color:#b00;white-space:normal;word-break:break-word}
.tag{display:inline-block;padding:1px 8px;border-radius:12px;font-size:11px;font-weight:600;white-space:nowrap}
.t-blue{background:var(--accent-soft);color:var(--accent)}
.t-ok{background:var(--ok-bg);color:var(--ok)}
.t-warn{background:var(--warn-bg);color:var(--warn)}
.t-bad{background:var(--bad-bg);color:var(--bad)}
.t-ml{background:var(--ml-bg);color:var(--ml)}
.note{background:var(--accent-soft);border-left:4px solid var(--accent);padding:10px 14px;
  border-radius:6px;margin:12px 0;font-size:13px}
.warnbox{background:var(--bad-bg);border-left:4px solid var(--bad);padding:10px 14px;
  border-radius:6px;margin:12px 0;font-size:13px}
pre{background:#1f2430;color:#dfe6f2;border-radius:9px;padding:14px 16px;overflow:auto;
  font-size:12.5px;line-height:1.55;font-family:Consolas,Monaco,monospace}
.toc a{color:var(--accent);text-decoration:none;font-size:13px;margin-right:18px}
.toc a:hover{text-decoration:underline}
.req th{width:120px;background:var(--accent-soft);color:var(--accent);white-space:nowrap}
.req td{line-height:1.75}
.req td b{color:#1a3f8c}
.foot{text-align:center;color:var(--sub);font-size:12px;margin-top:26px}
"""

HEADERS = ["登记名称", "代号 / 字段", "定义（是什么）", "计算公式（怎么算）", "V3 生产档参数", "归属 / 用途"]

# 中英对照：登记名称 -> 英文名称
NAME_EN = {
    "复权收盘价": "Adjusted close",
    "复权开高低": "Adjusted open / high / low",
    "原始收盘价": "Raw close",
    "成交量": "Volume",
    "简单移动均线": "Simple moving average",
    "120 日均线": "120-day moving average",
    "量能均线": "Volume moving average",
    "MACD 快线": "MACD fast line (DIF)",
    "MACD 慢线": "MACD slow line (DEA)",
    "MACD 能量柱": "MACD histogram (MCD)",
    "当日涨跌幅": "Daily return",
    "振幅": "Daily range",
    "K线实体": "Candlestick body",
    "实体占比": "Body-to-price ratio",
    "量比": "Volume ratio",
    "ATR20（振幅口径）": "20-day ATR (range-based)",
    "20 日日均成交额": "20-day average turnover",
    "跳空幅度": "Gap size",
    "60 日涨幅": "60-day return",
    "40 日位置": "40-day position",
    "顶背离": "Top divergence",
    "T1 站上双均线": "T1 above dual MAs",
    "T2 均线向上": "T2 rising MAs",
    "T3 多头排列": "T3 bullish MA alignment",
    "T4 距 MA60 不过热": "T4 not overheated from MA60",
    "M1 零轴上方金叉": "M1 golden cross above zero",
    "M2 红柱放大": "M2 expanding histogram",
    "M3 快线上翘": "M3 rising fast line",
    "V1 量比在区间": "V1 volume ratio in band",
    "K1 大阳线": "K1 big bullish candle",
    "K2 看涨吞没": "K2 bullish engulfing",
    "K3 红三兵": "K3 three white soldiers",
    "K4 一阳穿多线": "K4 one candle piercing MAs",
    "K5 多方炮": "K5 bullish cannon",
    "K6 早晨之星": "K6 morning star",
    "K7 突破回踩": "K7 breakout and retest",
    "V3 触发形态": "V3 trigger pattern",
    "E1 高位大阴线": "E1 bearish candle at high",
    "E2 三只乌鸦": "E2 three black crows",
    "E3 看跌吞没": "E3 bearish engulfing",
    "E4 乌云盖顶": "E4 dark cloud cover",
    "E5 长上影": "E5 long upper shadow",
    "看跌排除总闸": "Bearish exclusion gate",
    "一字涨停": "One-word limit-up",
    "停牌": "Trading halt",
    "60日过热": "60-day overheat",
    "近期异动": "Recent shock",
    "趋势分": "Trend score",
    "动能分": "Momentum score",
    "形态分": "Pattern score",
    "量能分": "Volume score",
    "综合评分": "Composite score",
    "D2 缠绕分": "D2 hug score",
    "反弹分": "Rebound score",
    "扫荡分": "Sweep score",
    "模型概率": "Model probability",
    "近5日涨幅": "5-day return",
    "距 MA60 偏离": "Distance from MA60",
    "十字星过滤": "Doji filter",
    "跳空过滤": "Gap filter",
    "放量确认": "Volume confirmation",
    "MACD 柱走弱": "Weakening MACD histogram",
    "ML 特征集": "ML feature set",
    "V3 精选形态": "V3 select shape",
    "K7 突破回踩": "K7 breakout and retest",
    "K6 早晨之星": "K6 morning star",
    "D1 MA60回踩": "D1 MA60 pullback",
    "D2 MA60缠绕": "D2 MA60 hug",
    "每日精选（ML）": "Daily pick (ML)",
    "弱市反弹": "Weak-market rebound",
    "流动性扫荡": "Liquidity sweep",
    "高胜率组合": "High-win-rate combo",
}


def tag(text, kind="blue"):
    return '<span class="tag t-%s">%s</span>' % (kind, text)


def name_cell(name):
    en = NAME_EN.get(name)
    if en:
        return "%s<span class='en'>%s</span>" % (name, en)
    return name


def tbl(rows, cls=""):
    h = "".join("<th>%s</th>" % x for x in HEADERS)
    body = []
    for r in rows:
        name, code, defin, formula, param, use = r
        body.append(
            "<tr><td class='nm'>%s</td><td class='cd'><code>%s</code></td>"
            "<td>%s</td><td><code>%s</code></td><td>%s</td><td>%s</td></tr>"
            % (name_cell(name), code, defin, formula, param, use)
        )
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (h, "".join(body))


SECTIONS = []

# ---------- 一、基础行情指标 ----------
SECTIONS.append(("base", "一、基础行情指标（连续值）",
    "由行情直接计算的底层数值,是所有条件与组合的原料。价格一律用复权口径;成交额用未复权价×量才是真实金额。",
    [
    ("复权收盘价", "C", "信号与因子计算的主价格", "adjclose（复权收盘）", "—", "所有指标基底"),
    ("复权开高低", "O / H / L", "复权后的开、高、低三价", "原始价 × (adjclose / close)", "—", "形态判定"),
    ("原始收盘价", "raw", "未复权收盘,只用于成交额", "close（未复权）", "—", "adv20 专用"),
    ("成交量", "V", "当日成交量,停牌记 0", "volume", "—", "量能指标基底"),
    ("简单移动均线", "MA5 / MA10 / MA20 / MA60", "收盘价的 N 日算术平均", "C.rolling(n).mean(), n∈{5,10,20,60}", "—", "趋势 / 形态 / 打分"),
    ("120 日均线", "MA120", "收盘价 120 日均线", "C.rolling(120).mean()", "—", "仅 D1 用（引擎未算）"),
    ("量能均线", "VMA5", "成交量 5 日均值", "V.rolling(5).mean()", "—", "量比基底"),
    ("MACD 快线", "DIF", "12 日与 26 日指数均线之差", "EMA12(C) − EMA26(C)", "span 12/26", "动能 T/M"),
    ("MACD 慢线", "DEA", "对快线再做 9 日指数平均", "EMA9(DIF)", "span 9", "动能 M1"),
    ("MACD 能量柱", "MCD", "快慢线之差的两倍,红正绿负", "2 × (DIF − DEA)", "—", "动能 / K6"),
    ("当日涨跌幅", "pct", "相对前收的当日涨跌", "C / C.shift(1) − 1", "—", "形态 / 打分"),
    ("振幅", "range", "当日最高减最低", "H − L", "—", "实体占比 / 形态"),
    ("K线实体", "body", "收减开,正为阳负为阴", "C − O", "—", "形态判定"),
    ("实体占比", "body_pct", "实体相对开盘价的幅度", "body / O", "—", "K4 穿线"),
    ("量比", "vr", "当日量相对 5 日均量的倍数", "V / VMA5", "—", "量能 V1 / 打分"),
    ("ATR20（振幅口径）", "atr20", "20 日平均日内振幅比例", "((H − L) / 前收).rolling(20).mean()", "准入 ≤4%", "准入 / K1 / 止损"),
    ("20 日日均成交额", "adv20", "20 日平均成交金额（美元）", "(raw × V).rolling(20).mean()", "准入 ≥2000 万", "流动性准入"),
    ("跳空幅度", "gap", "开盘相对前收的偏离绝对值", "abs(O / 前收 − 1)", "异动 ≥5%", "事件冷却"),
    ("60 日涨幅", "gain60", "相对 60 日前收盘的涨幅", "C / C.shift(60) − 1", "准入 ≤40%", "过热判定"),
    ("40 日位置", "pos40", "收盘在近 40 日高低区间中的位置 0~1", "(C − min40) / (max40 − min40)，clip(0,1)", "—", "K3 平台顶排除"),
    ("顶背离", "top_div", "价创新高但快线未同步创新高", "C ≥ C.rolling(60).max() 且 DIF < DIF.rolling(60).max()×0.98", "0.98", "动能打分（扣分）"),
]))

# ---------- 二、布尔条件族 ----------
SECTIONS.append(("bool", "二、布尔条件指标（真 / 假）",
    "四个字母族各管一件事:T=趋势(进池资格)、M/V=动能与量能、K=看涨形态(扣扳机)、E=看跌形态(一票否决)。"
    "K5/K6 命中不触发 V3;K6/K7 各自独立成策略。",
    [
    ("T1 站上双均线", "T1", "收盘在 MA20 上且 MA20 在 MA60 上", "C > MA20 且 MA20 > MA60", "—", "V3 / K7 必过"),
    ("T2 均线向上", "T2", "20 日线上行、60 日线不下行", "MA20 > MA20[−5] 且 MA60 ≥ MA60[−5]", "回看 5 日", "仅 V3"),
    ("T3 多头排列", "T3", "四条均线自上而下排齐", "MA5 > MA10 > MA20 > MA60", "—", "V3 必过 + 打分15"),
    ("T4 距 MA60 不过热", "T4", "收盘未过度偏离 60 日线", "C / MA60 < 1 + dist_ma60_max", "dist_ma60_max = 0.10", "V3 / K7 必过"),
    ("M1 零轴上方金叉", "M1", "快线在慢线上且不在深水区", "DIF > DEA 且 DIF > −0.05", "−0.05 是绝对价格", "仅 V3"),
    ("M2 红柱放大", "M2", "能量柱为正且比前一日更长", "MCD > 0 且 MCD > MCD[−1]", "—", "V3 必过 + 打分10"),
    ("M3 快线上翘", "M3", "快线今日高于昨日", "DIF > DIF[−1]", "—", "仅 V3"),
    ("V1 量比在区间", "V1", "放量但不爆量", "vol_ratio_lo×VMA5 < V < vol_ratio_hi×VMA5", "1.5 ~ 5.0 倍", "仅 V3"),
    ("K1 大阳线", "K1", "光头光脚大阳棒", "pct ≥ max(3%, 1.5×atr20) 且 C>O 且 body/range > 0.60", "big_yang_pct=3%, body=0.60", "V3 触发 / 保底10分"),
    ("K2 看涨吞没", "K2", "今阳包住昨阴", "C>O 且 前收<O[−1] 且 C>O[−1] 且 O<前收", "—", "V3 触发 / 形态15分"),
    ("K3 红三兵", "K3", "连续三阳逐日收高,排除平台顶", "连续3日(C>O 且 C>前收) 且 非(40日横盘 且 pos40≥0.90)", "plat_max_drift=0(排除不生效)", "V3 触发 / 形态15分"),
    ("K4 一阳穿多线", "K4", "开盘在三线下、收盘在三线上", "O<min(MA5,10,20) 且 C>max(MA5,10,20) 且 body_pct>2%", "pierce_body_pct=0.02", "V3 触发 / 形态10分"),
    ("K5 多方炮", "K5", "阳—缩量阴—放量阳组合", "阳[−2] 且 阴[−1] 且 阳[0] 且 C>C[−2] 且 V[−1]<0.9×VMA5[−1] 且 V>V[−1]", "—", "只加分15,不触发"),
    ("K6 早晨之星", "K6", "大跌—小星—大阳的底部反转形态", "13 条判定,双通道:标准影线通道 或 星线最低价低于左右两根 2%", "eps=2%, 影线≥2×实体", "独立策略 k6"),
    ("K7 突破回踩", "K7", "箱体突破后缩量回踩再确认", "箱体(高≤12%)→突破(2%~3%)→回踩(L≤level×1.015)→确认(阳,pct≥1%,vr≤2)", "score≥70 仅通道B", "独立策略 k7"),
    ("V3 触发形态", "trigger", "V3 的四选一扳机", "K1 或 K2 或 K3 或 K4", "K5/K6 不在内", "V3 入场触发"),
    ("E1 高位大阴线", "E1", "一根大阴砸穿 5/10/20 线", "阴 且 pct<−3% 且 C<MA5,10,20 且 昨收曾>MA5或MA10", "—", "一票否决"),
    ("E2 三只乌鸦", "E2", "连续三天收阴且收跌", "连续3日(C<O 且 C<前收)", "—", "一票否决"),
    ("E3 看跌吞没", "E3", "今阴吞掉昨阳", "C<O 且 前收>O[−1] 且 C<O[−1] 且 O>前收", "—", "一票否决"),
    ("E4 乌云盖顶", "E4", "高开低走插入昨实体一半以下", "C<O 且 前收>O[−1] 且 O>前收 且 C<(O[−1]+前收)/2", "—", "一票否决"),
    ("E5 长上影", "E5", "冲高回落的上影线", "上影≥2×|body| 且 上影/前收>3% 且 |body|/range<0.30", "—", "一票否决"),
    ("看跌排除总闸", "excluded", "命中任一看跌形态即剔除", "E1 或 E2 或 E3 或 E4 或 E5", "—", "所有策略共用"),
    ("一字涨停", "yizi", "买不到的一字板", "(H−L)/前收 < 0.5% 且 pct > 9%", "—", "基础池剔除"),
    ("停牌", "halt", "当日无成交", "V ≤ 0", "—", "基础池剔除"),
    ("60日过热", "overheat", "近期涨幅过大", "gain60 > gain60_max", "gain60_max = 0.40", "基础池剔除"),
    ("近期异动", "recent_shock", "过去 N 日内有大跌或跳空", "shock.rolling(cooldown).max().shift(1)", "8% 跌 / 5% 跳空 / 3日", "事件冷却剔除"),
]))

# ---------- 三、打分指标 ----------
SECTIONS.append(("score", "三、打分指标（排序 / 准入门槛）",
    "100 分制由四块合成,只用于排序和 K7 通道B门槛,不是质量分（实测分越高越差）。"
    "D2/反弹/扫荡各有独立加权分;每日精选用模型概率而非百分制。",
    [
    ("趋势分", "s_trend", "趋势强度,满分 35", "15×T3 + 10×(MA60>MA60[−5]) + 10×(C/MA60−1<10%)", "满分 35", "V3 / K7"),
    ("动能分", "s_mom", "动能强度,满分 30", "15×(DIF>DEA 且 DIF>0) + 10×M2 + 5×(非 top_div)", "满分 30", "V3 / K7"),
    ("形态分", "s_shape", "K线形态强度,满分 25", "15×(K5或K2或K3) + 10×K4;命中 K1 保底 10", "满分 25", "V3 / K7"),
    ("量能分", "s_vol", "量比适配度,满分 10", "1.5≤vr≤3 给10;3<vr≤5 给5;否则0", "满分 10", "V3 / K7"),
    ("综合评分", "score", "四项相加,0~100", "s_trend + s_mom + s_shape + s_vol", "K7通道B需≥70", "排序键 / K7 门槛"),
    ("D2 缠绕分", "score (D2)", "MA60 缠绕质量分", "30×min(cnt/10,1)+25×(1−|dev|/3%)+15×(1−min(vr,2)/2)+15×(1−|dev|/5%)+15×min(slope/5%,1)", "每天取前 5", "D2 唯一决定入选"),
    ("反弹分", "score (REBOUND)", "弱市反弹质量分", "0.5×下影比 + 0.3×min(vr,3)/3 + 0.2×min(−r20/0.3,1)", "每天取前 8", "弱市反弹"),
    ("扫荡分", "score (SWEEP)", "流动性扫荡质量分", "0.5×下影比 + 0.3×min(vr,3)/3 + 0.2×min(收复幅/3,1)", "—", "流动性扫荡"),
    ("模型概率", "prob (DAILY)", "逻辑回归输出的上行概率", "21 特征 → LR(0.15, L2=1e−4, 400 iter),walk-forward 4 段", "强市≤8 / 弱市≤3", "每日精选排序"),
]))

# ---------- 四、过滤与 ML 特征指标 ----------
SECTIONS.append(("filter", "四、过滤指标与 ML 特征（用户点名的例子）",
    "每日精选在模型打分之外还叠加过热 + K线 + 量能过滤。r5 与 dm60 就是这里的核心位置过滤因子。",
    [
    ("近5日涨幅", "r5", "信号日相对 5 日前收盘的涨幅", "C[i] / C[i−5] − 1", "R5_MAX = 15%", "过热过滤:>15% 剔除"),
    ("距 MA60 偏离", "dm60", "收盘相对 60 日均线的偏离", "C[i] / MA60[i] − 1", "DM60_MAX = 25%", "过热过滤:>25% 剔除"),
    ("十字星过滤", "candle_filter", "实体过小的犹豫 K 线", "|C−O|/(H−L) ≤ 0.10 判十字星;≤0.30 判小实体", "阈值 0.10 / 0.30", "每日精选剔除"),
    ("跳空过滤", "gap (daily)", "开盘跳空过大不追", "|O/前收 − 1| ≥ 0.5%", "0.5%", "每日精选剔除"),
    ("放量确认", "vr (daily)", "量比不足说明无资金确认", "量比 < 1.1 剔除", "1.1", "每日精选剔除"),
    ("MACD 柱走弱", "mcd (daily)", "能量柱转弱剔除", "特征 MCD < 0.5 剔除", "0.5", "每日精选剔除"),
    ("ML 特征集", "X[0..20]", "每日精选的 21 个输入特征", "RSI14/K/D/J/DIF%/MCD%/距MA20/距MA60/均线乖离/ATR20/量比/log10(adv20)/20日涨幅/60日涨幅/20日位置/距60日高/log10(C)/市场状态/底背离/距MA10/红柱放大", "21 维", "逻辑回归输入"),
]))

# ---------- 五、组合指标 ----------
SECTIONS.append(("combo", "五、组合指标（策略级成品 · 可直接登记）",
    "由多个基础指标 + 布尔条件 + 阈值/打分按固定规则合成的完整选股策略。8 条独立信号源 + 1 个集合策略;combo/R8 不产生新信号,只按状态路由排队取前 3。",
    [
    ("V3 精选形态", "v3（路径A）", "趋势最完整的一套多头策略：均线多头排列、MACD 零轴上方金叉且红柱放大、量能温和放大，再由四种看涨 K 线形态之一扣扳机。信号数量最多、覆盖最广，是主力策略；100 分评分只用于排序展示，不参与入选。", "基础池(bar≥60,价3~1000,adv20≥2000万,atr≤4%,gain60≤40%,距MA60≤10%,无异动,非E) + T1&T2&T3&T4 + M1&M2&M3 + V1 + (K1|K2|K3|K4)", "见各阈值", "独立策略;100分仅展示"),
    ("K7 突破回踩", "k7（路径B）", "横盘箱体向上突破后、缩量回踩确认再入场的策略。走独立路径 B，不套 V3 的动能与量能条件，只要求趋势站上双均线且不离 MA60 太远；分两条通道——真正踩到箱底的不看分数，仅在中线以下来回的要求 100 分达标，属宽进严出。", "基础池 + T1&T4 + K7;通道A真踩箱底不看分;通道B中线下来回需 score≥70;冷却5日", "score≥70(B)", "独立策略"),
    ("K6 早晨之星", "k6", "经典底部反转形态，由大跌—小星—大阳三根 K 线构成。2026-12-06 起增设低点替代通道：只要中间星线最低价比左右两根都至少低 2%，即使下影不够长也算数。形态质量高但信号稀少，独立成策略、不打分。", "基础池 + K6(13条:核心①②③④⑥⑧⑨⑪⑫⑬ + 标准影线通道 或 低点替代通道)", "低点低2%", "独立策略;不打分"),
    ("D1 MA60回踩", "d1", "MA60 上穿后第一次缩量回踩的买入点，抓的是「突破后回抽确认」的位置。要求上穿后收盘从未跌破 MA60 的 97%、回踩当日缩量且收在 MA60 上方，并配一根止跌形态。信号量最大、但单次收益偏薄，分数恒为 0。", "30日内上穿MA60;上穿后收盘未跌破MA60×0.97;首次回踩(L≤MA60×1.02 且 C≥MA60×0.99);vr∈[0.5,1.5]且曾有vr<0.8;阳/长下影/K1/K2;C≥120日高×0.80;C>MA60>MA120;干净过滤", "WINDOW=30", "独立策略;分恒0"),
    ("D2 MA60缠绕", "d2", "MA60 横盘贴合（缠绕）后放量突破的策略。先要求股价在 MA60 附近贴得足够久（10 天里至少 7 天偏离不超 3%），再放量站上均线。用五项加权分衡量缠绕质量，是全系统唯一「分数直接决定入选」的策略，也是组合里占比最高的来源。", "10日内|dev|≤3%的天数≥7;近2日C>MA60且dev≤5%;C>MA60>MA120;r60≤40%;价≥5;adv20≥2000万;bar≥252;D2 5项打分取前5", "TOP_N=5", "独立策略;分数决定入选"),
    ("每日精选（ML）", "daily", "用逻辑回归模型在强市里挑趋势股。把 21 个技术面特征喂给模型预测上行概率，再叠加 r5/dm60 过热、K线、跳空、量比、MACD 过滤和同股冷却期。2026-12-14 起按用户要求剔除出组合，仅保留为独立信号源。", "21特征 → LR 概率 → 过热过滤(r5≤15%,dm60≤25%) + K线/跳空/量比/MACD 过滤 + 6日冷却 + 强弱市配额", "强市≤8/弱市≤3", "独立信号源;已剔出组合"),
    ("弱市反弹", "rebound", "大盘走弱时的超跌反弹策略。市场层先确认等权指数或 SPY 跌破 MA200、且当日不接飞刀（跌幅不超过 -1%）；个股层挑深度超跌、出现止跌形态并有量能配合的票。独立运行、不与每日精选合并，净均值最高但信号较少。", "市场弱(等权或SPY<MA200)且当日跌幅>−1%;个股超跌(C/MA200−1≤−20%,r20≤−12%或RSI≤30)+收阳+下影/吞没/布林+量能+ATR≤6%;3项打分取前8", "TOP_N=8", "独立策略"),
    ("流动性扫荡", "sweep", "刺破前 20 日低点后当日收复的「假破」反转形态。方法论来自做市商与订单流体系，因无盘口数据改用日线代理：价格下探扫掉前低流动性后迅速收回，视为洗盘结束。属独立研究源，在组合中只作强市第 2 位替补，占比约 2.2%。", "刺破前20日低点(L<prior_low)且收复(C>prior_low);下影≥0.4;vr≥1.2;收阳;价≥5;adv20≥2000万;3项打分", "流动性池20日", "独立源;强市第2替补"),
    ("高胜率组合", "combo / R8", "唯一的集合策略，不产生新信号，只把当天各来源信号按市场状态路由排队：强市按 D2→扫荡→K6→V3→K7→D1 的优先级、弱市按 反弹→D2→K6→V3→D1，每天取前 3 只。不改变任何来源的止盈止损；生产 combo 与 R8 独立包是同一套规则的两个产物。", "强市(SPY>MA200)优先级:D2→SWEEP→K6→V3→K7→D1;弱市优先级:REBOUND→D2→K6→V3→D1;每天按(档位,−score,−建仓价)取前3;不改来源止盈止损", "TOP_N=3", "唯一集合策略;不含ML"),
]))

# ---------- 六、口径差异警示 ----------
DIFF_ROWS = [
    ("量比上限 V1", "4.0 倍", "5.0 倍", "PROFILE_V3 继承 V0 的 vol_ratio_hi=5.0;以代码为准"),
    ("一阳穿多线实体要求", "body/O > 3%", "body/O > 2%", "V3 = 0.02;基础 Profile 才是 0.03"),
    ("大阳线基础涨幅", "4%", "3%", "基础 Profile=0.04,V3 继承 V0 的 0.03"),
    ("距 MA60 上限", "20%", "10%", "V3 收紧到 0.10;早期 V2 文档写 0.20"),
    ("60日涨幅上限", "80%", "40%", "V3 收紧到 0.40"),
    ("A 股换手率 ≤5%", "有", "无", "美股无流通市值数据,D1 跳过该条"),
]


def build():
    toc = '<a href="#req">需求说明</a>'
    toc += "".join('<a href="#%s">%s</a>' % (sid, title) for sid, title, _, _ in SECTIONS)
    toc += '<a href="#diff">七、口径差异警示</a>'

    parts = []
    for sid, title, desc, rows in SECTIONS:
        parts.append(
            '<section id="%s"><h2>%s</h2><div class="desc">%s</div>%s</section>'
            % (sid, title, desc, tbl(rows))
        )

    diff_body = "".join(
        "<tr><td class='nm'>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % r
        for r in DIFF_ROWS
    )
    diff_tbl = ("<table><thead><tr><th>指标 / 参数</th><th>旧文档写法</th>"
                "<th>生产代码（V3 实测）</th><th>说明</th></tr></thead><tbody>%s</tbody></table>" % diff_body)
    diff_note = (
        '<div class="note"><b>另需注意：</b>'
        '① 量比 V1 上限:总表 §0.2 写 4.0 是 V2 旧档,V3 生产档为 5.0;'
        '② K3 的「平台顶部排除」因 plat_max_drift=0 实际几乎不生效,照抄原式即可;'
        '③ M1 的 −0.05 是绝对价格不是百分比,高价股几乎必然通过;'
        '④ ATR20 有两套口径:振幅口径(准入≤4%)与 TR 口径(反弹止损止盈),不可混用;'
        '⑤ 分数不是质量分——V3 分数越高实测越差,只做排序键与 K7 通道B门槛。</div>'
    )
    parts.append(
        '<section id="diff"><h2>七、口径差异警示（登记时以生产代码为准）</h2>'
        '<div class="warnbox">同一指标在旧文档与生产代码之间出现过阈值漂移。'
        '本登记册的数值均从 <code>lib/profiles.py::PROFILE_V3</code> 实测打印取得,'
        '旧文档值仅列出提醒,登记时<b>不要照抄旧值</b>。</div>'
        + diff_tbl + diff_note + '</section>'
    )

    # 首页需求说明（按用户给的模板逐项填写，内容对齐本项目实际）
    req_rows = [
        ("需求描述",
         "为「收费选股指标」产品做统一指标登记：把散落在指标引擎与各策略脚本里的全部指标，"
         "沉淀为一份带<b>规范名称、明确定义、可复算公式</b>的清单，供产品对外说明、开发对接、口径核对三处共用。"
         "本册覆盖 8 条独立信号源 + 1 个集合策略（combo / R8），共 <b>78 条可登记指标</b>。"),
        ("请求频率",
         "<b>每日一次，收盘后批量计算</b>（流水线 <code>update_daily.py</code>，30+ 步全量刷新）。"
         "不需要实时推送、不需要分钟级行情；盘中仅作展示，信号一律以收盘价定格。"),
        ("涉及指标",
         "共 78 条：<b>基础指标 22</b>（均线、DIF/DEA/MCD、量比 vr、ATR20、ADV20、gain60 等）、"
         "<b>布尔条件 24</b>（T1–T4、M1–M3、V1、K1–K7、E1–E5）、"
         "<b>打分 9</b>（100 分制四块 + 各策略加权分 + 模型概率）、"
         "<b>过滤与 ML 特征 7</b>（r5、dm60、十字星、量比/MACD 确认、21 维特征）、"
         "<b>组合指标 9</b>（V3 / K7 / K6 / D1 / D2 / DAILY / REBOUND / SWEEP / combo·R8）。"
         "代表性字段：收盘价、成交量、量比、涨跌幅、60 日涨幅、距 MA60 偏离、ATR20、MACD。"),
        ("业务领域",
         "<b>美股</b>（NYSE / Nasdaq 普通股）。基础池剔除 ST / 权证 / ETN / 优先股。"
         "指数仅作市场状态参考（SPY 与等权指数是否站上 MA200），不作为交易标的。"
         "不覆盖 A 股 / 港股 / 基金。"),
        ("指标周期",
         "<b>日线 K 线</b>（OHLCV，复权价）。时间粒度＝每日收盘快照；无分时、无 tick。"
         "净收益按扣 0.3% 双边成本口径；收益路径 r0–r30 为建仓后逐日盯市序列。"),
        ("历史数据",
         "<b>需要长历史，非短周期</b>：回测覆盖约 22 年日线（如 BIP 4,743 根 / XOM 5,509 根）。"
         "K7、D1 要求上市满 252 根（≈1 年）；ML 每日精选需长序列做 walk-forward 训练。"
         "建议提供尽可能长的全历史日线（10–20 年+），「近一周 / 近一年」不满足建模与回测需要。"),
        ("功能截图",
         "非必填。可参考 <code>dashboard/index.html</code> 看板与 <code>_持仓框示意.png</code>（工作区已有）；"
         "本需求以指标口径说明为主，不依赖截图。"),
    ]
    req_tbody = "".join(
        "<tr><th>%s</th><td>%s</td></tr>" % (k, v) for k, v in req_rows
    )
    req_section = (
        '<section id="req"><h2>需求说明</h2>'
        '<div class="desc">按需求模板逐项填写 · 获取方式与数据口径均对齐本项目生产实际</div>'
        '<table class="req"><tbody>' + req_tbody + '</tbody></table></section>'
    )

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>指标登记册 · 美股选股指标</title><style>%s</style></head><body>
<div class="wrap">
<header>
<h1>美股选股指标登记册</h1>
<p>每个指标含：登记名称 · 定义（是什么）· 计算公式（怎么算）· V3 生产档生效参数 · 归属用途</p>
<p>权威源：lib/indicators.py · lib/profiles.py · 选股条件总表.md · 各策略脚本　|　生成日期：2026-12-15</p>
<span class="badge">基础指标 22</span><span class="badge">布尔条件 24</span>
<span class="badge">打分 9</span><span class="badge">过滤 / ML 7</span><span class="badge">组合指标 9</span>
</header>
%s
<section><h2>目录</h2><div class="toc">%s</div>
<div class="note">价格口径：收盘=<code>adjclose</code>（复权），开高低=原始价×复权因子；成交额 <code>adv20</code> 用未复权价×量。
<code>X[−n]</code> 表示 n 个交易日前的值；<code>pct</code>=当日涨跌幅；<code>body</code>=C−O；<code>range</code>=H−L。</div>
</section>
%s
<div class="foot">指标登记册 · 口径以生产代码为准 · 由 scripts/build_indicator_registry.py 生成</div>
</div></body></html>""" % (CSS, req_section, toc, "".join(parts))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("OK ->", OUT)
    print("sections:", len(SECTIONS) + 1, "bytes:", len(html))


if __name__ == "__main__":
    build()
