# -*- coding: utf-8 -*-
"""训练「路径质量」排序模型（时间外测试）并评估每日前 N 的效果。

标签：30 日内摸到 +8% 且不破 -15%
训练：2005-01 ~ 2018-12；测试：2019-01 ~ 2026-12
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "output")


def auc(y, p):
    order = np.argsort(p)
    y = y[order]
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    ranks = np.arange(1, len(y) + 1)
    return (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def main():
    z = np.load(os.path.join(OUT, "daily_ml.npz"))
    X, y, day = z["X"].astype(np.float32), z["y"].astype(np.int8), z["day"]
    r2, r8 = z["r2"], z["r8"]
    cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    years = np.array([int(cal[d][:4]) if 0 <= d < len(cal) else 0 for d in day])
    tr = years <= 2018
    te = years >= 2019
    print(f"样本 {len(y)}  训练 {tr.sum()}  测试 {te.sum()}  训练达标率 {y[tr].mean()*100:.1f}%")

    mu = X[tr].mean(axis=0); sd = X[tr].std(axis=0) + 1e-6
    Xs = np.clip((X - mu) / sd, -6, 6).astype(np.float32)

    w = np.zeros(X.shape[1], dtype=np.float32); b = 0.0
    pos_w = 0.5 / y[tr].mean(); neg_w = 0.5 / (1 - y[tr].mean())
    sw = np.where(y[tr] == 1, pos_w, neg_w).astype(np.float32)
    Xt, yt = Xs[tr], y[tr].astype(np.float32)
    lr, l2 = 0.15, 1e-4
    for it in range(400):
        p = 1 / (1 + np.exp(-(Xt @ w + b)))
        g = (p - yt) * sw
        gw = Xt.T @ g / len(yt) + l2 * w
        gb = g.mean()
        w -= lr * gw; b -= lr * gb
        if it % 100 == 0:
            loss = -(sw * (yt * np.log(p + 1e-9) + (1 - yt) * np.log(1 - p + 1e-9))).mean()
            print(f"  iter {it} loss {loss:.4f}", flush=True)

    p_te = 1 / (1 + np.exp(-(Xs[te] @ w + b)))
    print(f"测试期 AUC {auc(y[te], p_te):.4f}")

    # 每日按概率取前 N
    day_te = day[te]
    rows = []
    for topn in (1, 2, 3, 5):
        idx = []
        order = np.lexsort((-p_te, day_te))
        seen = {}
        for i in order:
            d = day_te[i]
            if seen.get(d, 0) < topn:
                seen[d] = seen.get(d, 0) + 1
                idx.append(i)
        idx = np.array(idx)
        yy = y[te][idx]; q2 = r2[te][idx]; q8 = r8[te][idx]
        rows.append({"前N": topn, "笔数": len(idx), "日均": round(len(idx) / len(seen), 2),
                     "达标率%": round(yy.mean() * 100, 1),
                     "摸8%": round((q8 > 0).mean() * 100, 1),
                     "2%档胜率": round((q2 > 0).mean() * 100, 1), "2%档均值": round(q2.mean(), 3),
                     "8%档胜率": round((q8 > 0).mean() * 100, 1), "8%档均值": round(q8.mean(), 3)})
    tab = pd.DataFrame(rows)
    print(tab.to_string(index=False))
    # 基线（测试期全部候选）
    print(f"\n测试期全体候选：达标率 {y[te].mean()*100:.1f}%，2%档胜率 {(r2[te]>0).mean()*100:.1f}%，"
          f"2%档均值 {r2[te].mean():.3f}%")
    tab.to_csv(os.path.join(OUT, "每日精选_模型评估.csv"), index=False, encoding="utf-8-sig")
    np.savez(os.path.join(OUT, "daily_model.npz"), w=w, b=b, mu=mu, sd=sd)


if __name__ == "__main__":
    main()
