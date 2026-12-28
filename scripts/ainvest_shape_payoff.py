# -*- coding: utf-8 -*-
"""用历史近邻形态预测「准确率 + 赚钱时赚多少」，再和实际结果对账。

对每条 query 信号（2026 / 以及 2023-2025 时间外检验）：
- 在历史信号里找最像的 k=200 个邻居（与 ainvest_shape_match.py 同口径、同特征）
- 预测准确率 p_hat = 邻居里 ret30>0 的占比
- 预测盈利幅度 gain_hat = 邻居里赚钱那批的 ret30 均值（另给中位）
- 预测亏损幅度 loss_hat = 邻居里亏钱那批的 ret30 均值
- 预测期望收益 EV_hat = p_hat*gain_hat + (1-p_hat)*loss_hat
实际值同样拆成：实际胜率、实际赢家均值、实际输家均值、实际 EV。
比较：预测准确率准不准、预测盈利幅度准不准、EV 差多少。

输出：
- output/ainvest_shape_payoff_2026.csv   2026 逐条预测/实际
- output/ainvest_shape_payoff_summary.json
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
sys.path.insert(0, BASE)
from scripts.ainvest_shape_match import CHIP_FEATS, PV_FEATS, build_xy, knn_match  # noqa: E402


def predict(ref, qry, feats, k=200):
    H, Q = build_xy(ref, qry, feats)
    idx, dist = knn_match(H, Q, k=k)
    w = ref["win"].values[idx].astype(bool)
    r = ref["ret30"].values[idx]

    nq = len(qry)
    p = w.mean(1)
    gain_m = np.full(nq, np.nan)
    gain_med = np.full(nq, np.nan)
    loss_m = np.full(nq, np.nan)
    loss_med = np.full(nq, np.nan)
    for j in range(nq):
        rj, wj = r[j], w[j]
        gw = rj[wj]
        gl = rj[~wj]
        if len(gw):
            gain_m[j] = gw.mean()
            gain_med[j] = np.median(gw)
        if len(gl):
            loss_m[j] = gl.mean()
            loss_med[j] = np.median(gl)
    ev = p * gain_m + (1 - p) * loss_m
    return dict(p=p, gain=gain_m, gain_med=gain_med, loss=loss_m, loss_med=loss_med,
                ev=ev, dist=dist.mean(1))


def agg_table(test, pr, bins, labels, p_col="p", name=""):
    p = pr[p_col]
    ret = test["ret30"].values
    win = (ret > 0).astype(float)
    q = pd.cut(pd.Series(p), bins=bins, labels=labels)
    rows = []
    for lab in labels:
        m = (q == lab).fillna(False).values
        n = int(m.sum())
        if n == 0:
            rows.append(dict(label=str(lab), n=0))
            continue
        a_ret = ret[m]
        a_win = win[m]
        a_gain = a_ret[a_win == 1]
        a_loss = a_ret[a_win == 0]
        row = dict(
            label=str(lab), n=n,
            pred_acc=float(p[m].mean() * 100),
            act_acc=float(a_win.mean() * 100),
            pred_gain=float(pr["gain"][m].mean()),
            act_gain=float(a_gain.mean()) if len(a_gain) else np.nan,
            pred_loss=float(pr["loss"][m].mean()),
            act_loss=float(a_loss.mean()) if len(a_loss) else np.nan,
            pred_ev=float(pr["ev"][m].mean()),
            act_ev=float(a_ret.mean()),
            act_med=float(np.median(a_ret)),
            act_gain_med=float(np.median(a_gain)) if len(a_gain) else np.nan,
            act_loss_med=float(np.median(a_loss)) if len(a_loss) else np.nan,
        )
        row["breakeven"] = abs(row["pred_loss"]) / (row["pred_gain"] + abs(row["pred_loss"])) * 100 if row["pred_gain"] > 0 else np.nan
        rows.append(row)
    return rows


def eval_year(df, year, feats, k=200):
    ref = df[df.signalDate < f"{year}-01-01"].reset_index(drop=True)
    qry = df[(df.signalDate >= f"{year}-01-01") & (df.signalDate < f"{int(year) + 1}-01-01")].reset_index(drop=True)
    qry = qry[qry.ret30.notna()].reset_index(drop=True)
    pr = predict(ref, qry, feats, k=k)
    ret = qry["ret30"].values
    win = (ret > 0).astype(float)
    a_gain = ret[win == 1]
    a_loss = ret[win == 0]

    # 校准
    p = pr["p"]
    z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    A = np.column_stack([np.ones(len(z)), z])
    coef = np.linalg.lstsq(A, win, rcond=None)[0]
    # 十等分 校准误差
    qdec = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False).values
    cal = []
    for i in range(10):
        m = qdec == i
        cal.append(dict(q=int(i), n=int(m.sum()), pred=float(p[m].mean() * 100),
                        act=float(win[m].mean() * 100), ev=float(ret[m].mean())))
    wmae = float(np.average([abs(c["pred"] - c["act"]) for c in cal], weights=[c["n"] for c in cal]))
    brier = float(np.mean((p - win) ** 2))
    base_acc = float(win.mean())
    brier_base = float(np.mean((base_acc - win) ** 2))
    # 收益幅度误差
    gain_mae = float(np.nanmean(np.abs(pr["gain"] - a_gain.mean())))  # placeholder overwritten below
    # 对账：预测的盈利均值 vs 实际赢家均值（整体）
    overall = dict(
        year=year, n=int(len(qry)),
        pred_acc=float(p.mean() * 100), act_acc=float(base_acc * 100),
        pred_gain=float(np.nanmean(pr["gain"])), act_gain=float(a_gain.mean()),
        pred_loss=float(np.nanmean(pr["loss"])), act_loss=float(a_loss.mean()),
        pred_ev=float(pr["ev"].mean()), act_ev=float(ret.mean()),
        act_med=float(np.median(ret)),
        cal_slope=float(coef[1]), cal_intercept=float(coef[0]),
        wmae=wmae, brier=brier, brier_base=brier_base,
        sp_acc=float(spearmanr(p, win).statistic),
        sp_gain=float(spearmanr(np.nan_to_num(pr["gain"]), np.where(win == 1, ret, np.nan)).statistic) if np.isfinite(np.where(win == 1, ret, np.nan)).sum() > 10 else np.nan,
        sp_ev=float(spearmanr(pr["ev"], ret).statistic),
    )
    # 五档准确率
    q5 = pd.qcut(pd.Series(p).rank(method="first"), 5, labels=False).values
    dist5 = []
    for i in range(5):
        m = q5 == i
        ag = ret[m][win[m] == 1]
        al = ret[m][win[m] == 0]
        dist5.append(dict(
            q=i + 1, n=int(m.sum()),
            pred_acc=float(p[m].mean() * 100), act_acc=float(win[m].mean() * 100),
            pred_gain=float(np.nanmean(pr["gain"][m])), act_gain=float(ag.mean()),
            pred_loss=float(np.nanmean(pr["loss"][m])), act_loss=float(al.mean()),
            pred_ev=float(pr["ev"][m].mean()), act_ev=float(ret[m].mean()),
            act_med=float(np.median(ret[m])),
            act_gain_med=float(np.median(ag)), act_loss_med=float(np.median(al)),
        ))
    return pr, dict(overall=overall, deciles=cal, quintiles=dist5), qry


def main():
    t0 = time.time()
    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].copy()
    df["win"] = (df.ret30 > 0).astype(int)
    feats = [f for f in PV_FEATS if f in df.columns] + [f for f in CHIP_FEATS if f in df.columns]
    summary = {}
    all_years = {}
    for year in ["2023", "2024", "2025", "2026"]:
        pr, stats, qry = eval_year(df, year, feats, k=200)
        o = stats["overall"]
        all_years[year] = stats
        print(f"\n===== {year} (n={o['n']}) =====", flush=True)
        print(f"准确率: 预测 {o['pred_acc']:.1f}% vs 实际 {o['act_acc']:.1f}% | 校准斜率 {o['cal_slope']:.2f} | 十档加权误差 {o['wmae']:.1f}pp | Brier {o['brier']:.4f} vs 基准 {o['brier_base']:.4f}", flush=True)
        print(f"赢家均值: 预测 {o['pred_gain']:.2f}% vs 实际 {o['act_gain']:.2f}% | 输家均值: 预测 {o['pred_loss']:.2f}% vs 实际 {o['act_loss']:.2f}%", flush=True)
        print(f"期望收益: 预测 {o['pred_ev']:.2f}% vs 实际 {o['act_ev']:.2f}%（中位 {o['act_med']:.2f}%）| spearman p={o['sp_acc']:.3f} ev={o['sp_ev']:.3f}", flush=True)
        print("  准确率五分档: 预测→实际 | 赢家均值 预测→实际 | 输家均值 预测→实际 | EV 预测→实际", flush=True)
        for r in stats["quintiles"]:
            print(f"   Q{r['q']} n={r['n']:4d}  {r['pred_acc']:5.1f}→{r['act_acc']:5.1f}% | "
                  f"{r['pred_gain']:5.2f}→{r['act_gain']:5.2f}% | {r['pred_loss']:6.2f}→{r['act_loss']:6.2f}% | "
                  f"{r['pred_ev']:5.2f}→{r['act_ev']:5.2f}%", flush=True)
        if year == "2026":
            out = qry.copy()
            out["pred_acc"] = pr["p"]
            out["pred_gain"] = pr["gain"]
            out["pred_gain_med"] = pr["gain_med"]
            out["pred_loss"] = pr["loss"]
            out["pred_loss_med"] = pr["loss_med"]
            out["pred_ev"] = pr["ev"]
            out["pred_dist"] = pr["dist"]
            out.to_csv("output/ainvest_shape_payoff_2026.csv", index=False, encoding="utf-8-sig")
    summary["years"] = all_years
    with open("output/ainvest_shape_payoff_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(f"\n完成 {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
