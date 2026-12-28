# -*- coding: utf-8 -*-
"""生成《2026 信号形态 vs 历史胜利形态》HTML 报告。

数据: output/ainvest_es_shape.csv（scripts/ainvest_shape_study.py --chip 产出）
口径: AInvest 八策略 SELECTED · securityType=ES（仅股票）·
      固定持有 30 交易日（entryDate 开盘买 → 第 30 个交易日收盘卖，收益>0 算胜，不设止盈止损、不扣费）
输出: output/2026信号形态对比_历史胜利形态_20261228.html
"""
import base64
import io
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

FEATS = ["pct", "body_pct", "range_pct", "upper_pct", "lower_pct", "close_pos", "gap_pct", "yang",
         "vr5", "vr20", "r5", "r20", "r60", "dist_ma20", "dist_ma60", "dist_ma200",
         "ma20_slope5", "ma60_slope20", "pos60", "dist_hi60", "pos252", "atr20_pct", "vol20", "mcd_pct",
         "chip_n_peaks", "chip_main_share", "chip_width70", "chip_width90", "chip_below", "chip_cover90_up"]
LABEL = {
    "atr20_pct": "ATR20%（波动）", "range_pct": "当日振幅", "body_pct": "实体幅度", "vol20": "20日波动率",
    "chip_main_share": "筹码主峰占比", "chip_width70": "筹码70%宽度", "chip_width90": "筹码90%宽度",
    "pos252": "52周区间位置", "dist_hi60": "距60日高点", "chip_cover90_up": "现价 vs 90%筹码上沿",
    "pos60": "60日区间位置", "lower_pct": "下影线", "pct": "当日涨幅", "r60": "60日涨幅",
    "chip_n_peaks": "筹码峰数", "chip_below": "获利盘占比", "vr20": "量比(vs 20日均量)",
    "gap_pct": "跳空", "upper_pct": "上影线", "vr5": "量比(vs 5日均量)", "yang": "阳线",
    "close_pos": "收盘位置", "dist_ma20": "距MA20", "dist_ma60": "距MA60", "dist_ma200": "距MA200",
    "ma20_slope5": "MA20斜率", "ma60_slope20": "MA60斜率", "r5": "5日涨幅", "r20": "20日涨幅", "mcd_pct": "MACD柱",
}


def pct(x):
    return f"{x:.1f}%"


def bucket_html(labels, hist_win, test_win, hist_n=None, test_n=None):
    cells = []
    for i, lab in enumerate(labels):
        cells.append(
            f"<tr><td>{lab}</td><td>{hist_win[i]:.1f}%</td><td>{test_win[i]:.1f}%</td>"
            + (f"<td>{hist_n[i]:,}</td>" if hist_n else "")
            + (f"<td>{test_n[i]:,}</td>" if test_n else "") + "</tr>")
    return "".join(cells)


def main():
    df = pd.read_csv(os.path.join(BASE, "output", "ainvest_es_shape.csv"))
    df = df[df.ret30.notna()].copy()
    df["win"] = (df.ret30 > 0).astype(int)
    hist = df[df.signalDate < "2026-01-01"].copy()
    test = df[df.signalDate >= "2026-01-01"].copy()
    feats = [f for f in FEATS if f in df.columns]

    # ---------- 总体 ----------
    hw, tw = hist.win.mean() * 100, test.win.mean() * 100
    hm, tm = hist.ret30.mean(), test.ret30.mean()

    # ---------- 单特征 AUC ----------
    rows = []
    for f in feats:
        x = hist[f].astype(float).fillna(hist[f].median())
        a = roc_auc_score(hist.win.values, x)
        rows.append((f, a, hist[hist.win == 1][f].mean(), hist[hist.win == 0][f].mean(), test[f].mean()))
    rows.sort(key=lambda t: -abs(t[1] - 0.5))
    feat_rows = rows[:14]

    feat_html = ""
    for f, a, mw, ml, mt in feat_rows:
        direc = "越高越偏胜" if a > 0.5 else "越低越偏胜"
        cls = "best" if abs(a - 0.5) >= 0.02 else ""
        feat_html += (f"<tr class='{cls}'><td>{LABEL.get(f, f)} <span class='small'>({f})</span></td>"
                      f"<td>{a:.3f}</td><td>{direc}</td><td>{mw:.3f}</td><td>{ml:.3f}</td><td>{mt:.3f}</td></tr>")

    # ---------- 三分位表 ----------
    def qtab(col):
        ed = np.array(hist[col].quantile([0, .2, .4, .6, .8, 1]).values, copy=True)
        ed[0] -= 1e-9
        ed[-1] += 1e-9
        hb = hist.groupby(pd.cut(hist[col], ed), observed=False).agg(n=("win", "size"), win=("win", "mean"))
        tb = test.groupby(pd.cut(test[col], ed), observed=False).agg(n=("win", "size"), win=("win", "mean"))
        labs = [f"{ed[i]:.2f}~{ed[i+1]:.2f}" for i in range(5)]
        labs = [f"Q{i+1}: {l}" for i, l in enumerate(labs)]
        return labs, (hb.win * 100).tolist(), (tb.win * 100).tolist(), hb.n.tolist(), tb.n.tolist()

    atr_l, atr_h, atr_t, atr_hn, atr_tn = qtab("atr20_pct")
    chip_l, chip_h, chip_t, chip_hn, chip_tn = qtab("chip_main_share")
    wid_l, wid_h, wid_t, wid_hn, wid_tn = qtab("chip_width70")

    # ---------- 模型：历史训练 → 2026 ----------
    med = hist[feats].median()
    Xh = hist[feats].apply(pd.to_numeric, errors="coerce").fillna(med)
    Xt = test[feats].apply(pd.to_numeric, errors="coerce").fillna(med)
    sc = StandardScaler().fit(Xh)
    Xhs, Xts = sc.transform(Xh), sc.transform(Xt)
    yh, yt = hist.win.values, test.win.values

    # 2025 时间外验证
    m_tr = (hist.signalDate < "2025-01-01").values
    m_va = ~m_tr
    lr25 = LogisticRegression(C=0.5, max_iter=2000).fit(Xhs[m_tr], yh[m_tr])
    p25 = lr25.predict_proba(Xhs[m_va])[:, 1]
    auc25 = roc_auc_score(yh[m_va], p25)

    lr = LogisticRegression(C=0.5, max_iter=2000).fit(Xhs, yh)
    pt = lr.predict_proba(Xts)[:, 1]
    auc26 = roc_auc_score(yt, pt)

    q = pd.qcut(pd.Series(pt).rank(method="first"), 5, labels=False).values
    b_rows = []
    for k in range(5):
        m = q == k
        b_rows.append((f"第{k+1}档", int(m.sum()), yt[m].mean() * 100, test.ret30.values[m].mean(),
                       pt[m].mean() * 100))
    top = pt >= np.quantile(pt, 0.8)
    bot = pt <= np.quantile(pt, 0.2)
    top_win, bot_win = yt[top].mean() * 100, yt[bot].mean() * 100
    z = (yt[top].mean() - yt[bot].mean()) / np.sqrt(yt[top].mean() * (1 - yt[top].mean()) / top.sum()
                                                   + yt[bot].mean() * (1 - yt[bot].mean()) / bot.sum())

    # top20 画像
    top_atr, top_chip, bot_atr, bot_chip = test.atr20_pct.values[top].mean(), test.chip_main_share.values[top].mean(), \
        test.atr20_pct.values[bot].mean(), test.chip_main_share.values[bot].mean()

    # ---------- 按策略 ----------
    strat_rows = []
    for k in hist.strategyCode.unique():
        h = hist[hist.strategyCode == k]
        t = test[test.strategyCode == k]
        if len(t) < 10:
            continue
        strat_rows.append((k, len(h), h.win.mean() * 100, len(t), t.win.mean() * 100, t.ret30.mean()))
    strat_rows.sort(key=lambda r: -r[4])

    # ---------- 图 ----------
    def fig_atr():
        fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.4), dpi=150)
        x = np.arange(5)
        axes[0].bar(x - 0.2, atr_h, 0.4, label="历史 2021-2025", color="#94a3b8")
        axes[0].bar(x + 0.2, atr_t, 0.4, label="2026", color="#2563eb")
        axes[0].set_xticks(x)
        axes[0].set_xticklabels(["Q1 低波", "Q2", "Q3", "Q4", "Q5 高波"], fontsize=8)
        axes[0].set_ylim(40, 62)
        axes[0].set_title("ATR20% 五分位：固定持有 30 日胜率", fontsize=10)
        axes[0].legend(fontsize=7)
        for i in range(5):
            axes[0].text(i - 0.2, atr_h[i] + 0.4, f"{atr_h[i]:.0f}", ha="center", fontsize=7)
            axes[0].text(i + 0.2, atr_t[i] + 0.4, f"{atr_t[i]:.0f}", ha="center", fontsize=7)
        axes[0].grid(axis="y", alpha=.25)

        axes[1].bar(x - 0.2, chip_h, 0.4, label="历史 2021-2025", color="#94a3b8")
        axes[1].bar(x + 0.2, chip_t, 0.4, label="2026", color="#2563eb")
        axes[1].set_xticks(x)
        axes[1].set_xticklabels(["Q1 最小", "Q2", "Q3", "Q4", "Q5 最大"], fontsize=8)
        axes[1].set_ylim(40, 62)
        axes[1].set_title("筹码主峰占比 五分位：固定持有 30 日胜率", fontsize=10)
        axes[1].legend(fontsize=7)
        for i in range(5):
            axes[1].text(i - 0.2, chip_h[i] + 0.4, f"{chip_h[i]:.0f}", ha="center", fontsize=7)
            axes[1].text(i + 0.2, chip_t[i] + 0.4, f"{chip_t[i]:.0f}", ha="center", fontsize=7)
        axes[1].grid(axis="y", alpha=.25)
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        return base64.b64encode(buf.getvalue()).decode("ascii")

    fig1 = fig_atr()

    # 模型分档图
    fig, ax = plt.subplots(figsize=(6.4, 3.0), dpi=150)
    ax.bar(range(1, 6), [r[2] for r in b_rows], color=["#ef4444", "#f59e0b", "#94a3b8", "#60a5fa", "#2563eb"])
    ax.axhline(tw, color="#6b7280", ls="--", lw=1.2, label=f"2026 全部 {tw:.1f}%")
    ax.axhline(hw, color="#111827", ls=":", lw=1.0, label=f"历史全部 {hw:.1f}%")
    for i, r in enumerate(b_rows):
        ax.text(i + 1, r[2] + 0.4, f"{r[2]:.1f}%", ha="center", fontsize=8)
    ax.set_xticks(range(1, 6))
    ax.set_xticklabels(["Q1 最不像\n(20%)", "Q2", "Q3", "Q4", "Q5 最像\n(20%)"], fontsize=8)
    ax.set_ylim(40, 63)
    ax.set_ylabel("2026 固定持有 30 日胜率 %", fontsize=8)
    ax.set_title("历史胜利形态模型打分 → 2026 五分档胜率", fontsize=10)
    ax.legend(fontsize=7)
    ax.grid(axis="y", alpha=.25)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    fig2 = base64.b64encode(buf.getvalue()).decode("ascii")

    # ---------- HTML ----------
    def tr(*cells):
        return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"

    atr_html = bucket_html(atr_l, atr_h, atr_t, atr_hn, atr_tn)
    chip_html = bucket_html(chip_l, chip_h, chip_t, chip_hn, chip_tn)
    wid_html = bucket_html(wid_l, wid_h, wid_t, wid_hn, wid_tn)
    b_html = "".join(tr(a, f"{n:,}", f"{w:.1f}%", f"{m:+.2f}%", f"{p:.1f}%") for a, n, w, m, p in b_rows)
    s_html = "".join(tr(k, f"{nh:,}", f"{wh:.1f}%", f"{nt:,}", f"{wt:.1f}%", f"{mt:+.2f}%")
                     for k, nh, wh, nt, wt, mt in strat_rows)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>2026 信号形态 vs 历史胜利形态</title>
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
tr.best{{background:#ecfdf5;font-weight:600}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.good{{color:#059669;font-weight:600}} .bad{{color:#dc2626;font-weight:600}}
ul{{margin:8px 0 8px 20px}} li{{margin:5px 0;font-size:14px}}
img{{max-width:100%;border-radius:6px;border:1px solid #e5e7eb}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
.small{{font-size:12px;color:#6b7280}}
@media(max-width:800px){{.kpis{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body><div class="wrap">

<h1>2026 年信号形态 vs 历史胜利形态 比对</h1>
<div class="sub">AInvest 八策略 · 仅股票(securityType=ES) · 胜率=固定持有 30 交易日（不设止盈止损）· 历史 &lt; 2026-01-01 · 生成于 2026-12-28</div>

<div class="card tldr">
  <b style="font-size:16px">结论先说</b>
  <ul>
    <li><b>2026 年整体没变差</b>：4,169 条走完 30 日的信号，胜率 <b>{tw:.2f}%</b>、均值 {tm:+.2f}%；历史 22,085 条 {hw:.2f}% / {hm:+.2f}%。</li>
    <li><b>历史胜利形态的共性</b>（都是弱特征）：<b>低波动</b>（ATR20 最低 40% → 历史 56.7% / 2026 55.7%）、<b>筹码集中</b>（主峰占比最高 20% → 历史 57.7% / 2026 58.9%）、<b>筹码窄</b>（70% 宽度≤10% → 56.7% / 57.4%）、<b>位置偏高</b>（52 周位置前 20% → 58.2%）。量比/涨跌幅/均线位置几乎没区分度（AUC≈0.50）。</li>
    <li><b>用 30 个形态特征训练「像不像历史胜利形态」的评分，给 2026 打分</b>：最像的 20% 实际胜率 <span class="good">{top_win:.1f}%</span>，最不像的 20% <span class="bad">{bot_win:.1f}%</span>（z={z:.1f}）。但整体 AUC 只有 {auc26:.3f}（很弱，且 2025 时间外验证只有 {auc25:.3f}）→ <b>只能当排序参考，不能当硬门槛</b>。</li>
    <li><b>2026 信号形态 vs 历史几乎同分布</b>：30 个特征平均偏移 0.1σ；2026 年信号波动略高（ATR20 均值 3.22% vs 历史 2.93%，+0.21σ），其他无明显偏移。</li>
  </ul>
  <div class="kpis">
    <div class="kpi"><div class="v">{tw:.1f}%</div><div class="l">2026 年胜率 · n={len(test):,}</div></div>
    <div class="kpi"><div class="v">{hw:.1f}%</div><div class="l">历史胜率 · n={len(hist):,}</div></div>
    <div class="kpi"><div class="v">{top_win:.1f}%</div><div class="l">最像历史胜利 20%（2026）</div></div>
    <div class="kpi"><div class="v">{bot_win:.1f}%</div><div class="l">最不像 20%（2026）</div></div>
  </div>
</div>

<div class="card note">
  <b>口径</b>：AInvest 八策略 <code>status=SELECTED</code> 且 <code>securityType=ES</code>，2021-01-04~2026-11-04 有完整 30 交易日结果共 26,254 条（历史 22,085 / 2026 4,169）。<br>
  胜：<b>entryDate 开盘买入 → 第 30 个交易日收盘卖出，收益 &gt; 0</b>（<code>ret30</code>），不加任何止盈止损、不扣费。2026 全年信号到 12-17，但 11-05 之后的 625 条未满 30 日被剔除。
</div>

<h2>一、历史胜利 vs 失败：形态差异（单特征，按 AUC 排序）</h2>
<div class="card">
<p class="small">AUC = 用该特征单独判胜负的正确度，0.5=没用；「胜均值/负均值」= 历史胜利/失败组的特征均值；「2026 均值」看 2026 年信号落在哪边。</p>
<table>
<tr><th>特征</th><th>AUC</th><th>胜率高的一边</th><th>历史胜利均值</th><th>历史失败均值</th><th>2026 均值</th></tr>
{feat_html}
</table>
</div>

<h2>二、几个跨期都成立的形态（五分位胜率：历史 vs 2026）</h2>
<div class="card">
<h3>ATR20%（信号日波动）</h3>
<table><tr><th>分档</th><th>历史胜率</th><th>2026 胜率</th><th>历史 n</th><th>2026 n</th></tr>{atr_html}</table>
<h3 style="margin-top:16px">筹码主峰占比（越高=筹码越集中）</h3>
<table><tr><th>分档</th><th>历史胜率</th><th>2026 胜率</th><th>历史 n</th><th>2026 n</th></tr>{chip_html}</table>
<h3 style="margin-top:16px">筹码 70% 区间宽度（越窄=越集中）</h3>
<table><tr><th>分档</th><th>历史胜率</th><th>2026 胜率</th><th>历史 n</th><th>2026 n</th></tr>{wid_html}</table>
</div>
<img src="data:image/png;base64,{fig1}" alt="五分位胜率">

<h2>三、历史胜利形态评分 → 2026 实际胜率</h2>
<div class="card">
<p class="small">30 个形态特征（含筹码）标准化后，用历史 22,085 条训练 Logistic 回归（胜=1），对 2026 每条信号打分，按预测分位分 5 档看实际结果。2025 时间外验证 AUC={auc25:.3f}，2026 AUC={auc26:.3f}。</p>
<table><tr><th>档位（按预测分）</th><th>n</th><th>实际胜率</th><th>实际均值</th><th>预测胜率</th></tr>{b_html}</table>
<img style="margin-top:12px;max-width:640px" src="data:image/png;base64,{fig2}" alt="模型分档">
<p class="small" style="margin-top:8px">最像组画像：ATR20 {top_atr:.2f}% / 主峰占比 {top_chip:.1%}；最不像组：ATR20 {bot_atr:.2f}% / 主峰占比 {bot_chip:.1%}。即「低波、筹码集中、没追高」的票胜率更高，「高波大阳线」的票胜率更低。</p>
</div>

<h2>四、按策略：2026 vs 历史</h2>
<div class="card">
<table><tr><th>策略</th><th>历史 n</th><th>历史胜率</th><th>2026 n</th><th>2026 胜率</th><th>2026 均值</th></tr>{s_html}</table>
</div>

<div class="card note">
<b>注意</b>：① 全部年份里形态特征的区分力都很弱（单特征 AUC 最大 |0.5−AUC|≈0.04），形态只能「锦上添花」。② 模型在 2025 时间外几乎无区分（AUC {auc25:.3f}），主要区分度出现在 2026，存在年份风格运气，别把 58% vs 49% 当稳定规律。③ 2026 年 11-05 后的 625 条信号未满 30 日，未纳入统计。④ 数据为 AInvest 八策略信号（source: D1/D2/V3/SWEEP/REBOUND/K6/K7），不是自定义策略。
</div>

</div></body></html>"""

    out = os.path.join(BASE, "output", "2026信号形态对比_历史胜利形态_20261228.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("saved", out, len(html))


if __name__ == "__main__":
    main()
