# -*- coding: utf-8 -*-
"""生成《形态匹配预测对账（严格历史池）》HTML 报告。

数据：output/ainvest_shape_predict_summary.json + output/ainvest_shape_predict.csv
输出：output/形态匹配预测_上涨概率与成功涨幅_20261229.html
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


def fig_b64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    with open(os.path.join(BASE, "output", "ainvest_shape_predict_summary.json"), encoding="utf-8") as f:
        S = json.load(f)
    p = pd.read_csv(os.path.join(BASE, "output", "ainvest_shape_predict.csv"))
    p = p[p.pred_win_w.notna()].copy()
    p["win"] = (p.ret30 > 0).astype(int)
    p["year"] = p.signalDate.str[:4]

    s26 = S["2026"]
    sall = S["2023_2026"]

    # ---------- 逐年 Q1->Q5 表（从逐条数据算） ----------
    yr_rows = []
    for yr in ["2022", "2023", "2024", "2025", "2026"]:
        d = p[p.year == yr].copy()
        d["q"] = pd.qcut(d.pred_win_w.rank(method="first"), 5, labels=False)
        g = d.groupby("q").agg(pred=("pred_win_w", "mean"), win=("win", "mean"))
        d["qg"] = pd.qcut(d.pred_gain_w.rank(method="first"), 5, labels=False)
        gg = d.groupby("qg").agg(pred=("pred_gain_w", "mean"), actgain=("ret30", lambda x: x[x > 0].mean()),
                                 allret=("ret30", "mean"), win=("win", "mean"))
        yr_rows.append(dict(
            year=yr, n=len(d), base=d.win.mean() * 100,
            pw1=g.pred.iloc[0] * 100, pw5=g.pred.iloc[-1] * 100,
            aw1=g.win.iloc[0] * 100, aw5=g.win.iloc[-1] * 100,
            pg1=gg.pred.iloc[0], pg5=gg.pred.iloc[-1],
            ag1=gg.actgain.iloc[0], ag5=gg.actgain.iloc[-1],
            ar1=gg.allret.iloc[0], ar5=gg.allret.iloc[-1],
        ))

    # ---------- 图1：2026 按预测上涨概率五分位 ----------
    wb = s26["win_buckets"]
    xs = np.arange(len(wb))
    fig, ax = plt.subplots(figsize=(7.6, 3.1), dpi=150)
    w = 0.38
    ax.bar(xs - w / 2, [b["pred_win"] for b in wb], w, color="#94a3b8", label="预测上涨概率（邻居胜率）")
    ax.bar(xs + w / 2, [b["act_win"] for b in wb], w, color="#2563eb", label="2026 实际胜率")
    ax.axhline(s26["base_win"], color="#111827", ls="--", lw=1.0, label=f"2026 基准 {s26['base_win']:.1f}%")
    for i, b in enumerate(wb):
        ax.text(i - w / 2, b["pred_win"] + 0.5, f"{b['pred_win']:.1f}", ha="center", fontsize=7)
        ax.text(i + w / 2, b["act_win"] + 0.5, f"{b['act_win']:.1f}", ha="center", fontsize=7, fontweight="bold")
    ax.set_xticks(xs)
    ax.set_xticklabels(["Q1 预测最低\n(20%)", "Q2", "Q3", "Q4", "Q5 预测最高\n(20%)"], fontsize=8)
    ax.set_ylim(40, 64)
    ax.set_ylabel("固定持有 30 日胜率 %", fontsize=8)
    ax.set_title("2026 信号按「匹配邻居胜率」分档：预测 vs 实际（越涨越跌）", fontsize=10)
    ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=7, loc="upper left", ncol=2)
    fig.tight_layout()
    fig1 = fig_b64(fig)

    # ---------- 图2：2026 按预测成功涨幅五分位 ----------
    gb = s26["gain_buckets"]
    fig, ax = plt.subplots(figsize=(7.6, 3.1), dpi=150)
    ax.bar(xs - w / 2, [b["pred_gain"] for b in gb], w, color="#94a3b8", label="预测成功时涨幅（上涨邻居加权均值）")
    ax.bar(xs + w / 2, [b["act_gain"] for b in gb], w, color="#059669", label="2026 实际赢家平均涨幅")
    for i, b in enumerate(gb):
        ax.text(i - w / 2, b["pred_gain"] + 0.15, f"{b['pred_gain']:.1f}", ha="center", fontsize=7)
        ax.text(i + w / 2, b["act_gain"] + 0.15, f"{b['act_gain']:.1f}", ha="center", fontsize=7, fontweight="bold")
    ax.set_xticks(xs)
    ax.set_xticklabels(["Q1 预测最低\n(20%)", "Q2", "Q3", "Q4", "Q5 预测最高\n(20%)"], fontsize=8)
    ax.set_ylim(0, 15)
    ax.set_ylabel("平均涨幅 %", fontsize=8)
    ax.set_title("2026 信号按「预测成功涨幅」分档：预测 vs 实际赢家均值（方向对、幅度被撑大）", fontsize=10)
    ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=7, loc="upper left", ncol=2)
    fig.tight_layout()
    fig2 = fig_b64(fig)

    # ---------- 表格 HTML ----------
    def wb_html(rows):
        return "".join(
            tr(f"Q{r['q']}" + (" 最低" if r["q"] == 1 else " 最高" if r["q"] == 5 else ""),
               f"{r['n']:,}", f"{r['pred_win']:.1f}%", f"<b>{r['act_win']:.1f}%</b>",
               f"{r['act_ret']:+.2f}%", f"{r['pred_gain']:.1f}%", f"{r['act_gain']:+.1f}%")
            for r in rows)

    def gb_html(rows):
        return "".join(
            tr(f"Q{r['q']}" + (" 最低" if r["q"] == 1 else " 最高" if r["q"] == 5 else ""),
               f"{r['n']:,}", f"{r['pred_gain']:.1f}%", f"<b>{r['act_gain']:+.1f}%</b>",
               f"{r['act_gain_med']:+.1f}%", f"{r['act_ret']:+.2f}%", f"{r['act_win']:.1f}%")
            for r in rows)

    win26, winall = wb_html(wb), wb_html(sall["win_buckets"])
    gain26, gainall = gb_html(gb), gb_html(sall["gain_buckets"])

    yr_html = "".join(
        tr(r["year"], f"{r['n']:,}",
           f"{r['pw1']:.1f}% → {r['pw5']:.1f}%", f"{r['aw1']:.1f}% → {r['aw5']:.1f}%",
           f"{r['pg1']:.1f}% → {r['pg5']:.1f}%", f"{r['ag1']:.1f}% → {r['ag5']:.1f}%",
           f"{r['ar1']:+.2f}% → {r['ar5']:+.2f}%")
        for r in yr_rows)

    byy = S["by_year"]
    met_html = "".join(
        tr(o["label"], f"{o['n']:,}", f"{o['base_win']:.2f}%", f"{o['pred_win_mean']:.2f}%",
           f"{o['auc_win']:.3f}", f"{o['brier']:.4f}", f"{o['brier_base']:.4f}",
           f"{o['act_gain_mean']:.2f}%", f"{o['pred_gain_mean']:.2f}%",
           f"{o['gain_mae_win']:.2f}", f"{o['gain_sp_win']:.3f}")
        for o in byy)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>形态匹配预测对账 · 上涨概率与成功涨幅（严格历史池）</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2430;line-height:1.65;padding:28px 20px 60px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{font-size:24px;font-weight:700}}
h2{{font-size:18px;margin:28px 0 10px;padding-left:10px;border-left:4px solid #2563eb}}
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

<h1>形态匹配预测对账：上涨概率 & 成功时涨幅（严格历史池）</h1>
<div class="sub">AInvest 八策略 · 仅股票(securityType=ES) · 固定持有 30 交易日（收益&gt;0 算胜，不设止盈止损、不扣费）· 匹配池 = 日期严格早于该信号的信号 · 生成于 2026-12-29</div>

<div class="card tldr">
  <b style="font-size:16px">结论先说</b>
  <ul>
    <li><b>① 上涨概率：不准，而且方向是反的。</b> 2026 年按预测概率分五档，预测最高 20% 实际胜率只有 <b>{wb[-1]['act_win']:.1f}%</b>，预测最低 20% 反而 <b>{wb[0]['act_win']:.1f}%</b>（整体 {s26['base_win']:.1f}%）；AUC <b>{s26['auc_win']:.3f}</b>，Brier {s26['brier']:.4f} 还差于「一律猜 54.1%」的 {s26['brier_base']:.4f}。2023-2026 合并 AUC <b>{sall['auc_win']:.3f}</b>，2022-2026 五年里 Q1→Q5 的实际胜率全部向下（{'; '.join(f"{r['year']}: {r['aw1']:.1f}%→{r['aw5']:.1f}%" for r in yr_rows)}）。→ <b>不能用来预测涨不涨。</b></li>
    <li><b>② 成功时涨幅：整体量级对得上，但只能当弱排序，不能当具体预期。</b> 2026 整体预测赢时涨 <b>{s26['pred_gain_mean']:.2f}%</b> vs 实际赢家平均 <b>{s26['act_gain_mean']:.2f}%</b>（差 {s26['gain_bias_win']:.2f}pp）；按预测分五档，预测 {gb[0]['pred_gain']:.1f}%→{gb[-1]['pred_gain']:.1f}%（跨 {gb[-1]['pred_gain']-gb[0]['pred_gain']:.1f}pp），实际赢家只有 {gb[0]['act_gain']:.1f}%→{gb[-1]['act_gain']:.1f}%（跨 {gb[-1]['act_gain']-gb[0]['act_gain']:.1f}pp）——<b>差距被放大了 3~4 倍</b>；MAE {s26['gain_mae_win']:.2f}pp（直接猜实际均值是 8.26pp）。不过预测高档的整体均值 {gb[0]['act_ret']:+.2f}% → {gb[-1]['act_ret']:+.2f}%、胜率 {gb[0]['act_win']:.1f}% → {gb[-1]['act_win']:.1f}%，2023-2026 合并也单调（全体 {sall['gain_buckets'][0]['act_ret']:+.2f}% → {sall['gain_buckets'][-1]['act_ret']:+.2f}%）；2024 年例外（赢家 8.3%→9.0%、全体 1.63%→1.49%，基本平）。→ <b>可以用于「同一天多信号挑更可能大涨的」，别拿预测值当预期收益或仓位依据。</b></li>
  </ul>
  <div class="kpis">
    <div class="kpi"><div class="v">{s26['base_win']:.1f}%</div><div class="l">2026 实际基准胜率 · n={s26['n']:,}</div></div>
    <div class="kpi"><div class="v">{s26['pred_win_mean']:.1f}%</div><div class="l">2026 预测胜率均值（对得上）</div></div>
    <div class="kpi"><div class="v">{s26['auc_win']:.3f}</div><div class="l">预测胜率 AUC（&lt;0.5 反向）</div></div>
    <div class="kpi"><div class="v">{s26['pred_gain_mean']:.2f}%</div><div class="l">预测成功涨幅均值（实际 {s26['act_gain_mean']:.2f}%）</div></div>
  </div>
</div>

<div class="card note">
<b>口径</b>：AInvest 八策略 <code>status=SELECTED</code> 且 <code>securityType=ES</code>，2021-01-04~2026-11-04 有完整 30 交易日结果共 26,254 条（2026 至 11-04 共 4,169 条；11-05 后 625 条未满 30 日未计）。<br>
<b>池子（严格 walk-forward）</b>：对每一条信号，只用<b>日期严格早于它</b>的全部历史信号做参考池（同日信号不互相参考，2026 年内的早先信号也可被后面的信号参考）；2022-01-01 起可评测（此前池子不足 500 条）。<br>
<b>形态</b>：信号日前 25 根日 K 复权收盘价累计对数收益路径，z-score 后算 Pearson 相关作匹配度；取最像的 <b>k=200</b> 个历史信号。权重 = 相似度平方（与等权结果几乎一样：预测胜率均值 53.77% 对 53.77%，预测涨幅相关 0.999）。<br>
<b>预测 1</b>：上涨概率 = 这 200 个邻居中 30 日上涨的加权比例。<b>预测 2</b>：成功时涨幅 = 邻居中<b>上涨信号</b>的 30 日收益率加权平均。
</div>

<h2>一、预测上涨概率 vs 实际胜率</h2>
<div class="card">
  <h3>2026 年（n={s26['n']:,}）按预测概率五分位</h3>
  <table>
    <tr><th>档位</th><th>条数</th><th>预测上涨概率</th><th>实际胜率</th><th>实际均值</th><th>预测成功涨幅</th><th>实际赢家均值</th></tr>
    {win26}
  </table>
  <p class="small" style="margin-top:6px">AUC {s26['auc_win']:.3f}（0.5 = 抛硬币，&lt;0.5 = 反向）；预测均值 {s26['pred_win_mean']:.2f}% 与实际 {s26['base_win']:.2f}% 接近只是「池子基准就是 54%」，逐条排序是反的。</p>
  <img src="data:image/png;base64,{fig1}" alt="fig1">
  <h3 style="margin-top:16px">2023-2026 合并（n={sall['n']:,}）</h3>
  <table>
    <tr><th>档位</th><th>条数</th><th>预测上涨概率</th><th>实际胜率</th><th>实际均值</th><th>预测成功涨幅</th><th>实际赢家均值</th></tr>
    {winall}
  </table>
  <p class="small" style="margin-top:6px">AUC {sall['auc_win']:.3f}；Q1 实际 {sall['win_buckets'][0]['act_win']:.1f}% → Q5 {sall['win_buckets'][-1]['act_win']:.1f}%。</p>
</div>

<h2>二、预测「成功时能涨多少」vs 实际赢家涨幅</h2>
<div class="card">
  <h3>2026 年按预测成功涨幅五分位</h3>
  <table>
    <tr><th>档位</th><th>条数</th><th>预测成功涨幅</th><th>实际赢家均值</th><th>实际赢家中位</th><th>实际全体均值</th><th>实际胜率</th></tr>
    {gain26}
  </table>
  <p class="small" style="margin-top:6px">预测 vs 实际赢家均值 Spearman 相关 {s26['gain_sp_win']:.3f}；预测均值 {s26['pred_gain_mean']:.2f}% vs 实际 {s26['act_gain_mean']:.2f}%；MAE {s26['gain_mae_win']:.2f}pp。</p>
  <img src="data:image/png;base64,{fig2}" alt="fig2">
  <h3 style="margin-top:16px">2023-2026 合并（n={sall['n']:,}）</h3>
  <table>
    <tr><th>档位</th><th>条数</th><th>预测成功涨幅</th><th>实际赢家均值</th><th>实际赢家中位</th><th>实际全体均值</th><th>实际胜率</th></tr>
    {gainall}
  </table>
  <p class="small" style="margin-top:6px">预测 vs 实际赢家均值 Spearman 相关 {sall['gain_sp_win']:.3f}；预测均值 {sall['pred_gain_mean']:.2f}% vs 实际 {sall['act_gain_mean']:.2f}%。</p>
</div>

<h2>三、逐年稳定性（2022-2026）</h2>
<div class="card">
  <h3>预测胜率 Q1→Q5 对应的实际胜率（五年全部向下）</h3>
  <table>
    <tr><th>年份</th><th>条数</th><th>预测胜率 Q1→Q5</th><th>实际胜率 Q1→Q5</th><th>预测涨幅 Q1→Q5</th><th>实际赢家均值 Q1→Q5</th><th>实际全体均值 Q1→Q5</th></tr>
    {yr_html}
  </table>
  <p class="small" style="margin-top:6px">① 预测胜率：5/5 年 Q1→Q5 实际胜率下降（方向稳定反向）。② 预测成功涨幅：4/5 年 Q1→Q5 的赢家均值与实际全体均值上行（2024 基本平），幅度都远小于预测的跨度。</p>
  <h3 style="margin-top:16px">逐年指标汇总</h3>
  <table>
    <tr><th>年份</th><th>条数</th><th>实际胜率</th><th>预测胜率均值</th><th>AUC</th><th>Brier</th><th>常数基准 Brier</th><th>实际赢家均值</th><th>预测成功涨幅均值</th><th>MAE(赢家)</th><th>Spearman(赢家)</th></tr>
    {met_html}
  </table>
  <p class="small" style="margin-top:6px">Brier 每一年都差于「直接猜当年实际胜率」的基准；AUC 0.48~0.51；预测成功涨幅均值与实际赢家均值很接近（差 0.2~0.9pp），但逐条排序只有 0.05~0.16 的弱相关。</p>
</div>

<h2>四、结论：这套做法有没有可利用性</h2>
<div class="card">
<ul>
  <li><b>上涨概率：不可用。</b> 预测越高实际越差（5 年一致），用它选「历史胜率高」的形态反而选到后面跑输的一批；AUC 0.48~0.49、Brier 比常数还差。别再花时间调 k、N 或加权方式——换口径也救不了方向错。</li>
  <li><b>成功时涨幅：可作弱排序，不可作预期收益。</b> 预测值与实际赢家均值整体差 ~1pp，但分档跨度为实际 3~4 倍，说明它「放大」了差异而不是精确预测；MAE 与常数基准相当。可用处：<b>同一天多条信号里，优先「预测成功涨幅」更高的 20%</b>（2026 实际胜率 {gb[-1]['act_win']:.1f}% vs 基准 {s26['base_win']:.1f}%，均值 {gb[-1]['act_ret']:+.2f}% vs {s26['base_ret']:+.2f}%；2023-2026 全体 {sall['gain_buckets'][-1]['act_ret']:+.2f}% vs {sall['gain_buckets'][0]['act_ret']:+.2f}%），注意 2024 年无效。</li>
  <li><b>不要用两者拼 EV。</b> 由于概率项本身无效，预测胜率×成功涨幅+(1−预测胜率)×失败跌幅 算出的 EV 与实际 EV 的 Spearman 为 {s26['ev_sp']:.3f}（2026），几乎零相关。</li>
  <li><b>如果只留一条：</b> 按「预测成功涨幅」排序，忽略「预测上涨概率」。</li>
</ul>
<p class="small" style="margin-top:6px">逐条明细：<code>output/ainvest_shape_predict.csv</code>（每条信号的 pred_win_w / pred_gain_w / 邻居数 / 实际 ret30）。脚本：<code>scripts/ainvest_shape_predict.py</code>。</p>
</div>

</div></body></html>"""

    out = os.path.join(BASE, "output", "形态匹配预测_上涨概率与成功涨幅_20261229.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("saved", out, len(html))


if __name__ == "__main__":
    main()
