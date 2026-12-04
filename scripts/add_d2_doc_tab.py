# -*- coding: utf-8 -*-
"""往 dashboard/条件说明.html 里插入 D2（MA60 缠绕）标签页。

幂等：已存在 tab-d2 就直接退出。
"""
import io
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP = os.path.join(BASE, "dashboard", "条件说明.html")

TAB_BTN = ('<button class="tab" data-tab="d2">D2 MA60 缠绕（日均 4.4 条）</button>')

SEC = '''<div id="tab-d2" style="display:none">
<main>
<section>
  <h2>D2 · MA60 缠绕突破<span class="k">A 股策略的美股复刻</span></h2>
  <div class="info">
    <b>选的是「贴着 60 日线磨了很久、刚刚站上去」的票。</b><br>
    近 10 个交易日里至少 7 天在 MA60 上下 3% 内来回磨，最近 2 天收盘站上 MA60、且不超 5%（不追高），
    同时 C &gt; MA60 &gt; MA120。<br>
    每天按总分取前 5 只，<b>次日开盘买入</b>（高开 ≥ 3% 放弃），止盈 <b>+8%</b> / 止损 <b>−15%</b> / 持满 30 日。<br>
    实测：<b>22,030 条 · 4,992 个交易日 · 1,833 只股票</b>（2006-01 ~ 2026-12），
    <b>日均 4.4 条</b>，2010 年后 <b>97.2% 的交易日都有信号</b>。
  </div>
</section>
<section>
  <h2>一、怎么选</h2>
  <table>
    <tr><th style="width:130px">环节</th><th>规则</th></tr>
    <tr><td>① 缠绕</td><td>近 10 个交易日里 <code>|C/MA60 − 1| ≤ 3%</code> 的天数 <b>≥ 7 天</b>（磨得够久）</td></tr>
    <tr><td>② 站上</td><td>最近 <b>2 个交易日</b>收盘都在 MA60 上方</td></tr>
    <tr><td>③ 不追高</td><td>最近 2 日 <code>C/MA60 − 1 ≤ 5%</code>（离均线太远说明已经冲出去了）</td></tr>
    <tr><td>④ 区间</td><td><code>C &gt; MA60 &gt; MA120</code>（短期在上、长期趋势没坏）</td></tr>
    <tr><td>⑤ 干净</td><td>60 日涨幅 ≤ 40%、股价 ≥ $5、20 日日均成交额 ≥ $2,000 万、上市 ≥ 252 根 K 线、当日涨跌幅 &lt; 30%</td></tr>
    <tr><td>⑥ 冷却</td><td>同一只票 <b>10 个交易日内只报一次</b></td></tr>
    <tr><td>排序</td><td>总分 100 = 缠绕 30 + 贴线 25 + 缩量 15 + 位置 15 + 趋势 15，<b>每日取前 5</b></td></tr>
    <tr><td>入场</td><td>信号日之后的<b>下一个交易日开盘</b>；<b>高开 ≥ 3% 放弃</b></td></tr>
    <tr><td>出场</td><td>+8% 止盈 / −15% 硬止损 / 持满 30 日到期；止损优先于止盈判断</td></tr>
  </table>
  <div class="warn">
    <b>和 A 股原版对不齐的两条：</b>A 股的「换手率 ≤ 5%」需要流通股本，美股拿不到，用成交额下限替代；
    「非一字 / 非停牌」用 <code>|当日涨跌幅| &lt; 30%</code> 替代。其余条件逐条对应。
  </div>
</section>
<section>
  <h2>二、结果（22,030 条，2006-01 ~ 2026-12）</h2>
  <table>
    <tr><th>版本</th><th>胜率</th><th>每笔均值</th><th>中位</th><th>平均持有</th><th>年化(零成本)</th><th>年化(含 0.3% 成本)</th><th>回撤</th></tr>
    <tr><td><b>TP8 / SL−15</b>（A 股原口径）</td><td><b>61.0%</b></td><td>+0.99%</td><td>+2.15%</td><td>24.1 天</td><td>8.81%</td><td><b>5.86%</b></td><td>−29.8%</td></tr>
    <tr><td>TP6 / SL−15</td><td>64.4%</td><td>+0.88%</td><td>+3.80%</td><td>21.4 天</td><td>7.56%</td><td>4.64%</td><td>−29.0%</td></tr>
    <tr><td>TP5 / SL−12</td><td><b>66.4%</b></td><td>+0.74%</td><td>+5.00%</td><td>18.9 天</td><td>5.62%</td><td>2.96%</td><td>−24.7%</td></tr>
  </table>
  <p style="color:#6b7280;font-size:13px">
    资金口径：本金 10 万，每笔 = 净值 × 1%，现金不足跳过，同一天先平后开。
    <b>这是简化模拟</b>：只在开 / 平仓日结算，不做逐日盯市，回撤会偏小 3~5 个百分点。
    出场分布（TP8）：止盈 7,403 / 止损 1,706 / 到期 12,815（到期那批均值 −1.02%、胜率 46.6%）。
  </p>
</section>
<section>
  <h2>三、信号密度（这是 D2 最大的价值）</h2>
  <table>
    <tr><th>指标</th><th>每日精选</th><th>D2</th><th>合并</th></tr>
    <tr><td>信号数</td><td>11,841</td><td><b>22,030</b></td><td>33,871</td></tr>
    <tr><td>日均</td><td>3.0 条</td><td><b>4.4 条</b></td><td>7.4 条</td></tr>
    <tr><td>覆盖交易日（全样本）</td><td>74.0%</td><td><b>94.9%</b></td><td><b>96.5%</b></td></tr>
    <tr><td>覆盖交易日（2010 后）</td><td>89.2%</td><td><b>97.2%</b></td><td><b>98.7%</b></td></tr>
    <tr><td>胜率</td><td>51.9%</td><td><b>61.0%</b></td><td>57.8%</td></tr>
    <tr><td>每笔均值</td><td>+0.67%</td><td><b>+0.99%</b></td><td>+0.88%</td></tr>
  </table>
  <p style="color:#6b7280;font-size:13px">缺的 182 天集中在 2006–2007（股票池只有几百只），2010 年后基本每天都有。</p>
</section>
<section>
  <h2>四、分年（TP8，2010 后）</h2>
  <table>
    <tr><th>年份</th><th>条数</th><th>胜率</th><th>均值</th></tr>
    <tr><td>2019</td><td>1,192</td><td>65.4%</td><td>+1.88%</td></tr>
    <tr><td>2020</td><td>880</td><td>62.4%</td><td>+0.81%</td></tr>
    <tr><td>2021</td><td>1,205</td><td>64.6%</td><td>+1.74%</td></tr>
    <tr><td>2022</td><td>933</td><td>55.7%</td><td><b>−0.09%</b></td></tr>
    <tr><td>2023</td><td>1,175</td><td>57.0%</td><td>+0.68%</td></tr>
    <tr><td>2024</td><td>1,211</td><td>64.3%</td><td>+1.81%</td></tr>
    <tr><td>2025</td><td>1,171</td><td>54.7%</td><td><b>−0.32%</b></td></tr>
    <tr><td>2026</td><td>1,014</td><td>59.1%</td><td>+0.74%</td></tr>
  </table>
  <p style="color:#6b7280;font-size:13px">2022、2025 是负年，其余为正。没有哪一年是「全胜」。</p>
</section>
<section>
  <h2>五、必须知道的四件事</h2>
  <ul>
    <li><b>胜率能从 51.9% 提到 61.0%（TP8）或 66.4%（TP5）</b>，代价是每笔均值从 +0.99% 降到 +0.74%。</li>
    <li><b>信号密度大幅提升</b>：日均 4.4 条、2010 后覆盖 97.2%，与每日精选合并后 98.7%，基本每天都有票可选。</li>
    <li><b>但含 0.3% 成本后年化只有 2.96%~5.86%</b>，仍跑输标普 500 同期的 13.69%。</li>
    <li><b>胜率和收益是同一个旋钮的两端</b>：止盈越近胜率越高、期望越低。不存在「又高胜率又高收益」的参数。</li>
  </ul>
</section>
<section>
  <h2>六、复现</h2>
  <pre>python scripts/build_d2_ma60_hug.py                    # TP8 / SL-15
python scripts/build_d2_ma60_hug.py --tp=6 --sl=-15    # TP6
python scripts/build_d2_ma60_hug.py --tp=5 --sl=-12    # TP5
python scripts/build_d2_dashboard.py                   # 转成看板数据
python scripts/research/sim_d2.py "D2_MA60缠绕_信号.csv" --fee=0.3</pre>
</section>
</main>
</div>
'''


def main():
    with io.open(FP, encoding="utf-8") as f:
        h = f.read()
    if 'id="tab-d2"' in h:
        print("已存在 tab-d2，跳过")
        return
    nl = "\r\n" if "\r\n" in h else "\n"

    # 1) 标签按钮
    anchor = '<button class="tab" data-tab="daily">每日精选（每天 1~3 只）</button>'
    if anchor not in h:
        raise SystemExit("找不到 daily 标签按钮")
    h = h.replace(anchor, anchor + nl + TAB_BTN, 1)

    # 2) 章节内容：插在最后一个 </main>+</div> 之后
    tail = "</main>" + nl + "</div>" + nl
    idx = h.rfind(tail)
    if idx < 0:
        raise SystemExit("找不到 tab 结尾")
    body = SEC.replace("\n", nl)
    h = h[:idx + len(tail)] + body + h[idx + len(tail):]

    # 3) showTab 数组 + hash 判断
    h = h.replace('["v3", "k7", "k6", "d1", "daily"].forEach',
                  '["v3", "k7", "k6", "d1", "daily", "d2"].forEach', 1)
    h = h.replace('if (h === "k6" || h === "k7" || h === "d1" || h === "daily") showTab(h);',
                  'if (["k6","k7","d1","daily","d2"].includes(h)) showTab(h);', 1)

    with io.open(FP, "w", encoding="utf-8", newline="") as f:
        f.write(h)
    print("已写入 tab-d2：", FP, os.path.getsize(FP), "bytes")


if __name__ == "__main__":
    main()
