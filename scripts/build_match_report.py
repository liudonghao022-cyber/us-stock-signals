# -*- coding: utf-8 -*-
"""生成《2026 形态匹配评级测试》HTML 报告。

数据: output/ainvest_shape_match_summary.json + output/ainvest_shape_match_2026.csv
口径: AInvest 八策略 SELECTED · securityType=ES（仅股票）· 固定持有 30 交易日（收益>0算胜，不设止盈止损、不扣费）
输出: output/2026形态匹配评级测试_20261228.html
"""
import base64
import io
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def tr(*cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def main():
    with open(os.path.join(BASE, "output", "ainvest_shape_match_summary.json"), encoding="utf-8") as f:
        S = json.load(f)
    df = pd.read_csv(os.path.join(BASE, "output", "ainvest_shape_match_2026.csv"))

    base = S["base_test_win"]
    rows = S["buckets2026"]
    fixed = S["fixed2026"]
    oos = S["oos"]
    strat = S["strat2026"]
    incr = S["incremental"]
    prof = S["profile"]
    dist26, disth = S["dist2026"], S["dist_hist"]
    cov = S["coverage"]
    mainm = S["main"]
    mwq = df["match_winrate"].quantile([0.1, 0.5, 0.9]).values * 100
    rq = df["ret30"].quantile([0.25, 0.5, 0.75]).values

    # ---------- 图1：五分位 匹配历史胜率 vs 2026 实际胜率 ----------
    xs = np.arange(len(rows))
    w = 0.38
    hist_w = [r["match_win"] for r in rows]
    act_w = [r["actual_win"] for r in rows]
    fig, ax = plt.subplots(figsize=(7.6, 3.2), dpi=150)
    b1 = ax.bar(xs - w / 2, hist_w, w, color="#94a3b8", label="匹配到的历史形态胜率")
    b2 = ax.bar(xs + w / 2, act_w, w, color="#2563eb", label="2026 信号实际胜率")
    ax.axhline(base, color="#111827", ls="--", lw=1.0, label=f"2026 基准 {base:.1f}%")
    for i, r in enumerate(rows):
        ax.text(i - w / 2, hist_w[i] + 0.5, f"{hist_w[i]:.1f}", ha="center", fontsize=7)
        ax.text(i + w / 2, act_w[i] + 0.5, f"{act_w[i]:.1f}", ha="center", fontsize=7, fontweight="bold")
    ax.set_xticks(xs)
    ax.set_xticklabels(["Q1 最低\n(20%)", "Q2", "Q3", "Q4", "Q5 最高\n(20%)"], fontsize=8)
    ax.set_ylim(40, 66)
    ax.set_ylabel("固定持有 30 日胜率 %", fontsize=8)
    ax.set_title("2026 信号按「匹配到的历史形态胜率」分档：历史 vs 2026 实际", fontsize=10)
    ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=7, loc="upper left", ncol=3)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    fig1 = base64.b64encode(buf.getvalue()).decode("ascii")

    # ---------- 图2：逐年 基准 vs Q5 vs Q1 ----------
    years = [o["year"] for o in oos]
    yb = [o["base"] for o in oos]
    y5 = [o["q5"] for o in oos]
    y1 = [o["q1"] for o in oos]
    fig, ax = plt.subplots(figsize=(7.6, 3.0), dpi=150)
    x = np.arange(len(years))
    w2 = 0.26
    ax.bar(x - w2, yb, w2, color="#cbd5e1", label="当年基准")
    ax.bar(x, y5, w2, color="#2563eb", label="匹配分最高 20%（Q5）")
    ax.bar(x + w2, y1, w2, color="#ef4444", label="匹配分最低 20%（Q1）")
    for i in range(len(years)):
        ax.text(i - w2, yb[i] + 0.2, f"{yb[i]:.1f}", ha="center", fontsize=6.5)
        ax.text(i, y5[i] + 0.2, f"{y5[i]:.1f}", ha="center", fontsize=6.5)
        ax.text(i + w2, y1[i] + 0.2, f"{y1[i]:.1f}", ha="center", fontsize=6.5)
    ax.set_xticks(x)
    ax.set_xticklabels(years, fontsize=9)
    ax.set_ylim(44, 63)
    ax.set_ylabel("固定持有 30 日胜率 %", fontsize=8)
    ax.set_title("同一方法逐年时间外验证（参考=该年之前全部历史）", fontsize=10)
    ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=7, loc="upper left", ncol=3)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    fig2 = base64.b64encode(buf.getvalue()).decode("ascii")

    # ---------- 表格 ----------
    b_html = "".join(
        tr(r["label"], f"{r['n']:,}", f"{r['match_win']:.1f}%", f"{r['match_ret']:+.2f}%",
           f"<b>{r['actual_win']:.1f}%</b>", f"{r['actual_ret']:+.2f}%", f"{r['actual_med']:+.2f}%")
        for r in rows)
    f_html = "".join(
        tr(r["label"].replace("<", "&lt;"), f"{r['n']:,}", f"{r['match_win']:.1f}%", f"<b>{r['actual_win']:.1f}%</b>", f"{r['actual_ret']:+.2f}%")
        for r in fixed if r["n"])
    oos_html = "".join(
        tr(o["year"], f"{o['n']:,}", f"{o['base']:.1f}%", f"{o['auc_mw']:.3f}",
           f"{o['q5']:.1f}%", f"{o['q1']:.1f}%", f"{o['q5']-o['q1']:+.1f}pp",
           f"{o['q5']-o['base']:+.1f}pp", f"{o['q1']-o['base']:+.1f}pp")
        for o in oos)
    strat_html = "".join(
        tr(s["strategy"], f"{s['n']:,}", f"{s['base']:.1f}%", f"{s['match_win']:.1f}%", f"{s['auc']:.3f}")
        for s in sorted(strat, key=lambda x: -x["n"]))
    incr_html = "".join(
        tr(i["year"], f"{i['auc_mw']:.3f}", f"{i['auc_known']:.3f}", f"{i['auc_both']:.3f}")
        for i in incr)

    def nb_str(nbs):
        parts = []
        for n in nbs[:5]:
            parts.append(f"{n['tick']} {n['d']} <span class='{'good' if n['ret30'] > 0 else 'bad'}'>{n['ret30']:+.1f}%</span>")
        return "；".join(parts)

    ex_html = ""
    for e in S["examples"]:
        ex_html += (
            f"<tr><td>{'评级高' if e['side']=='高' else '评级低'}</td>"
            f"<td><b>{e['tick']}</b> {e['d']}</td><td>{e['strat']}</td>"
            f"<td>{e['match_win']:.1f}%</td>"
            f"<td class='{'good' if e['ret30']>0 else 'bad'}'>{e['ret30']:+.2f}%</td>"
            f"<td class='small' style='text-align:left'>{nb_str(e['neighbors'])}</td></tr>")

    # ---------- 文案数字 ----------
    d26, dh = S["main"], S["oos"][0]
    q1_24 = [o for o in oos if o["year"] == "2024"][0]
    oos_avg_auc = np.mean([o["auc_mw"] for o in oos if o["year"] != "2026"])
    oos_avg_spread = np.mean([o["q5"] - o["q1"] for o in oos if o["year"] != "2026"])
    q1_below = all(o["q1"] < o["base"] for o in oos)
    q5_ex = [o["q5"] - o["base"] for o in oos if o["year"] != "2026"]

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>2026 信号形态 · 历史形态匹配评级测试</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2430;line-height:1.65;padding:28px 20px 60px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{font-size:24px;font-weight:700}}
h2{{font-size:18px;margin:28px 0 10px;padding-left:10px;border-left:4px solid #2563eb}}
h3{{font-size:15px;margin:14px 0 6px}}
.sub{{color:#6b7280;font-size:13px;margin-top:6px}}
.card{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px 22px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.03)}}
.tldr{{background:linear-gradient(135deg,#eff6ff,#f8fafc);border-color:#bfdbfe}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:14px}}
.kpi{{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:12px;text-align:center}}
.kpi .v{{font-size:21px;font-weight:700;color:#2563eb}}
.kpi .l{{font-size:12px;color:#6b7280;margin-top:3px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}}
th,td{{padding:7px 8px;text-align:center;border-bottom:1px solid #eef0f3}}
th{{background:#f8fafc;color:#374151;font-weight:600}}
td:first-child,th:first-child{{text-align:left}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.good{{color:#059669;font-weight:600}} .bad{{color:#dc2626;font-weight:600}}
ul{{margin:8px 0 8px 20px}} li{{margin:5px 0;font-size:14px}}
img{{max-width:100%;border-radius:6px;border:1px solid #e5e7eb}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
.small{{font-size:12px;color:#6b7280}}
@media(max-width:800px){{.kpis{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body><div class="wrap">

<h1>2026 信号形态 → 历史形态「近邻匹配」评级测试</h1>
<div class="sub">AInvest 八策略 · 仅股票(securityType=ES) · 胜率=固定持有 30 交易日（entryDate 开盘买 → 第 30 日收盘卖，收益&gt;0 算胜，不设止盈止损）· 历史 &lt; 2026-01-01 · 生成于 2026-12-28</div>

<div class="card tldr">
  <b style="font-size:16px">结论先说（四个问题的直接回答）</b>
  <ul>
    <li><b>有没有匹配上？有。</b> 2026 年 4,169 条信号里 <b>{cov['share']:.1f}%</b> 能在历史 22,085 条信号中找到「很像」的形态（最近邻距离 ≤ 历史自测 95 分位 {cov['thr']:.2f}）。最近邻距离中位 {dist26['near_p50']:.2f}，历史自己找自己是 {disth['near_p50']:.2f}；到最近 200 个邻居的平均距离 {dist26['mean']:.2f} vs {disth['mean']:.2f} —— <b>都有先例，只是 2026 的形态整体比历史稍「新鲜」一点</b>。</li>
    <li><b>匹配上的历史形态收益如何？</b> 按「匹配到的历史胜率」分五档，最差档匹配的历史邻居胜率 <b>{rows[0]['match_win']:.1f}%</b>（均值 {rows[0]['match_ret']:+.2f}%），最好档 <b>{rows[-1]['match_win']:.1f}%</b>（均值 {rows[-1]['match_ret']:+.2f}%）。</li>
    <li><b>2026 信号自己收益如何？</b> 对应五档实际胜率 <b>{rows[0]['actual_win']:.1f}% → {rows[-1]['actual_win']:.1f}%</b>（整体 {base:.2f}%），AUC <b>{mainm['auc_mw']:.3f}</b>，Q5−Q1 = <b>{rows[-1]['actual_win']-rows[0]['actual_win']:+.1f}pp</b>；固定评级 A≥59% 档 <b>{fixed[-1]['actual_win']:.1f}%</b>、E&lt;50% 档 <b>{fixed[0]['actual_win']:.1f}%</b>。</li>
    <li><b>能当评级标准吗？只能当「弱排序 / 排雷」，不能当硬评级。</b> 同一方法放到 2023/2024/2025 时间外：AUC 只有 {', '.join(f"{o['auc_mw']:.3f}" for o in oos if o['year'] != '2026')}，Q5−Q1 只有 {', '.join(f"+{o['q5']-o['q1']:.1f}" for o in oos if o['year'] != '2026')}pp；<b>高分档没有稳定溢价</b>（Q5−基准 {', '.join(f"{v:+.1f}" for v in q5_ex)}pp）。稳定的是<b>最低 20% 档 4 年全部跑输基准</b>（{', '.join(f"{o['q1']-o['base']:+.1f}" for o in oos)}pp）→ 可以降权/排雷，但别指望靠它选出赢家。</li>
    <li><b>相对已知因子几乎没有增量</b>：它的信息基本就是「低波动 + 筹码集中」的反面 —— 合并进 <code>-ATR + 筹码主峰</code> 后 AUC 只多 {incr[-1]['auc_both']-incr[-1]['auc_known']:+.3f}（2024 年还 −{incr[0]['auc_known']-incr[0]['auc_both']:.3f}）。</li>
  </ul>
  <div class="kpis">
    <div class="kpi"><div class="v">{base:.1f}%</div><div class="l">2026 基准胜率 · n={S['n_test']:,}</div></div>
    <div class="kpi"><div class="v">{rows[-1]['actual_win']:.1f}%</div><div class="l">高分组 Q5（2026）</div></div>
    <div class="kpi"><div class="v">{rows[0]['actual_win']:.1f}%</div><div class="l">低分组 Q1（2026）</div></div>
    <div class="kpi"><div class="v">{oos_avg_auc:.3f}</div><div class="l">2023-25 时间外平均 AUC</div></div>
  </div>
</div>

<div class="card note">
  <b>口径</b>：AInvest 八策略 <code>status=SELECTED</code> 且 <code>securityType=ES</code>；2021-01-04~2026-11-04 有完整 30 交易日结果共 {S['n_hist']+S['n_test']:,} 条（历史 {S['n_hist']:,} / 2026 {S['n_test']:,}）。2026 年 11-05 之后 625 条信号未满 30 个交易日，剔除。<br>
  <b>方法</b>：每条信号取信号日 <b>30 个形态特征</b>（24 个量价：涨幅/实体/上下影/跳空/收盘位置/量比/5·20·60日涨幅/距MA20·60·200/均线斜率/60日与52周位置/距60日高点/ATR20/波动率/MACD柱；6 个筹码：峰数/主峰占比/70%宽度/90%宽度/获利盘/现价与90%上沿距离），在历史上做 1%/99% 缩尾 + z-score，算欧氏距离，<b>找最近的 200 个历史信号当「匹配上的历史形态」</b>；匹配胜率 = 这 200 个邻居的 30 日胜率，匹配均值 = 邻居的 ret30 均值。
</div>

<h2>一、有没有匹配上的？—— 匹配距离与覆盖率</h2>
<div class="card">
<table>
<tr><th>距离指标（30 维形态空间）</th><th>2026 信号（n={S['n_test']:,}）</th><th>历史自测（抽 1,500 条互相找）</th></tr>
<tr><td>到最近 200 个邻居的平均距离</td><td>{dist26['mean']:.2f}</td><td>{disth['mean']:.2f}</td></tr>
<tr><td>平均距离 P10 / P50 / P90</td><td>{dist26['p10']:.2f} / {dist26['p50']:.2f} / {dist26['p90']:.2f}</td><td>{disth['p10']:.2f} / {disth['p50']:.2f} / {disth['p90']:.2f}</td></tr>
<tr><td>最近邻距离 P50</td><td>{dist26['near_p50']:.2f}</td><td>{disth['near_p50']:.2f}</td></tr>
<tr><td>最近邻距离 ≤ 历史自测 95 分位（{cov['thr']:.2f}）占比</td><td><b>{cov['share']:.1f}%</b></td><td>95%（定义）</td></tr>
</table>
<p class="small" style="margin-top:8px">读法：距离越小=越像。2026 信号每条匹配到的 200 个历史邻居里，匹配胜率分布 P10 {mwq[0]:.1f}% / 中位 {mwq[1]:.1f}% / P90 {mwq[2]:.1f}%。约 9.6% 的 2026 信号最近邻距离超过 {cov['thr']:.2f}，属于历史里没怎么见过的「新形态」。</p>
</div>

<h2>二、核心结果：按「匹配到的历史胜率」分五档（2026）</h2>
<div class="card">
<table>
<tr><th>档位（按匹配胜率）</th><th>2026 条数</th><th>匹配到的历史形态胜率</th><th>匹配到的历史均值</th><th>2026 实际胜率</th><th>2026 均值</th><th>2026 中位</th></tr>
{b_html}
</table>
<img style="margin-top:10px" src="data:image/png;base64,{fig1}" alt="五分位对照">
<p class="small" style="margin-top:8px">五档单调性大体成立（Q1→Q5：{rows[0]['actual_win']:.1f}% → {rows[-1]['actual_win']:.1f}%），但 Q2/Q3/Q4 挤在 {min(r['actual_win'] for r in rows[1:4]):.1f}~{max(r['actual_win'] for r in rows[1:4]):.1f}%，只有 Q5 和 Q1 拉开了。均值上 Q4 还低于 Q3（{rows[3]['actual_ret']:+.2f}% vs {rows[2]['actual_ret']:+.2f}%），Q5 的均值 {rows[-1]['actual_ret']:+.2f}% 高于整体 {S['base_test_ret']:+.2f}%。</p>
</div>

<h2>三、如果做成评级：固定阈值五档（A~E）</h2>
<div class="card">
<table>
<tr><th>评级（匹配胜率阈值）</th><th>2026 条数</th><th>匹配到的历史胜率</th><th>2026 实际胜率</th><th>2026 均值</th></tr>
{f_html}
</table>
<p class="small" style="margin-top:8px">2026 单独看：A 档 {fixed[-1]['actual_win']:.1f}%、E 档 {fixed[0]['actual_win']:.1f}%，差 {fixed[-1]['actual_win']-fixed[0]['actual_win']:.1f}pp，方向对、梯度也算顺（B/C 两档几乎一样 {fixed[3]['actual_win']:.1f}% vs {fixed[2]['actual_win']:.1f}%）。问题是这个梯度能不能复现 —— 见下一节。</p>
</div>

<h2>四、稳定性：同一套方法放到 2023 / 2024 / 2025 / 2026</h2>
<div class="card">
<table>
<tr><th>年份</th><th>条数</th><th>当年基准胜率</th><th>AUC</th><th>Q5 胜率</th><th>Q1 胜率</th><th>Q5−Q1</th><th>Q5−基准</th><th>Q1−基准</th></tr>
{oos_html}
</table>
<img style="margin-top:10px" src="data:image/png;base64,{fig2}" alt="逐年稳定性">
<p class="small" style="margin-top:8px">2023-2025 平均 AUC {oos_avg_auc:.3f}、平均 Q5−Q1 {oos_avg_spread:+.1f}pp；2026 的 AUC {mainm['auc_mw']:.3f} / Q5−Q1 {rows[-1]['actual_win']-rows[0]['actual_win']:+.1f}pp 是四年里最好的。<b>低分档 4 年全部低于基准</b>，但幅度只有 {min(o['q1']-o['base'] for o in oos):+.1f}~{max(o['q1']-o['base'] for o in oos):+.1f}pp；高分档在 2023-2025 只有 {min(q5_ex):+.1f}~{max(q5_ex):+.1f}pp，基本是噪声。</p>
</div>

<h2>五、分策略 & 相对已知因子有没有增量</h2>
<div class="card">
<h3>2026 各策略内（匹配胜率对胜负的区分）</h3>
<table>
<tr><th>策略</th><th>2026 条数</th><th>基准胜率</th><th>平均匹配胜率</th><th>AUC</th></tr>
{strat_html}
</table>
<p class="small" style="margin-top:6px">只有 select_shape（n=155）、smc_pullback、liquidity_sweep 略高于 0.5；high_win_rate_combo、smc_hug 基本无区分。同策略内匹配结果类似（0.44~0.57）。</p>
<h3 style="margin-top:16px">增量检验：把匹配胜率加到已知因子之上</h3>
<table>
<tr><th>年份</th><th>匹配胜率 单独 AUC</th><th>-ATR20 + 筹码主峰 秩和 AUC</th><th>三者合并 AUC</th></tr>
{incr_html}
</table>
<p class="small" style="margin-top:6px">匹配胜率本身能区分（0.51~0.53），但和「低波 + 筹码集中」高度重叠：合并后只多 0.003~0.004，2024 年还掉了 0.006。<b>它不是一个新的独立因子，是已有因子的另一种包装。</b></p>
</div>

<h2>六、匹配分最低/最高的形态长什么样</h2>
<div class="card">
<table>
<tr><th></th><th>ATR20</th><th>当日振幅</th><th>当日涨幅</th><th>60日涨幅</th><th>筹码主峰</th><th>70%宽度</th><th>20日波动率</th></tr>
<tr><td>匹配分最低 20%</td><td>{prof['atr20_pct']['low']:.2f}%</td><td>{prof['range_pct']['low']:.2f}%</td><td>{prof['pct']['low']:+.2f}%</td><td>{prof['r60']['low']:+.1f}%</td><td>{prof['chip_main_share']['low']:.1%}</td><td>{prof['chip_width70']['low']:.1%}</td><td>{prof['vol20']['low']:.2f}%</td></tr>
<tr><td>匹配分最高 20%</td><td>{prof['atr20_pct']['high']:.2f}%</td><td>{prof['range_pct']['high']:.2f}%</td><td>{prof['pct']['high']:+.2f}%</td><td>{prof['r60']['high']:+.1f}%</td><td>{prof['chip_main_share']['high']:.1%}</td><td>{prof['chip_width70']['high']:.1%}</td><td>{prof['vol20']['high']:.2f}%</td></tr>
<tr><td>2026 全部</td><td>{prof['atr20_pct']['all']:.2f}%</td><td>{prof['range_pct']['all']:.2f}%</td><td>{prof['pct']['all']:+.2f}%</td><td>{prof['r60']['all']:+.1f}%</td><td>{prof['chip_main_share']['all']:.1%}</td><td>{prof['chip_width70']['all']:.1%}</td><td>{prof['vol20']['all']:.2f}%</td></tr>
</table>
<p class="small" style="margin-top:6px">低分档 = 高波动、大阳线追涨、筹码散（ATR {prof['atr20_pct']['low']:.2f}% vs {prof['atr20_pct']['high']:.2f}%，主峰 {prof['chip_main_share']['low']:.1%} vs {prof['chip_main_share']['high']:.1%}）；它们的邻居多是 2022 年 1 月、2022 年 9 月那种下跌途中的形态 —— 匹配到的历史收益自然差。</p>
</div>

<h2>七、样例：高评级与低评级，匹配到的是谁</h2>
<div class="card">
<table>
<tr><th></th><th>2026 信号</th><th>策略</th><th>匹配胜率</th><th>2026 收益</th><th>最近 5 个历史邻居（信号日 · 30日收益）</th></tr>
{ex_html}
</table>
<p class="small" style="margin-top:6px">高评级的 2026 信号也会亏（KNF −3.4%、SNA −0.9%、CRS −21.0%），低评级的也有大赚（MTSI +24.1%、RHLD +11.8%）—— 概率游戏，不是确定性。</p>
</div>

<h2>八、结论：这形态评级有没有可利用性？</h2>
<div class="card">
<ul>
  <li><b>当「独立评级标准 / 硬过滤」：不行。</b> 整体 AUC 0.53（很弱），时间外 0.51；Q5−Q1 时间外平均 {oos_avg_spread:+.1f}pp；高分组在 2023-2025 相对基准只有 {', '.join(f"{v:+.1f}" for v in q5_ex)}pp，等于没有。</li>
  <li><b>当「同一天多信号的排序键」：勉强可以。</b> 2026 年 Q5 比基准高 {rows[-1]['actual_win']-base:+.1f}pp（{rows[-1]['actual_win']:.1f}% vs {base:.1f}%），但时间外只高 +0.4pp 左右；顺序大致对（Q1&lt;Q3&lt;Q5），别期望太高。</li>
  <li><b>当「排雷 / 降权」：可用，且是它唯一稳定的部分。</b> 匹配胜率最低 20% 的档 4 年全部低于基准（{', '.join(f"{o['q1']-o['base']:+.1f}" for o in oos)}pp，平均 {np.mean([o['q1']-o['base'] for o in oos]):+.1f}pp）→ 把这部分降权或直接剔除，能稳定去掉一批偏弱的信号（代价是砍掉 20% 的样本）。</li>
  <li><b>本质 = 已知因子的反包装。</b> 低分档画像（高波动、追涨、筹码散）就是之前找到的「低波 + 筹码集中」的反面；合并进这两个因子后 AUC 只从 {incr[-1]['auc_known']:.3f} 到 {incr[-1]['auc_both']:.3f}。所以如果要落地，直接加 ATR20 与筹码主峰两个软条件更简单、可解释。</li>
</ul>
<p class="small" style="margin-top:6px">建议用法（如果一定要用）：<code>rating = 匹配胜率</code>，A≥59 / B 56~59 / C 53~56 / D 50~53 / E&lt;50；<b>只用来把 E 档（约 23% 信号）降权或剔除</b>，A 档不要单独加仓；不要把它当唯一条件或唯一排序键，与策略、ATR、筹码一起用。</p>
</div>

<div class="card note">
<b>注意</b>：① 匹配用的是 30 维形态空间，维度高、距离会被大量弱特征稀释 —— 换特征/换 k 结果会变，但量级差不多（k=50~400、去筹码 AUC 0.504~0.529）。② 2026 只统计到 11-04（满 30 日），之后 625 条未计；2026 年 Q5−Q1 明显好于 2023-2025 三年，不排除是 2026 年风格（低波占优）带来的运气。③ 收益为不扣费毛收益；胜负只看 ret30&gt;0，未考虑止盈止损。④ 匹配到的「历史形态」= 最近 200 个历史信号（全部策略混在一起）；按同策略匹配结论不变。
</div>

</div></body></html>"""

    out = os.path.join(BASE, "output", "2026形态匹配评级测试_20261228.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("saved", out, len(html))


if __name__ == "__main__":
    main()
