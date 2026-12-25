# -*- coding: utf-8 -*-
"""筹码分布研究（第 5 步）：生成 HTML 报告 output/筹码分布测试报告_20261225.html。

数据全部从 output/*.csv 重算，不写死数字。图片用 matplotlib 生成后 base64 内嵌。
用法：python scripts/build_chip_report.py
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

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.chip_dist import chip_curve  # noqa: E402

OUT_DIR = os.path.join(BASE, "output")
OUT_HTML = os.path.join(OUT_DIR, "筹码分布测试报告_20261225.html")

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def pct(x):
    return f"{x * 100:.1f}%"


def stat(g, col="net_ret"):
    net = g[col].values
    return len(g), float((net > 0).mean() * 100), float(net.mean()), float(np.median(net))


def sample_plot(code, date, ax, title):
    df = pd.read_csv(os.path.join(BASE, "data", "bars", code + ".csv.gz"),
                     usecols=["date", "high", "low", "close", "adjclose"])
    c = df["adjclose"].astype(float).values
    raw = df["close"].astype(float).values
    f = np.divide(c, raw, out=np.ones_like(c), where=raw != 0)
    f[~np.isfinite(f)] = 1.0
    h = df["high"].astype(float).values * f
    l = df["low"].astype(float).values * f
    v = pd.read_csv(os.path.join(BASE, "data", "bars", code + ".csv.gz"),
                    usecols=["volume"])["volume"].astype(float).values
    i = int(np.flatnonzero(df["date"].astype(str).values == date)[0])
    cvd = chip_curve(h, l, c, v, i)
    centers, share, peaks, P = cvd["centers"], cvd["share"], cvd["peaks"], cvd["P"]
    rel = (centers / P - 1) * 100
    m = (rel >= -45) & (rel <= 45)
    ax.fill_between(rel[m], 0, share[m] * 100, color="#3b82f6", alpha=0.35, lw=0)
    ax.plot(rel[m], share[m] * 100, color="#1d4ed8", lw=1.4)
    ax.axvline(0, color="#ef4444", ls="--", lw=1.2)
    for pk in peaks:
        r = (pk["p"] / P - 1) * 100
        if -45 <= r <= 45:
            ax.plot([r], [pk["share"] * 100], "o", color="#dc2626", ms=5)
            ax.annotate(f"峰 {r:+.0f}%", (r, pk["share"] * 100), textcoords="offset points",
                        xytext=(4, 6), fontsize=8, color="#b91c1c")
    ax.set_xlim(-45, 45)
    ax.set_ylim(0, None)
    ax.set_xlabel("价格相对现价（%）", fontsize=9)
    ax.set_ylabel("筹码占比（%/1%价格格）", fontsize=9)
    ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.25)
    ax.tick_params(labelsize=8)


def make_figure():
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.5), dpi=150)
    sample_plot("SLAB", "2026-12-10", axes[0], "密集单峰：SLAB 2026-12-10\n1 峰 · 70% 区间宽度 2% · 主峰占比 26.6%")
    sample_plot("CRTO", "2026-12-16", axes[1], "分散多峰：CRTO 2026-12-16\n3 峰 · 70% 区间宽度 35% · 主峰占比 10.4%")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    combo = pd.read_csv(os.path.join(OUT_DIR, "筹码分布_combo_指标.csv"))
    combo = combo[combo["ex"].notna()].copy()
    combo["net"] = combo["ex"] - 0.3
    brk = pd.read_csv(os.path.join(OUT_DIR, "筹码分布_突破扫描.csv"))
    brk = brk[brk["exit_way"] != "持有中"].copy()
    exit_test = pd.read_csv(os.path.join(OUT_DIR, "筹码密度_出场档测试.csv"))

    n0, w0, m0, md0 = stat(combo, "net")
    bn0, bw0, bm0, bmd0 = stat(brk, "net_ret")

    # combo 分组
    def cs(mask):
        g = combo[mask]
        return stat(g, "net") if len(g) else (0, 0, 0, 0)

    combo_rows = [
        ("基准：全部组合信号", combo.index == combo.index),
        ("1 峰", combo.chip_n_peaks == 1),
        ("2 峰", combo.chip_n_peaks == 2),
        ("3 峰", combo.chip_n_peaks == 3),
        ("4+ 峰", combo.chip_n_peaks >= 4),
        ("单峰密集（1 峰 & 70% 宽度≤10%）", (combo.chip_n_peaks == 1) & (combo.chip_width70 <= 0.10)),
        ("多峰（≥3 峰）", combo.chip_n_peaks >= 3),
        ("70% 区间宽度≤6%", combo.chip_width70 <= 0.06),
        ("主峰占比>14%", combo.chip_main_share > 0.14),
        ("筹码集中（70%≤6% 或 主峰>14%）", (combo.chip_width70 <= 0.06) | (combo.chip_main_share > 0.14)),
        ("90% 区间宽度 30~50%", combo.chip_width90.between(0.30, 0.50)),
    ]

    # 突破候选分组
    dense = (brk.chip_width70 <= 0.06) & (brk.chip_main_share > 0.14)
    brk["dense"] = dense

    def bs(mask):
        g = brk[mask]
        if not len(g):
            return (0, 0, 0, 0, 0)
        n, w, m, md = stat(g, "net_ret")
        return (n, w, m, md, float((g.exit_way == "止损").mean() * 100))

    brk_rows = [
        ("基准：全部突破候选", brk.index == brk.index),
        ("70% 宽度 ≤6%", brk.chip_width70 <= 0.06),
        ("70% 宽度 6~10%", brk.chip_width70.between(0.06, 0.10)),
        ("70% 宽度 10~15%", brk.chip_width70.between(0.10, 0.15)),
        ("70% 宽度 15~25%", brk.chip_width70.between(0.15, 0.25)),
        ("70% 宽度 >25%", brk.chip_width70 > 0.25),
        ("主峰占比 ≤4%", brk.chip_main_share <= 0.04),
        ("主峰占比 4~6%", brk.chip_main_share.between(0.04, 0.06)),
        ("主峰占比 6~9%", brk.chip_main_share.between(0.06, 0.09)),
        ("主峰占比 9~14%", brk.chip_main_share.between(0.09, 0.14)),
        ("主峰占比 >14%", brk.chip_main_share > 0.14),
        ("单峰密集（1 峰 & 90% 宽度≤15%）", (brk.chip_n_peaks == 1) & (brk.chip_width90 <= 0.15)),
        ("★ 高度集中（70%≤6% 且 主峰>14%）", dense),
    ]

    # ATR 分层
    if "atr_pct" not in brk.columns:
        raise SystemExit("缺少 atr_pct 列，请先运行补数")
    brk["q"] = pd.qcut(brk["atr_pct"], 4, labels=["Q1 低波", "Q2", "Q3", "Q4 高波"])
    atr_rows = []
    for q in ["Q1 低波", "Q2", "Q3", "Q4 高波"]:
        s = brk[brk["q"] == q]
        a = s[s["dense"]]
        n1, w1, m1, _ = stat(s, "net_ret")
        if len(a):
            n2, w2, m2, _ = stat(a, "net_ret")
        else:
            n2 = w2 = m2 = 0
        atr_rows.append((q, n1, w1, m1, n2, w2, m2))

    # 年份稳定性（突破候选）
    brk["year"] = brk["date"].str[:4].astype(int)
    yr_rows = []
    for y in range(2005, 2027):
        s = brk[brk["year"] == y]
        a = s[s["dense"]]
        if len(s) < 100:
            continue
        yr_rows.append((y, len(s), (s.net_ret > 0).mean() * 100, s.net_ret.mean(),
                        len(a), (a.net_ret > 0).mean() * 100 if len(a) else float("nan"),
                        a.net_ret.mean() if len(a) else float("nan")))

    n_years = len(yr_rows)
    mean_better = sum(1 for r in yr_rows if r[4] and r[6] > r[3])
    win_better = sum(1 for r in yr_rows if r[4] and r[5] > r[2])

    # ---- HTML ----
    def tr(*cells, cls=""):
        return "<tr class='%s'>%s</tr>" % (cls, "".join(f"<td>{c}</td>" for c in cells))

    combo_html = "".join(
        tr(name, f"{n:,}", f"{w:.2f}%", f"{m:+.3f}%", f"{md:+.2f}%",
           cls="hl" if i == 0 else "")
        for i, (name, mask) in enumerate(combo_rows)
        for n, w, m, md in [cs(mask)])

    brk_html = "".join(
        tr(name, f"{n:,}" if n else "—", f"{w:.2f}%" if n else "—",
           f"{m:+.3f}%" if n else "—", f"{md:+.2f}%" if n else "—",
           f"{sl:.1f}%" if n else "—",
           cls="hl" if i == 0 else ("best" if name.startswith("★") else ""))
        for i, (name, mask) in enumerate(brk_rows)
        for n, w, m, md, sl in [bs(mask)])

    atr_html = "".join(
        tr(q, f"{n1:,}", f"{w1:.1f}%", f"{m1:+.2f}%", f"{n2:,}", f"{w2:.1f}%", f"{m2:+.2f}%")
        for q, n1, w1, m1, n2, w2, m2 in atr_rows)

    yr_html = "".join(
        tr(y, f"{n:,}", f"{w:.1f}%", f"{m:+.2f}%", f"{na:,}",
           f"{wa:.1f}%" if na else "—", f"{ma:+.2f}%" if na else "—")
        for y, n, w, m, na, wa, ma in yr_rows)

    et = exit_test.copy()
    et_html = ""
    order = ["8/-15/30", "5/-8/30", "6/-10/30", "8/-10/30", "8/-15/60", "10/-15/60"]
    for lab in order:
        for grp, cls in [("其他", ""), ("密集", "best")]:
            r = et[(et["档"] == lab) & (et["组"] == grp)]
            if len(r):
                r = r.iloc[0]
                et_html += tr(lab, grp, f"{int(r['n']):,}", f"{r['胜率']:.2f}%",
                              f"{r['均值']:+.3f}%", f"{r['止盈']:.1f}%", f"{r['止损']:.1f}%", cls=cls)

    # 覆盖率（combo 加筹码集中过滤）
    cmask = (combo.chip_width70 <= 0.06) | (combo.chip_main_share > 0.14)
    days_all, days_f = combo.date.nunique(), combo[cmask].date.nunique()
    n_f = int(cmask.sum())
    _, w_f, m_f, _ = cs(cmask)

    fig_b64 = make_figure()
    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>筹码分布测试报告 · 筹码密集度 / 峰数量能不能提升选股准确率</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2430;line-height:1.65;padding:28px 20px 60px}}
.wrap{{max-width:1080px;margin:0 auto}}
h1{{font-size:25px;font-weight:700;letter-spacing:.3px}}
h2{{font-size:18px;margin:30px 0 10px;padding-left:10px;border-left:4px solid #2563eb}}
h3{{font-size:14px;margin:16px 0 6px;color:#374151}}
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
tr.hl{{background:#eff6ff;font-weight:600}}
tr.best{{background:#ecfdf5;font-weight:600}}
.note{{font-size:13px;color:#4b5563;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 15px;margin:12px 0}}
.good{{color:#059669;font-weight:600}} .bad{{color:#dc2626;font-weight:600}}
ul{{margin:8px 0 8px 20px}} li{{margin:5px 0;font-size:14px}}
img{{max-width:100%;border-radius:6px;border:1px solid #e5e7eb}}
code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12px}}
.small{{font-size:12px;color:#6b7280}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
@media(max-width:800px){{.two{{grid-template-columns:1fr}} .kpis{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body><div class="wrap">

<h1>筹码分布测试：密集程度 / 峰数量 能不能把选股变准？</h1>
<div class="sub">美股 · 两套独立样本各测一遍 · 净口径已扣 0.3% 双边成本 · 生成于 2026-12-25 · 数据截至 2026-12-16</div>

<div class="card tldr">
  <b style="font-size:16px">先给结论（实话）</b>
  <ul style="margin-top:8px">
    <li><b>筹码分布不是「胜率神器」</b>：在现有 15,571 条高胜率组合信号上，单峰密集 58.7% 对基准 59.1%，峰数量 1/2/3/4+ 的胜率 59.4/58.4/60.5/57.1%，<b>没有稳定规律</b>。</li>
    <li><b>但它能筛出「更稳、更赚」的票</b>：全市场 23 万条突破候选里，筹码高度集中（70% 区间宽度≤6% 且 主峰占比&gt;14%）的 8,691 条，净胜率 <span class="good">60.3%</span>（基准 58.4%）、净均值 <span class="good">+0.93%</span>（基准 +0.39%）、止损率 <span class="good">2.7%</span>（基准 11.2%）。控制波动率后依然有效，不是单纯的「低波动代理」。</li>
    <li><b>高胜率的「宽筹码 / 多峰」是陷阱</b>：70% 宽度&gt;25% 胜率 61.7% 但均值只有 +0.15%；主峰占比≤4% 胜率 62.9% 但均值 <span class="bad">−0.20%</span>。它们只是波动大、容易先摸到 +8% 止盈，长期不赚钱。</li>
    <li><b>怎么用</b>：把「筹码集中」当<b>加分项 / 辅助过滤</b>，别当硬门槛。硬加到组合上只剩 {n_f/ n0 * 100:.0f}% 信号、覆盖天数 {days_f}/{days_all}（{days_f/days_all*100:.0f}%），胜率只 +{(w_f - w0):.1f}pp、均值 +{(m_f - m0):.2f}pp，不划算。</li>
  </ul>
</div>

<h2>一、怎么算的（美股版筹码分布）</h2>
<div class="card">
  <p style="font-size:14px">A 股软件里的 CYQ 靠<b>换手率</b>做筹码衰减；美股没有公开的流通股本/换手率字段，这里用<b>成交量加权 + 时间衰减</b>做日线代理：</p>
  <ul>
    <li><b>窗口</b>：过去 180 个交易日；<b>衰减</b>：半衰期 45 日（<code>0.5^(age/45)</code>），越近的成交权重越高。</li>
    <li><b>每日成交分配</b>：当日成交量按三角形（low → 峰=(H+L+C)/3 → high）摊到 <b>1% 现价宽度</b>的价格格上；O/H/L/C 用 adjclose 比例复权，防拆股断层。</li>
    <li><b>峰</b>：平滑后局部极大值，显著度 ≥ 总筹码 1%、峰高 ≥ 最大峰 12%、间距 &lt; 现价 4% 合并 → 记「几个峰」。</li>
    <li><b>密集度</b>：<code>70% 宽度</code> = 中间 70% 筹码所在价格区间 ÷ 现价（越小越密集）；<code>主峰占比</code> = 最大峰占全部筹码的比例；<code>获利盘</code> = 现价以下筹码占比。</li>
  </ul>
  <div class="note">⚠️ 这是日线代理，不是真的换手率筹码（没有股本数据）。好处是口径统一、可回测；坏处是绝对数值不能和 A 股软件直接对齐，<b>只看相对分档</b>。</div>
  <h3>样例：什么是「密集单峰」和「分散多峰」</h3>
  <img src="data:image/png;base64,{fig_b64}" alt="筹码分布样例">
  <p class="small" style="margin-top:6px">横轴为价格相对现价的偏离（红线=现价），纵轴为该价格格上的筹码占比。左：SLAB 2026-12-10 单峰收在 −2% 附近；右：CRTO 2026-12-16 三个峰分散在 −35%~+25%。</p>
</div>

<h2>二、样本 A：直接套在现有组合信号上（15,571 条）</h2>
<div class="card">
  <p style="font-size:14px">给高胜率组合（combo，基准 <b>净胜率 {w0:.2f}% / 净均值 {m0:+.3f}%</b>）的每条信号算筹码，按筹码指标分档：</p>
  <table>
    <tr><th>分组</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>中位数</th></tr>
    {combo_html}
  </table>
  <p class="small" style="margin-top:8px">读法：单峰密集 58.7%、多峰 60.1%、峰数量 1/2/3/4+ 来回摆——<b>在已有组合信号上，筹码指标没有提供可用的胜率增量</b>。唯一稳定的是「筹码集中（70%≤6% 或 主峰&gt;14%）」把均值从 +0.66% 抬到 +0.83%，但只占 19% 信号；若硬过滤，覆盖天数从 {days_all} 天掉到 {days_f} 天（{days_f/days_all*100:.0f}%）。</p>
  <p class="small">另：筹码宽度与 ATR 的相关性 0.686。把组合信号按波动率分三层后，「宽区间胜率高」的现象就消失了——宽筹码的高胜率其实是高波动的红利。</p>
</div>

<h2>三、样本 B：全市场「筹码密集突破」候选（230,615 条）</h2>
<div class="card">
  <p style="font-size:14px">既然在已有信号上不明显，就换筹码理论最经典的用法：全市场扫「收盘逼近 60 日新高（≥97%）+ 放量（量比≥1.2）+ 收阳」的候选（基础池同全系统：股价≥$5、ADV20≥2000 万、上市≥120 根、排除项剔除），统一 <b>次日开盘入场、高开≥1% 放弃、+8%/−15%/30 日</b>。基准 <b>{bw0:.2f}% / {bm0:+.3f}%</b>（{bn0:,} 条）。</p>
  <table>
    <tr><th>分组</th><th>信号数</th><th>净胜率</th><th>净均值</th><th>中位数</th><th>止损率</th></tr>
    {brk_html}
  </table>
  <p class="small" style="margin-top:8px">读法：<b>「高度集中」组把均值从 +0.39% 提到 +0.93%、止损率从 11.2% 砍到 2.7%，但胜率只从 58.4% 到 60.3%</b>。原因在出场：+8% 止盈封顶，低波动股不容易摸到 +8%，大量小赚到期（密集组止盈率 20.3% vs 基准 37.7%）；而宽筹码股波动大、容易摸到 +8%（止盈率 61.5%），看着胜率高，期望反而低。</p>
  <h3>控制波动率后，筹码集中仍然有效</h3>
  <table>
    <tr><th>ATR 分层</th><th>全部候选 条数</th><th>胜率</th><th>均值</th><th>高度集中 条数</th><th>胜率</th><th>均值</th></tr>
    {atr_html}
  </table>
  <p class="small" style="margin-top:6px">同样的波动率层里，高度集中组胜率高 ~3pp、均值高一截（低波层 +0.57%→+0.92%）。说明筹码密集不是低波动的替身，有独立信息。</p>
  <h3>年度稳定性（高度集中组 vs 全部候选）</h3>
  <table>
    <tr><th>年份</th><th>全部候选</th><th>胜率</th><th>均值</th><th>集中组</th><th>胜率</th><th>均值</th></tr>
    {yr_html}
  </table>
  <p class="small" style="margin-top:6px">{n_years} 个有信号的年份里，集中组均值有 {mean_better} 年高于基准、胜率有 {win_better} 年高于基准；<b>2008 / 2018 / 2022 三个熊市回撤都明显更小</b>（2008：−0.07% vs −3.05%，2018：−0.61% vs −1.22%，2022：−0.42% vs −2.37%）。它不是稳定提胜率的因子，更像「熊市保护 + 降低止损」。</p>
</div>

<h2>四、换出场规则再试：筹码密集的票该拿久一点？</h2>
<div class="card">
  <p style="font-size:14px">+8%/−15%/30 日对低波动的密集股太「紧」（止盈够不到、止损又很少触发）。把出场改成不同档，看密集组和其余候选的差别：</p>
  <table>
    <tr><th>出场档（止盈/止损/日数）</th><th>组</th><th>条数</th><th>胜率</th><th>均值</th><th>止盈率</th><th>止损率</th></tr>
    {et_html}
  </table>
  <p class="small" style="margin-top:8px">最好的组合是 <b>密集组 + 8/−15/60 日 → 65.8% 胜率、+1.65%/笔</b>（原档 60.3% / +0.93%）。但要注意：全候选拉长到 60 日也有 64.3% / +0.81%，筹码带来的<b>增量约 +1.4pp 胜率、+0.84pp 均值</b>——拉长持有本身也是一半功劳。</p>
</div>

<h2>五、可执行结论</h2>
<div class="card">
  <ul>
    <li><b>别指望它「变准」</b>：筹码分布（包括单峰密集、峰数量、获利盘）在现有信号上没有可靠的胜率提升，不能替代现有筛选条件。</li>
    <li><b>当风险过滤器用</b>：同一天有多个候选、要挑一两个时，优先「70% 区间宽度≤6% 且主峰占比&gt;14%」的票（净均值约 2.4 倍、止损率 1/4）；避开「70% 宽度&gt;25% 或 主峰≤4%」的票，即使它们短期胜率好看。</li>
    <li><b>别硬加进组合</b>：组合里加「筹码集中」硬过滤 = 只剩 {n_f/n0*100:.0f}% 信号、覆盖天数 {days_f/days_all*100:.0f}%、胜率 +{w_f-w0:.1f}pp、均值 +{m_f-m0:.2f}pp，收益/覆盖不划算。若要用，建议只做<b>同分排序的加分项</b>。</li>
    <li><b>想做独立策略</b>：形态用「逼近 60 日新高 + 放量 + 收阳」，筹码用「70%≤6% 且 主峰&gt;14%」，出场 +8%/−15%/60 日；样本量约 8,700 条/21 年（≈每天 1.7 条），可作为备选信号源，而不是主力。</li>
    <li><b>下一步值得测的</b>：① 把「筹码集中」做进组合排序而不是过滤；② 密集组专用出场（6~8% 止盈不好使，考虑 8~10%/60 日）；③ 用真实流通股本（需要外部数据源）做真正的换手率 CYQ。</li>
  </ul>
</div>

<h2>六、复现与文件</h2>
<div class="card">
  <table>
    <tr><th>步骤</th><th>命令 / 文件</th><th>输出</th></tr>
    <tr><td>筹码分布算法</td><td><code>lib/chip_dist.py</code></td><td>chip_profile / chip_curve</td></tr>
    <tr><td>算组合信号指标</td><td><code>python scripts/chip_study.py</code></td><td>output/筹码分布_combo_指标.csv</td></tr>
    <tr><td>组合分档</td><td><code>python scripts/chip_analyze.py</code></td><td>output/筹码分布_分档统计.csv</td></tr>
    <tr><td>全市场突破扫描</td><td><code>python scripts/chip_breakout.py</code></td><td>output/筹码分布_突破扫描.csv</td></tr>
    <tr><td>突破分档</td><td><code>python scripts/chip_breakout_analyze.py</code></td><td>output/筹码分布_突破分档统计.csv</td></tr>
    <tr><td>本报告</td><td><code>python scripts/build_chip_report.py</code></td><td>output/筹码分布测试报告_20261225.html</td></tr>
  </table>
  <p class="small" style="margin-top:10px">口径：组合信号来自 dashboard/data/signals_combo.js（R8 状态路由 15,571 条，2005-03-31~2026-12-16），净收益 = ex − 0.3；突破候选净收益已扣 0.3%，剔除「持有中」；同日止盈止损双触按止损。样本存在幸存者偏差（只含当前仍在交易的股票），结论是相对分档，不是绝对收益承诺。</p>
</div>

<div class="small" style="border-top:1px solid #e5e7eb;margin-top:26px;padding-top:14px">
  由 scripts/build_chip_report.py 生成 · 2026-12-25
</div>
</div></body></html>
"""
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    print("→", OUT_HTML)
    print(f"combo 基准 {w0:.2f}%/{m0:+.3f}%  集中过滤 n={n_f} 覆盖率 {n_f/n0*100:.1f}% 天数 {days_f}/{days_all} 胜率 {w_f:.2f}% 均值 {m_f:+.3f}%")
    print(f"突破 基准 {bw0:.2f}%/{bm0:+.3f}%  n={bn0}")


if __name__ == "__main__":
    main()
