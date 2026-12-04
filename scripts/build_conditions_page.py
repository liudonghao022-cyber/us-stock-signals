# -*- coding: utf-8 -*-
"""生成 条件说明.html：三个 Tab（V3 / K7 / 早晨之星），每个 Tab 都是完整链路。

结构统一：〇概览 → 一股票池 → 二前置条件 → 三形态 → 四触发 → 五入场离场 → 六结果 → 七参数
用法: python scripts/build_conditions_page.py
"""
import io
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "dashboard", "条件说明.html")

HEAD = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>美股 选股条件与公式</title>
<style>
  :root{--bg:#f6f7f9;--panel:#fff;--line:#e3e6ec;--text:#1f2430;--muted:#6b7280;
        --accent:#2563eb;--warn:#f59e0b}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font:14px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
  header{padding:16px 24px;background:var(--panel);border-bottom:1px solid var(--line)}
  h1{margin:0;font-size:18px}
  h1 small{font-weight:400;color:var(--muted);font-size:12px;margin-left:10px}
  .tabs{display:flex;gap:8px;padding:12px 24px 0;background:var(--panel);
        border-bottom:1px solid var(--line);position:sticky;top:0;z-index:10}
  .tabs button{font:14px/1.6 inherit;padding:8px 20px;border:1px solid var(--line);
        border-bottom:none;border-radius:8px 8px 0 0;background:#f7f8fa;
        color:var(--muted);cursor:pointer}
  .tabs button.on{background:var(--panel);color:var(--accent);font-weight:600;
        box-shadow:inset 0 -2px 0 var(--accent)}
  main{max-width:1080px;margin:0 auto;padding:18px 24px 60px}
  section{background:var(--panel);border:1px solid var(--line);border-radius:10px;
          padding:16px 18px;margin-bottom:16px}
  h2{font-size:15px;margin:0 0 10px;padding-left:9px;border-left:3px solid var(--accent)}
  table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}
  th,td{border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
  th{background:#fafbfd;font-weight:600;color:#4b5563;white-space:nowrap}
  code,.f{font-family:Consolas,"Cascadia Mono",monospace;font-size:12.5px;background:#f6f8fb;
          border:1px solid #e8edf5;border-radius:4px;padding:1px 5px}
  pre{background:#f8fafc;border:1px solid var(--line);border-radius:8px;padding:10px 12px;
      overflow-x:auto;font:12.5px/1.75 Consolas,"Cascadia Mono",monospace;color:#1e293b;margin:8px 0}
  .note{color:#92400e;background:#fff7e6;border:1px solid #fde68a;border-radius:8px;
        padding:8px 12px;font-size:12.5px;margin:8px 0}
  .info{color:#1e3a8a;background:#eef6ff;border:1px solid #bfdbfe;border-radius:8px;
        padding:8px 12px;font-size:12.5px;margin:8px 0}
  a{color:var(--accent)}
</style>
</head>
<body>
<header>
  <h1>美股 选股条件与公式
    <small><a href="index.html">← 返回信号看板</a></small></h1>
</header>

<div class="tabs">
  <button class="tab on" data-tab="v3">V3 多头策略</button>
  <button class="tab" data-tab="k7">突破回踩 K7</button>
<button class="tab" data-tab="k6">早晨之星（独立策略）</button>
<button class="tab" data-tab="d1">MA60 突破回踩 D1（独立策略）</button>
<button class="tab" data-tab="daily">每日精选（每天 1~3 只）</button>
</div>

"""

# ============ 通用文本块 ============
MA200 = """<section>
  <h2>零、市场状态过滤（MA200）<span class="k">全局前置</span></h2>
  <div class="info">
    <b>只有「等权全市场指数」与「SPY」同时站上各自的 200 日均线，才允许开新仓。</b><br>
    指数构造：池子里所有股票的日度等权平均涨跌幅逐日复利；SPY 用雅虎复权价。<br>
    实测：5,511 个交易日里只有 <b>3,946 天（71.6%）</b> 可开仓。
  </div>
  <table>
    <tr><th>项</th><th>说明</th></tr>
    <tr><td>判定</td><td><code>等权指数(t) &gt; 等权 MA200(t)</code> 且 <code>SPY(t) &gt; SPY MA200(t)</code></td></tr>
    <tr><td>熊市停手</td><td>2008、2022 这类全市场下跌期不出信号，避免连续止损</td></tr>
    <tr><td>影响范围</td><td><b>三条策略全部生效</b>（V3 路径A、K7、早晨之星）</td></tr>
    <tr><td>已持仓</td><td>不受影响，按 +8% / 止损（按策略）/ 30日 正常离场</td></tr>
    <tr><td>当前状态</td><td>2026-11-27 等权指数 2,451,920 vs MA200 2,689,126（还要涨 9.7% 才回到上方）→ <b>⛔ 停止开仓</b>；SPY 11-30 刚站上 MA200（+0.2%），两口径仍不同时满足</td></tr>
  </table>

  <div class="note" style="background:#eef6ff;border-color:#bfdbfe;color:#1e3a8a">
    <b>为什么两个都要？</b> 实测对比（V3，本金 10 万，每笔 = 净值 3%，扣双边 5bp）：
  </div>
  <table>
    <tr><th>过滤口径</th><th>信号数</th><th>年化</th><th>最大回撤</th></tr>
    <tr><td>不过滤</td><td>7,272</td><td>5.73%</td><td>-19.9%</td></tr>
    <tr><td>只用等权</td><td>6,546</td><td>6.29%</td><td>-13.8%</td></tr>
    <tr><td>只用 SPY</td><td>6,734</td><td>5.61%</td><td>-18.1%</td></tr>
    <tr><td>任一（或）</td><td>6,851</td><td>5.56%</td><td>-17.7%</td></tr>
    <tr><td><b>都要（采用）</b></td><td><b>6,429</b></td><td><b>6.32%</b></td><td><b>-13.8%</b></td></tr>
  </table>
  <div class="note">
    等权指数贴近中小盘的真实状态，SPY 挡的是「大盘也在跌」的系统性风险；两个都要后回撤不变、胜率略高，
    子策略 K7 提升最明显（回撤 -8.6% → -5.7%）。数据：<code>output/策略过滤对照.csv</code>。
  </div>
</section>
"""

POOL_COMMON = """<section>
  <h2>一、股票池（第一层：全市场 → 普通股）</h2>
  <table>
    <tr><th>步骤</th><th>条件</th><th>说明</th></tr>
    <tr><td>1</td><td>美股普通股</td>
        <td>剔除优先股（代码形如 <code>XXX-P</code>）、权证（<code>-W</code>/<code>-U</code>）、
            SPAC、存托凭证、票据（名称含 acquisition / spac / warrant / preferred / notes due 等）</td></tr>
    <tr><td>2</td><td>有本地日线数据</td><td>数据文件存在且能解析</td></tr>
  </table>
</section>

<section>
  <h2>二、基础池（每根 K 线先过这一层）</h2>
  <table>
    <tr><th>条件</th><th>公式</th></tr>
    <tr><td>上市满 60 根</td><td><code>bar_no ≥ 60</code></td></tr>
    <tr><td>有成交（非停牌）</td><td><code>V(t) &gt; 0</code></td></tr>
    <tr><td>非一字涨停（买不到）</td><td><code>NOT( (H−L)/prevC &lt; 0.5% AND pct(t) &gt; 9% )</code></td></tr>
    <tr><td>非过热</td><td><code>gain60(t) = C(t)/C(t−60) − 1 ≤ 40%</code></td></tr>
    <tr><td>事件冷却</td><td>过去 3 个交易日内无 <code>|pct| ≥ 8%</code> 或 <code>|O/prevC − 1| ≥ 5%</code></td></tr>
I</table>
</section>"""

POOL_ENTRY = """<section>
  <h2>三、准入（价格 / 流动性 / 波动 / 离均线）</h2>
  <table>
    <tr><th>条件</th><th>公式</th><th>取值</th></tr>
    <tr><td>股价下限</td><td>原始收盘</td><td>≥ 3 美元</td></tr>
    <tr><td>股价上限</td><td>原始收盘</td><td>≤ 1000 美元（剔除 BRK-A 这类）</td></tr>
    <tr><td>流动性</td><td><code>ADV20</code> = 最近 20 日 原始收盘 × 成交量 的均值</td><td>≥ 2,000 万美元</td></tr>
    <tr><td>波动率</td><td><code>ATR20</code> = 最近 20 日 (H−L)/prevC 的均值</td><td>≤ 4%</td></tr>
    <tr><td>离均线</td><td><code>C/MA60 − 1</code></td><td>≤ 10%（即 T4）</td></tr>
  </table>
</section>"""

def exit_block(stop_desc):
    return f"""<section>
  <h2>入场与离场</h2>
  <pre>【入场】次日开盘价 O(t+1)
  放弃条件：① O(t+1)/C(t) − 1 ≥ 3%（高开过多不追）
            ② t+1 停牌（V = 0）

【离场】三条任一触发，建仓后逐日检查
  ① 止盈：盘中最高价 H ≥ 建仓价 × 1.08   → +8.00% 清仓
  ② 止损：{stop_desc}
  ③ 到期：持有满 30 个交易日             → 第 30 日收盘清仓

  同日同时触及止盈与止损 → 按止损处理（保守）</pre>
</section>"""


EXIT_A = exit_block("盘中最低价 ≤ 建仓价 × 0.85  → −15.00%（路径 A 专属）")
EXIT_K7 = exit_block("盘中最低价 ≤ 箱体下沿（波谷最低价），且不宽于 −15%（谁亏得少用谁）")
EXIT_K6 = exit_block("盘中最低价 ≤ 星线 T-1 的最低价，且不宽于 −15%（谁亏得少用谁）")


def tab(tid, title, blocks, hidden=False):
    body = "\n".join(blocks)
    style = ' style="display:none"' if hidden else ""
    return f'<div id="tab-{tid}"{style}>\n<main>\n{body}\n</main>\n</div>\n'


# ================= V3 Tab =================
V3 = [
    MA200,
    """<section>
  <h2>〇、概览</h2>
  <table>
    <tr><th>项目</th><th>口径</th></tr>
    <tr><td>策略</td><td>多头趋势 + 放量突破（路径 A）</td></tr>
    <tr><td>信号区间</td><td>2005-04-06 ~ 2026-11-18</td></tr>
    <tr><td>信号数</td><td><b>5,614 条 / 1,231 只</b>（路径 A，另有 K7 906 条见第二个 Tab）</td></tr>
    <tr><td>触发形态</td><td>大阳线 / 看涨吞没 / 红三兵 / 一阳穿多线（任一）</td></tr>
    <tr><td>30 日表现</td><td>胜率 <b>58.66%</b> / 均值 <b>+1.06%</b></td></tr>
    <tr><td>清仓标准（+8%/结构止损/30日）</td><td>胜率 61.1% / 均值 +1.18%（平均持有 24.9 天）</td></tr>
  </table>
  <div class="info">
    本 Tab 只含<b>路径 A（K1~K4）</b>，6,201 条，<b>不含 K7</b>。<b>K7 突破回踩</b>走路径 B（见第二个 Tab），
    <b>早晨之星</b>是独立第二策略（见第三个 Tab）。
  </div>
</section>""",
    POOL_COMMON.replace("I</table>", """    <tr><td>非看跌形态</td><td><code>NOT(E1 ∨ E2 ∨ E3 ∨ E4 ∨ E5)</code>，见下节</td></tr>
  </table>
</section>

<section>
  <h2>二·补 排除项 E1~E5（任意一条当天废掉）</h2>
  <pre>E1 高位大阴线  pct &lt; −3% ∧ 阴 ∧ C&lt;MA5 ∧ C&lt;MA10 ∧ C&lt;MA20 ∧ (C(t−1)&gt;MA5(t−1) ∨ C(t−1)&gt;MA10(t−1))
E2 三只乌鸦    阴∧跌 连续三天
E3 看跌吞没    阴 ∧ C(t−1)&gt;O(t−1) ∧ C&lt;O(t−1) ∧ O&gt;C(t−1)
E4 乌云盖顶    阴 ∧ C(t−1)&gt;O(t−1) ∧ O&gt;C(t−1) ∧ C &lt; (O(t−1)+C(t−1))/2
E5 长上影      上影 ≥ 2×|实体| ∧ 上影/C(t−1) &gt; 3% ∧ |实体|/(H−L) &lt; 0.3</pre>"""),
    POOL_ENTRY,
    """<section>
  <h2>四、前置条件 A：趋势 T1~T4（全部必须）</h2>
  <table>
    <tr><th>条件</th><th>公式</th><th>含义</th></tr>
    <tr><td>T1</td><td><code>C(t) &gt; MA20(t) AND MA20(t) &gt; MA60(t)</code></td><td>站上 20 日线，且 20 日线在 60 日线上方</td></tr>
    <tr><td>T2</td><td><code>MA20(t) &gt; MA20(t−5) AND MA60(t) ≥ MA60(t−5)</code></td><td>均线不向下</td></tr>
    <tr><td>T3</td><td><code>MA5 &gt; MA10 &gt; MA20 &gt; MA60</code></td><td>多头排列</td></tr>
    <tr><td>T4</td><td><code>C(t)/MA60(t) − 1 &lt; 10%</code></td><td>不追高</td></tr>
  </table>
</section>

<section>
  <h2>五、前置条件 B：动能 M1~M3 + 量能 V1（全部必须）</h2>
  <table>
    <tr><th>条件</th><th>公式</th></tr>
    <tr><td>M1</td><td><code>DIF(t) &gt; DEA(t) AND DIF(t) &gt; −0.05</code></td></tr>
    <tr><td>M2</td><td><code>MCD(t) &gt; 0 AND MCD(t) &gt; MCD(t−1)</code>（红柱放大，<code>MCD = 2×(DIF−DEA)</code>）</td></tr>
    <tr><td>M3</td><td><code>DIF(t) &gt; DIF(t−1)</code>（DIF 上翘）</td></tr>
    <tr><td>V1</td><td><code>1.5 × VMA5(t) &lt; V(t) &lt; 5.0 × VMA5(t)</code>（量比 1.5~5）</td></tr>
    <tr><td><b>能量柱</b></td><td><code>MCD(t) &gt; MCD(t−1)</code>，<code>MCD = 2×(DIF−DEA)</code><br>
        同时覆盖：红柱放大 / 绿柱缩短 / 绿柱翻红 / 绿柱归零 —— 即「多方力量增强或空方力量减弱」</td></tr>
  </table>
</section>""",
    """<section>
  <h2>六、形态条件 K1~K4（任一命中即触发）<span class="k">核心</span></h2>
  <pre>阳(t) = C(t) &gt; O(t)      阴(t) = C(t) &lt; O(t)
涨(t) = C(t) &gt; C(t−1)    跌(t) = C(t) &lt; C(t−1)

【K1 大阳线】
  th(t) = max(3%, 1.5 × ATR20(t))                          ← 阈值随波动自适应
  K1(t) = pct(t) ≥ th(t) AND 阳(t) AND (C−O)/(H−L) &gt; 0.60  ← 实体占振幅 60% 以上

【K2 看涨吞没】
  K2(t) = 阳(t) AND 阴(t−1) AND C(t) &gt; O(t−1) AND O(t) &lt; C(t−1)

【K3 红三兵】
  K3(t) = 阳(t)∧涨(t) AND 阳(t-1)∧涨(t-1) AND 阳(t-2)∧涨(t-2)
          AND NOT( 平台上沿 )
  平台上沿 = 40 日区间高度 ≤ 10%  AND |40 日净涨跌| ≤ 高度×0.5  AND 位置 ≥ 90%


【K4 一阳穿多线】
  ma_min = min(MA5, MA10, MA20)     ma_max = max(MA5, MA10, MA20)
  K4(t) = O(t) &lt; ma_min(t) AND C(t) &gt; ma_max(t) AND (C−O)/O &gt; 2%
          ← 三条均线必须全部落在实体内部（真的「穿」过去）</pre>
</section>

<section>
  <h2>七、触发逻辑（路径 A）</h2>
  <pre>trigger(t) = K1 ∨ K2 ∨ K3 ∨ K4

路径 A：T1 ∧ T2 ∧ T3 ∧ T4 ∧ M1 ∧ M2 ∧ M3 ∧ V1 ∧ trigger(t)
路径 B：T1 ∧ T4 ∧ K7                    ← 突破回踩（见第二个 Tab）</pre>
  <div class="info">
    <b>K7 突破回踩</b>同理，走路径 B（<code>T1 ∧ T4 ∧ K7</code>），见第二个 Tab。<br>
    数据里的 <code>pattern</code> 字段只存真正触发的形态（K1~K4、K7）；
    <code>pattern_all</code> 保留当天所有命中（含不参与触发的形态），仅供回溯。
  </div>
</section>""",
    """<section>
  <h2>八、打分（100 分制，用于每日取前 5）</h2>
  <pre>趋势分 s_trend = 15×[T3] + 10×[MA60 向上] + 10×[C/MA60−1 &lt; 10%]
动能分 s_mom   = 15×[DIF&gt;DEA 且 DIF&gt;0] + 10×[M2] + 5×[not 顶背离]
形态分 s_shape = 15×[K5 多方炮 ∨ K2 ∨ K3] + 10×[K4]        （K1 至少 10 分）
量能分 s_vol   = 10 if 1.5≤量比≤3 ；5 if 3&lt;量比≤5 ；0 其他

顶背离 = C ≥ max(C,60日) ∧ DIF &lt; 0.98×max(DIF,60日)
总分 score = s_trend + s_mom + s_shape + s_vol</pre>
  <div class="note">K5 多方炮只参与打分，不参与触发。</div>
</section>""",
    EXIT_A,
    """<section>
  <h2>九、回测结果</h2>
  <table>
    <tr><th>持有期</th><th>胜率</th><th>均值</th></tr>
    <tr><td>1 日</td><td>51.5%</td><td>+0.07%</td></tr>
    <tr><td>5 日</td><td>53.8%</td><td>+0.24%</td></tr>
    <tr><td>30 日</td><td>58.6%</td><td>+1.08%</td></tr>
    <tr><td>清仓标准（+8%/止损/30日）</td><td><b>60.5%</b></td><td><b>+0.93%</b></td></tr>
  </table>
  <table>
    <tr><th>资金（1 股/笔）</th><th>值</th></tr>
    <tr><td>月均在持本金</td><td>$2,344</td></tr>
    <tr><td>月均盈亏 / 收益率</td><td>+$13.9 / 0.593%</td></tr>
    <tr><td>年化（1 股口径）</td><td><b>7.36%</b></td></tr>
    <tr><td>平均同时持仓</td><td>28.3 只</td></tr>
  </table>
</section>

<section>
  <h2>十、参数表</h2>
  <table>
    <tr><th>参数</th><th>值</th><th>含义</th></tr>
    <tr><td><code>min_bars</code></td><td>60</td><td>上市最少 K 线</td></tr>
    <tr><td><code>min_price</code> / <code>max_price</code></td><td>3 / 1000</td><td>股价区间</td></tr>
    <tr><td><code>min_adv</code></td><td>2,000 万</td><td>20 日均额下限</td></tr>
    <tr><td><code>atr_max</code></td><td>4%</td><td>ATR20 上限</td></tr>
    <tr><td><code>dist_ma60_max</code></td><td>10%</td><td>距 MA60 上限（T4）</td></tr>
    <tr><td><code>gain60_max</code></td><td>40%</td><td>60 日涨幅上限</td></tr>
    <tr><td><code>big_yang_pct</code> / <code>big_yang_atr_mult</code></td><td>3% / 1.5</td><td>K1 阈值 = max(3%, 1.5×ATR20)</td></tr>
    <tr><td><code>big_yang_body</code></td><td>0.60</td><td>K1 实体占振幅下限</td></tr>
    <tr><td><code>pierce_body_pct</code></td><td>2%</td><td>K4 实体涨幅下限</td></tr>
    <tr><td><code>vol_ratio_lo</code> / <code>vol_ratio_hi</code></td><td>1.5 / 5.0</td><td>量比区间</td></tr>
    <tr><td><code>k3_pos_min</code></td><td>0.90</td><td>K3 平台位置阈值</td></tr>
    <tr><td><code>cooldown_days</code></td><td>3</td><td>事件冷却天数</td></tr>
    <tr><td><code>gap_skip</code></td><td>3%</td><td>次日高开放弃线</td></tr>
  </table>
</section>""",
]

# ================= K7 Tab =================
K7 = [
    MA200,
    """<section>
  <h2>〇、概览：为什么 K7 是独立路径</h2>
  <div class="info">
    K7 的形态里含「回踩」—— 价格从箱体上沿跌回来。这一跌会让
    <b>MACD 走坏</b>（红柱缩短甚至翻绿，M1/M2 过不了）、<b>成交量萎缩</b>（量比掉到 1 倍左右，V1 过不了）。<br>
    所以拿 K1~K4 那套「趋势+动能+量能」去卡它，K7 永远出不来。它只保留<b>趋势没走坏</b>这一层：
    <code>T1 ∧ T4 ∧ K7</code>。
  </div>
  <table>
    <tr><th>项目</th><th>口径</th></tr>
    <tr><td>策略</td><td>长方形箱体突破 → 回踩确认（路径 B）</td></tr>
    <tr><td>信号数</td><td><b>906 条</b></td></tr>
    <tr><td>30 日表现</td><td>胜率 58.34% / 均值 +1.18%</td></tr>
    <tr><td>清仓标准（+8%/结构止损/30日）</td><td>见下方回测结果</td></tr>
  </table>
  <div class="note" style="margin:10px 0;padding:10px;background:#fff7ed;border-left:4px solid #f59e0b">
    <b>防假突破三条（2026-11 新增：信号 1,580 → 906，30 日均值 +0.96% → +1.18%）</b><br>
    ① <code>C(t) ≥ MA60(t) × 1.045</code> —— 贴地的突破多是假的，股价必须站在 60 日线上方 4.5% 以上<br>
    ② <code>量比(t) ≤ 2.00</code> —— 回踩确认日要缩量，放量回踩多是主力出货<br>
    ③ <code>突破幅度 ≤ 3.0%</code> —— 一次冲太猛的突破更容易失败，温和突破反而更稳
  </div>
  <table>
    <tr><th>条件</th><th>路径 A（K1~K4）</th><th>路径 B（K7）</th></tr>
    <tr><td>趋势</td><td>T1 + T2 + T3 + T4</td><td><b>只要 T1 + T4</b></td></tr>
    <tr><td>动能</td><td>M1 + M2 + M3</td><td>不看</td></tr>
    <tr><td>量能</td><td>1.5 &lt; 量比 &lt; 5</td><td>不看</td></tr>
    <tr><td>形态</td><td>K1~K4 任一</td><td>K7</td></tr>
  </table>
</section>""",
    POOL_COMMON.replace("I</table>", """    <tr><td>非看跌形态</td><td><code>NOT(E1 ∨ E2 ∨ E3 ∨ E4 ∨ E5)</code></td></tr>
    <tr><td>K7 专属：上市满 252 日</td><td><code>bar_no ≥ 252</code>（≈1 年）</td></tr>
  </table>
</section>"""),
    POOL_ENTRY,
    """<section>
  <h2>四、前置条件：趋势 T1 + T4（完整公式）</h2>
  <table>
    <tr><th>条件</th><th>公式</th><th>含义</th><th>K7 是否要求</th></tr>
    <tr><td>T1</td><td><code>C(t) &gt; MA20(t) AND MA20(t) &gt; MA60(t)</code></td>
        <td>站上 20 日线，且 20 日线在 60 日线上方</td><td><b>✅ 要求</b></td></tr>
    <tr><td>T2</td><td><code>MA20(t) &gt; MA20(t−5) AND MA60(t) ≥ MA60(t−5)</code></td>
        <td>均线不向下</td><td>❌ 不要求</td></tr>
    <tr><td>T3</td><td><code>MA5 &gt; MA10 &gt; MA20 &gt; MA60</code></td>
        <td>多头排列</td><td>❌ 不要求（回踩会破坏排列）</td></tr>
    <tr><td>T4</td><td><code>C(t)/MA60(t) − 1 &lt; 10%</code></td>
        <td>不追高</td><td><b>✅ 要求</b></td></tr>
  </table>
  <table>
    <tr><th>动能 / 量能</th><th>公式</th><th>K7 是否要求</th></tr>
    <tr><td>M1</td><td><code>DIF &gt; DEA AND DIF &gt; −0.05</code></td><td>❌ 不要求</td></tr>
    <tr><td>M2</td><td><code>MCD &gt; 0 AND MCD &gt; MCD(t−1)</code></td><td>❌ 不要求</td></tr>
    <tr><td>M3</td><td><code>DIF &gt; DIF(t−1)</code></td><td>❌ 不要求</td></tr>
    <tr><td>V1</td><td><code>1.5 × VMA5 &lt; V &lt; 5.0 × VMA5</code></td><td>❌ 不要求</td></tr>
  </table>
  <div class="note">回踩当天成交量通常是缩的（量比 0.7~1.2），MACD 也常已翻绿，所以 M1~M3、V1 必须放开。</div>
</section>""",
    """<section>
  <h2>五、形态条件 K7<span class="k">核心</span></h2>
  <pre>【第一步：箱体（突破前 40 根 K 线）】
  base      = MA5（平滑，去掉单根噪音）
  箱体上沿  = max(base, 40根)（不含突破当天）
  箱体下沿  = min(base, 40根)

  ① 长方形   箱体高度 = (上沿−下沿)/下沿 ≤ 12%
             上沿出现 ≥ 2 个波峰（base 冲上去再回落的峰，且峰在上沿 1% 以内）
             箱体净涨跌 = |C(t−1)/C(t−40) − 1| ≤ 10%（必须是横的）
             ← 原始收盘允许小幅越界，不要求严格在箱体内

【第二步：突破】
  ② 突破     C(b) &gt; 箱体上沿 × 1.02
  ③ 追踪     突破后 1~5 根 K 线内

【第三步：回踩确认】
  ④ 回踩     L(t) ≤ 上沿 × 1.015
             且 C(t) ≥ 上沿
             且 阳线
             且 当日涨幅 ≥ 1%（要有向上力度）

【第四步：两条放行通道（满足任一即可）】
  通道 A 严格：MA5 波谷 ≥ 2 个，且波谷贴箱底（1% 内）        → 直接放行
  通道 B 放宽：最低价跌到「上沿 − 0.7×箱体高度」以下 ≥ 2 次   → 且总分 ≥ 70 才放行

【其它】
  ⑤ 冷却     5 个交易日内不重复
  ⓪ 前提     上市满 252 个交易日（≈1 年）</pre>
  <div class="note">
    <b>通道 B 的总分</b>：就是 V3 的 100 分制打分（趋势 35 + 动能 30 + 形态 25 + 量能 10）。<br>
    <b>突破位</b> = 箱体上沿本身，不是突破那根 K 线的收盘价。
  </div>
</section>

<section>
  <h2>六、触发逻辑（路径 B）</h2>
  <pre>路径 B：T1 ∧ T4 ∧ K7

（与路径 A 并列，任一成立即出信号）</pre>
</section>""",
    EXIT_K7,
    """<section>
  <h2>七、回测结果（K7 单独）</h2>
  <table>
    <tr><th>指标</th><th>值</th></tr>
    <tr><td>信号数</td><td>906 条</td></tr>
    <tr><td>30 日胜率 / 均值</td><td>58.34% / +1.18%</td></tr>
    <tr><td>清仓胜率 / 均值</td><td>66.76% / +0.38%</td></tr>
    <tr><td>平均持有</td><td>17.6 天</td></tr>
    <tr><td>离场分布</td><td>止盈 1,080 / 到期 587 / 止损 177</td></tr>
  </table>
  <div class="note">对比全部 V3：30 日 57.42% / +0.88%。K7 略弱于平均线，但提供了 23% 的信号量。</div>
</section>

<section>
  <h2>八、参数表</h2>
  <table>
    <tr><th>参数</th><th>值</th><th>含义</th></tr>
    <tr><td><code>break_win</code></td><td>40</td><td>箱体回看根数</td></tr>
    <tr><td><code>break_box_height</code></td><td>12%</td><td>箱体高度上限</td></tr>
    <tr><td><code>break_box_drift</code></td><td>10%</td><td>箱体净涨跌上限</td></tr>
    <tr><td><code>plat_touch_top</code></td><td>2</td><td>上沿波峰数下限</td></tr>
    <tr><td><code>plat_touch_bot</code></td><td>2</td><td>下沿/中线来回次数下限</td></tr>
    <tr><td><code>break_min_pct</code></td><td>2%</td><td>突破幅度</td></tr>
    <tr><td><code>retest_days</code></td><td>5</td><td>突破后追踪根数</td></tr>
    <tr><td><code>retest_band</code></td><td>1.5%</td><td>回踩到上沿的容差</td></tr>
    <tr><td><code>k7_confirm_pct</code></td><td>1%</td><td>回踩确认日最小涨幅</td></tr>
    <tr><td><code>k7_relax_pos</code></td><td>0.70</td><td>放宽通道：跌进箱体下部比例</td></tr>
    <tr><td><code>k7_relaxed_score</code></td><td>70</td><td>放宽通道要求的最低总分</td></tr>
    <tr><td><code>k7_cool</code></td><td>5</td><td>冷却天数</td></tr>
    <tr><td><code>retest_min_bars</code></td><td>252</td><td>上市天数下限</td></tr>
  </table>
</section>""",
]

# ================= K6 Tab =================
K6 = [
    MA200,
    """<section>
  <h2>〇、概览</h2>
  <div class="info">
    早晨之星是「下跌见底反转」，与 V3 的「多头排列 + 放量突破」<b>互斥</b>
    （价格在 20 日低点附近，不可能同时是 MA5&gt;MA10&gt;MA20&gt;MA60 的多头排列）。
    因此它<b>不参与 V3 触发</b>，是独立的第二策略，数据与 V3 完全分开存放。
  </div>
  <table>
    <tr><th>项目</th><th>口径</th></tr>
    <tr><td>信号区间</td><td>2005-03-31 ~ 2026-11-19</td></tr>
    <tr><td>信号数</td><td><b>113 条 / 111 只</b>（约每年 5 条）</td></tr>
    <tr><td>输出目录</td><td><code>output/早晨之星/</code></td></tr>
    <tr><td>看板入口</td><td>顶部「策略」下拉 → 早晨之星</td></tr>
  </table>
</section>""",
    POOL_COMMON.replace("I</table>", """    <tr><td class="na"><s>非看跌形态</s></td><td class="na"><s>本策略不要求</s></td></tr>
    <tr><td class="na"><s>波动率 ATR20 ≤ 4%</s></td><td class="na"><s>本策略不要求</s></td></tr>
  </table>
</section>""").replace(
        '<h2>二、基础池（每根 K 线先过这一层）</h2>',
        '<h2>二、基础池（每根 K 线先过这一层）</h2>\n  <div class="note">早晨之星发生在下跌末端，所以<b>不排除看跌形态</b>、<b>不限制波动率</b>。</div>'),
    """<section>
  <h2>三、准入（价格 / 流动性）</h2>
  <table>
    <tr><th>条件</th><th>公式</th><th>取值</th><th>本策略是否要求</th></tr>
    <tr><td>股价下限</td><td>原始收盘</td><td>≥ 3 美元</td><td>✅</td></tr>
    <tr><td>股价上限</td><td>原始收盘</td><td>≤ 1000 美元</td><td>✅</td></tr>
    <tr><td>流动性</td><td><code>ADV20</code></td><td>≥ 2,000 万美元</td><td>✅</td></tr>
    <tr><td>波动率</td><td><code>ATR20</code></td><td>≤ 4%</td><td>❌ 不要求</td></tr>
    <tr><td>离均线</td><td><code>C/MA60 − 1</code></td><td>≤ 10%</td><td>❌ 不要求</td></tr>
  </table>
</section>

<section>
  <h2>四、前置条件：趋势 / 动能 / 量能</h2>
  <table>
    <tr><th>层级</th><th>条件</th><th>本策略是否要求</th></tr>
    <tr><td>趋势</td><td>T1 / T2 / T3 / T4</td><td>❌ 一条都不要</td></tr>
    <tr><td>动能</td><td>M1 / M2 / M3（DIF&gt;DEA、红柱放大、DIF 上翘）</td><td>❌ 不要</td></tr>
    <tr><td>量能</td><td>V1（量比 1.5~5）</td><td>❌ 不要（缩量条件也已取消）</td></tr>
    <tr><td>动能（专用）</td><td><b>MACD 绿柱转强</b>：<code>MCD(t−1) &lt; 0</code> 且 <code>MCD(t) &gt; MCD(t−1)</code></td><td><b>✅ 要</b>（第⑧条）</td></tr>
  </table>
  <div class="note">
    第⑧条的意思是：<b>前一天必须是绿柱</b>，今天要么绿柱变短、要么翻红、要么归零 —— 也就是「下跌动能正在衰竭」。
  </div>
</section>""",
    """<section>
  <h2>五、形态条件（8 条，全部必须）<span class="k">核心</span></h2>
  <pre>  T   = 信号日（第三根）      T-1 = 星线（第二根）      T-2 = 大阴线（第一根）

  ① T-2   中/大阴线       阴(T-2) 且 实体 (O−C)/C(T-3) ≥ 2%
  ② T-1   开盘回到昨收     |O(T-1)/C(T-2) − 1| ≤ 1%
  ③ T-1   开盘远离低点     O(T-1)/L(T-1) − 1 ≥ 2%
  ④ T-1   处于近期低点     L(T-1) ≤ 最近 20 日最低 × 1.05
  ⑤ 前后不破低            L(T-2) ≥ 门槛 且 L(T) ≥ 门槛
                          门槛 = L(T-1) + 0.75 × (O(T-1) − L(T-1))
  ⑥ T     反包大阴实体     阳线(T) 且 C(T) ≥ C(T-2) + 2/3 × (O(T-2) − C(T-2))
  ⑦ T-1   长下影           (min(O,C)(T-1) − L(T-1)) ≥ 2 × |O(T-1) − C(T-1)|
  ⑧ MACD  绿柱转强         MCD(T-1) &lt; 0 且 MCD(T) &gt; MCD(T-1)
                          MCD = 2 × (DIF − DEA)
  ⑨ 实体匹配              0.70 ≤ 实体(T) ÷ 实体(T-2) ≤ 1.10
                          ← 今天的阳线不能比前天阴线大太多或小太多
  ⑩（已关闭）             原为「不跳开 ±5%」，实测会筛掉 30 日均值 +4.25% 的好信号，故关闭
  ⑪ 星线长下影            下影(T-1) ≥ 0.7 × max(实体T, 实体T-2)
                          ← 影线要比两边的实体都长（允许 70%）
  ⑫ 放量确认              量比(T) ≥ 0.90   ← T 日成交量不能比 5 日均量还低

【4 根形态（阴 + 星 + 十字 + 阳）—— 已测试，暂不启用】
  T-3 阴线   实体 ≥ 2%，T-2 开盘在其收盘 ±1%
  T-2 星线   开盘离低点 ≥ 2%，处 20 日低点 1.05 倍内，下影 ≥ 2×实体
  T-1 十字   实体 |C−O|/C ≤ 1%，开盘贴 T-2 收盘 ±1.5%，不破 T-2 最低
  T   阳线   收复 T-3 实体 2/3，且 0.70 ≤ 实体(T)÷实体(T-3) ≤ 1.10
  共同       MACD 绿柱转强（同⑧）、前后不破星线低点

  ✗ 不要求成交量（缩量条件已取消）</pre>
</section>

<section>
  <h2>六、触发逻辑</h2>
  <pre>本策略独立判定：股票池 ∧ 准入 ∧ K6（①~⑧ 全满足）
不需要任何趋势 / 动能 / 量能前置条件
（第⑧条 MACD 绿柱转强是形态本身的一部分，不是前置条件）</pre>
</section>""",
    """<section>
  <h2>七、入场与离场</h2>
  <pre>【入场】两种路径，满足任一即可

  A 正常：次日开盘价 O(T+1) 买入
          条件：O(T+1)/C(T) − 1 &lt; 3%（不高开过 3%）

  B 回调：次日高开 ≥ 3% 时不追，等回调
          条件：T+1 ~ T+3 内，某一日收盘 ≤ C(T) × 1.01
          成交：按那一日的收盘价买入

  两条都不满足 → 放弃这笔

【离场】三条任一触发，逐日检查
  ① 盘中最低价 ≤ 星线 T-1 的最低价 → 止损（不宽于 −15%，谁亏得少用谁）
  ② 盘中最高价 ≥ 建仓价 × 1.08     → +8.00% 止盈
  ③ 持有满 30 个交易日             → 第 30 日收盘

  同日同时触及止盈与止损 → 按止损处理（保守）
</section>""",
    """<section>
  <h2>八、回测结果</h2>
  <table>
    <tr><th>持有期</th><th>胜率</th><th>均值</th></tr>
    <tr><td>1 日</td><td>55.75%</td><td>+0.85%</td></tr>
    <tr><td>5 日</td><td>62.83%</td><td>+1.47%</td></tr>
    <tr><td>15 日</td><td>64.60%</td><td>+3.24%</td></tr>
    <tr><td>30 日</td><td>63.72%</td><td>+5.81%</td></tr>
    <tr><td>清仓标准（+8%/结构止损/30日）</td><td><b>67.26%</b></td><td><b>+2.75%</b></td></tr>
  </table>
  <table>
    <tr><th>入场方式</th><th>条数</th></tr>
    <tr><td>次日开盘</td><td>962</td></tr>
    <tr><td>+1 日回调</td><td>8</td></tr>
    <tr><td>+2 日回调</td><td>5</td></tr>
    <tr><td>+3 日回调</td><td>1</td></tr>
  </table>
</section>

<section>
  <h2>九、参数表</h2>
  <table>
    <tr><th>参数</th><th>值</th><th>含义</th></tr>
    <tr><td><code>k6_body1</code></td><td>2%</td><td>T-2 阴线实体下限</td></tr>
    <tr><td><code>k6_open_gap</code></td><td>1%</td><td>T-1 开盘距 T-2 收盘的容差</td></tr>
    <tr><td><code>k6_open_low</code></td><td>0（关闭）</td><td>T-1 开盘高于最低价的幅度</td></tr>
    <tr><td><code>k6_low_band</code></td><td>5%</td><td>T-1 最低距 20 日最低的容差</td></tr>
    <tr><td><code>k6_pierce</code></td><td>2/3</td><td>T 收复 T-2 实体的比例</td></tr>
    <tr><td><code>k6_shadow_mult</code></td><td>2</td><td>T-1 下影线 ÷ 实体</td></tr>
    <tr><td><code>k6_shadow_mode</code></td><td>ratio</td><td>下影线口径：both/min/ratio</td></tr>
    <tr><td><code>k6_shadow_ratio</code></td><td>0.70</td><td>ratio 模式的比例</td></tr>
    <tr><td><code>k6_use_price_band</code></td><td>False</td><td>第⑩条开关（已关闭）</td></tr>
    <tr><td><code>k6_body_ratio_min</code></td><td>0.60</td><td>T 实体 ÷ T-2 实体 下限</td></tr>
    <tr><td><code>k6_body_ratio_max</code></td><td>1.20</td><td>T 实体 ÷ T-2 实体 上限</td></tr>
    <tr><td><code>k6_allow_doji4</code></td><td>False（已测试否决）</td><td>允许 4 根形态（阴+星+十字+阳）</td></tr>
    <tr><td><code>k6_doji_body</code></td><td>1%</td><td>十字线实体上限 |C−O|/C</td></tr>
    <tr><td><code>k6_doji_gap</code></td><td>1.5%</td><td>十字线开盘距前收容差</td></tr>
    <tr><td><code>k6_vol_shrink</code></td><td>0</td><td>缩量要求（0 = 不要求）</td></tr>
  </table>
</section>

<section>
  <h2>十、文件位置</h2>
  <table>
    <tr><th>文件</th><th>内容</th></tr>
    <tr><td><code>output/早晨之星/signals_k6.csv</code></td><td>976 条信号明细（含 entry_way）</td></tr>
    <tr><td><code>output/早晨之星/汇总.csv</code></td><td>各持有期统计</td></tr>
    <tr><td><code>output/早晨之星/分年表现.csv</code></td><td>逐年表现</td></tr>
    <tr><td><code>output/早晨之星/回测报告_K6.md</code></td><td>报告</td></tr>
    <tr><td><code>dashboard/data/signals_k6.js</code></td><td>看板数据</td></tr>
    <tr><td><code>scripts/run_k6_strategy.py</code></td><td>生成脚本</td></tr>
  </table>
</section>""",
]

TAIL = """
<script>
function showTab(name){
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("on", b.dataset.tab === name));
  ["v3", "k7", "k6", "d1", "daily"].forEach(t => {
    const el = document.getElementById("tab-" + t);
    if (el) el.style.display = (t === name) ? "" : "none";
  });
  window.scrollTo(0, 0);
}
document.querySelectorAll(".tab").forEach(b => b.onclick = () => showTab(b.dataset.tab));
const h = location.hash.replace("#", "");
if (h === "k6" || h === "k7" || h === "d1" || h === "daily") showTab(h);
</script>
</body>
</html>
"""

D1 = ["""<section>
  <h2>D1 · MA60 突破回踩<span class="k">独立策略</span></h2>
  <div class="info">
    <b>只做一件事：站上 MA60 之后的第一次缩量回踩不破。</b><br>
    买的是回踩确认，不是突破追高；与 V3（放量突破）在构造上不重叠。<br>
    美股实测：<b>49,548 条信号 · 4,785 只 · 2006-01-03 ~ 2026-11-27</b>。
  </div>
</section>""",
"""<section>
  <h2>一、触发条件（全部 AND）</h2>
  <table>
    <tr><th style="width:110px">条件</th><th>规则</th></tr>
    <tr><td>① 事件</td><td>过去 30 个交易日内出现过收盘价上穿 MA60</td></tr>
    <tr><td>② 不破</td><td>上穿之后收盘从未跌破 <code>MA60 × 0.97</code></td></tr>
    <tr><td>③ 首次回踩</td><td>当日 <code>L ≤ MA60 × 1.02</code> 且 <code>C ≥ MA60 × 0.99</code>，且是这次上穿后第一次触及</td></tr>
    <tr><td>④ 缩量</td><td>当日量比 ∈ [0.5, 1.5]，且上穿以来至少有一天量比 &lt; 0.8</td></tr>
    <tr><td>⑤ 形态</td><td>阳线 或 下影 ≥ 1.5×实体 或 K1 大阳线 或 K2 看涨吞没（任一）</td></tr>
    <tr><td>⑥ 位置</td><td><code>C ≥ 120 日最高 × 0.80</code>（距高点回撤 ≤ 20%）</td></tr>
    <tr><td>⑦ 干净</td><td>E1~E5 不命中、60 日涨幅 ≤ 40%、非一字、非停牌、上市 ≥ 252 根</td></tr>
    <tr><td>⑧ 2+3 区间</td><td><code>C &gt; MA60 &gt; MA120</code></td></tr>
    <tr><td>⑨ 换手率</td><td>A 股要求 ≤ 5%（成交额 ÷ 流通市值）；<b>美股无流通市值数据，本条未实现</b></td></tr>
    <tr><td>冷却</td><td>同票 10 个交易日内不重复出信号</td></tr>
  </table>
</section>""",
"""<section>
  <h2>二、入场与清仓</h2>
  <table>
    <tr><th style="width:110px">项</th><th>说明</th></tr>
    <tr><td>入场</td><td>次日开盘价买入；高开 ≥ 3% 放弃</td></tr>
    <tr><td>清仓</td><td>盘中触及 <b>+8%</b> 止盈；跌破 <b>−15%</b> 止损；满 <b>30 个交易日</b> 到期</td></tr>
    <tr><td>同日双触</td><td>同一天既止盈又止损时，按止损记（最坏情况）</td></tr>
  </table>
</section>""",
"""<section>
  <h2>三、美股回测结果（严格按本页规则，不叠加其它策略的准入）</h2>
  <table>
    <tr><th>指标</th><th>数值</th></tr>
    <tr><td>信号数 / 覆盖股票</td><td><b>49,548 条 / 4,785 只</b></td></tr>
    <tr><td>清仓胜率</td><td><b>60.12%</b></td></tr>
    <tr><td>清仓均值 / 中位</td><td>+0.608% / +2.08%</td></tr>
    <tr><td>30 日均值 / 胜率</td><td>+1.161% / 55.31%</td></tr>
    <tr><td>平均持有</td><td>22.2 天</td></tr>
    <tr><td>出场分布</td><td>止盈 36.5% ｜ 止损 11.8% ｜ 到期 51.7%</td></tr>
    <tr><td>资金模拟（独立 $100k，槽位 40 上限）</td><td>成交 9,301 笔，年化 <b>4.84%</b>，最大回撤 <b>−49.3%</b></td></tr>
  </table>
  <div class="note">
    资金占用面板的「1 股口径」对 D1 不适用：规则没有价格上限，样本含 BRK-A 这类高价股，金额会被放大；看收益请看资金模拟（按净值比例）。
  </div>
</section>""",
"""<section>
  <h2>四、口径说明</h2>
  <ul>
    <li><b>⑨ 换手率未实现</b>：美股工程没有流通市值数据，这条无法计算，没有用别的指标替代。</li>
    <li>⑦ 的「一字板」在美股无涨跌停，自然不生效；停牌按无成交剔除。</li>
    <li>不叠加 V3 的股价 / 成交额 / 波动率准入，因此样本包含较多小盘、低价股——这是单笔偏薄的原因之一。</li>
    <li>数据：<code>output/D1_MA60回踩_信号.csv</code>、<code>output/D1_MA60回踩_结论.md</code>；脚本 <code>scripts/run_d1_ma60.py</code>。</li>
  </ul>
</section>"""]

DAILY = ["""<section>
  <h2>每日精选<span class="k">每天 1~3 只 · 模型版</span></h2>
  <div class="info">
    <b>选的是「路径质量」：30 天内先摸到 +8%，而不是先破 −15%。</b><br>
    20 个特征（RSI/KDJ/MACD、均线距离、ATR、量比、20/60 日涨幅、位置、市场状态、背离）→ 逻辑回归打分；
    滚动训练、<b>2010–2026 全部为样本外预测</b>。<br>
    强市取前 3 只、弱市取前 1 只；止盈 <b>+8%</b> / 止损 −15% / 最长 30 日。<br>
    实测：<b>11,014 条 · 4,235 个交易日（含实时，已完成 11,003） · 日均 2.61 只</b>（另有最近 31 条“待验证”的实时信号，最新到 2026-12-02）<br>
    同一只票 <b>间隔至少 6 个交易日</b>（连续 5 个交易日内最多 1 次，不连续触发）。
  </div>
</section>""",
"""<section>
  <h2>一、怎么选</h2>
  <table>
    <tr><th style="width:130px">环节</th><th>规则</th></tr>
    <tr><td>硬过滤</td><td>股价 ≥ $5、ADV20 ≥ $2,000 万、ATR20 ≤ 5%、上市 ≥ 120 根、C &gt; MA60、60 日涨幅 ≤ 40%、E1~E5 不命中、<b>只保留 MACD 红柱且放大</b>（<code>MCD &gt; 0 且 MCD ≥ MCD(t−1)</code>，绿柱含缩小的也不做）</td></tr>
    <tr><td>入场</td><td>信号日之后的<b>下一个交易日</b>开盘买入（按市场交易日历，不是自然日次日；周五信号就是下周一）；<b>高开 ≥ 1% 放弃</b></td></tr>
    <tr><td>特征</td><td>RSI(14)、KDJ(9,3,3)、DIF/DEA/MACD 柱、C/MA10、C/MA20、C/MA60、MA20/MA60、ATR20、量比、log ADV、20/60 日涨幅、20 日区间位置、距 60 日高点、价格、市场状态、底背离</td></tr>
    <tr><td>模型</td><td>逻辑回归，标签 =「30 日内摸 +8% 且不破 −15%」；按概率排序</td></tr>
    <tr><td>训练</td><td>滚动：2005-09→预测 2010-13；2005-13→2014-17；2005-17→2018-21；2005-21→2022-26</td></tr>
    <tr><td>每天取</td><td>强市（等权指数 &gt; MA200）前 3；弱市前 1</td></tr>
    <tr><td>冷却</td><td>同一只票间隔 ≥ 6 个交易日（连续 5 个交易日内最多 1 次）</td></tr>
  </table>
</section>""",
"""<section>
  <h2>二、结果（样本外）</h2>
  <table>
    <tr><th>指标</th><th>数值</th></tr>
    <tr><td>信号 / 覆盖</td><td>11,014 条 · 4,235 个交易日（含实时，已完成 11,003） · 日均 2.61 只（同票 6 日冷却 + 红柱放大 + 高开1%放弃）</td></tr>
    <tr><td>30 日内摸到 +8%</td><td><b>65.0%</b></td></tr>
    <tr><td>达标（摸 +8% 且不破 −15%）</td><td><b>54.0%</b></td></tr>
    <tr><td>+8% 止盈 / −15% 止损 / 30 日 胜率</td><td><b>64.92%</b></td></tr>
    <tr><td>均值 / 中位</td><td>+0.856% / +8.00%</td></tr>
    <tr><td>平均持有</td><td>14.8 天</td></tr>
    <tr><td>资金模拟（独立 $100k，槽位 26.5，每笔 3.8%）</td><td>年化 <b>7.71%</b>，最大回撤 <b>−40.7%</b></td></tr>
  </table>
</section>""",
"""<section>
  <h2>三、口径说明</h2>
  <ul>
    <li><b>“准确率”是路径口径</b>：66.3% 的票在 30 天内摸到过 +8%；按 +8% 止盈/30 日结算的胜率是 65.67%。</li>
    <li><b>35.8% 的票会在 30 天内触及 −15%</b>（就被止损），所以“不破 −15%”不是 100% 能保证的；达标率 54.3% 是这两件事同时成立的比例。</li>
    <li>资金模拟回撤 −34.4% 是“每天都满仓 1~3 只、不止盈就拿到 30 天”的结果；要压到 −15% 只能降低单笔仓位（约 1%/笔时回撤 −16%、年化约 3.7%）。</li>
    <li>与旧打分版对比：旧版 30 天摸 +8% 只有 37.8%、达标 36.3%；模型版 66.3% / 54.3%。</li>
  </ul>
</section>""",
"""<section>
  <h2>四、产物</h2>
  <ul>
    <li><code>output/每日精选_模型_信号.csv</code>（每天前 3，含概率）、<code>output/每日精选_最终.csv</code>（定稿：强 3 弱 1）</li>
    <li><code>output/每日精选_模型_汇总.csv</code>、<code>_模型_分档.csv</code></li>
    <li>脚本：<code>build_ml_dataset.py</code>（特征+标签）、<code>run_daily_model.py</code>（滚动训练+选股）、<code>build_daily_model_dashboard.py</code>（看板数据）</li>
  </ul>
</section>"""]

html = (HEAD
        + tab("v3", "V3 多头策略", V3, hidden=False)
        + tab("k7", "突破回踩 K7", K7, hidden=True)
        + tab("k6", "早晨之星", K6, hidden=True)
        + tab("d1", "D1 · MA60 突破回踩", D1, hidden=True)
        + tab("daily", "每日精选", DAILY, hidden=True)
        + TAIL)

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print(f"已生成 {OUT}  ({len(html.encode('utf-8'))/1024:.1f} KB)")
