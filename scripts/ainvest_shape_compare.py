# -*- coding: utf-8 -*-
"""2026 年信号形态 vs 历史（2026 年前）胜利形态比对。

口径（与用户确认）：
- 标的：AInvest 八策略 SELECTED，securityType == 'ES'（仅股票）
- 胜率：只按「固定持有 30 个交易日」定义，不设止盈止损：
    entryDate 开盘买入 → 第 30 个交易日（entry 为第 1 天）收盘卖出，收益 > 0 算胜
- 历史集：signalDate < 2026-01-01；测试集：2026 年信号（12 月信号因未满 30 日被剔除）

做三件事：
1. 单特征：历史胜利 vs 失败的形态差异（效应量/AUC）、2026 形态相对历史偏移
2. 用历史样本训练「像不像历史胜利形态」的评分（LR / GBDT / kNN），时间外验证 2025，再打 2026
3. 2026 按评分分档看实际胜率（有没有用）
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.neighbors import KNeighborsClassifier  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

# 形态特征（全部相对量，不含价格水平的 ma5/ma20 等绝对值）
FEATS = ["pct", "body_pct", "range_pct", "upper_pct", "lower_pct", "close_pos", "gap_pct", "yang",
         "vr5", "vr20", "r5", "r20", "r60", "dist_ma20", "dist_ma60", "dist_ma200",
         "ma20_slope5", "ma60_slope20", "pos60", "dist_hi60", "pos252", "atr20_pct", "vol20", "mcd_pct"]
CHIP_FEATS = ["chip_n_peaks", "chip_main_share", "chip_width70", "chip_width90", "chip_below", "chip_cover90_up"]


def load():
    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].copy()
    df["win"] = (df.ret30 > 0).astype(int)
    return df


def auc_by_feat(hist, feats):
    y = hist["win"].values
    out = []
    for f in feats:
        x = hist[f].astype(float).fillna(hist[f].median())
        a = roc_auc_score(y, x)
        out.append((f, a, abs(a - 0.5) * 2))
    out.sort(key=lambda t: -t[2])
    return out


def effect(hist, feats):
    """均值差 / 历史标准差；正值 = 胜利样本该特征更高"""
    mu_w = hist[hist.win == 1][feats].mean()
    mu_l = hist[hist.win == 0][feats].mean()
    sd = hist[feats].std()
    return ((mu_w - mu_l) / sd).sort_values(key=np.abs, ascending=False)


def prep(hist, test, feats):
    med = hist[feats].median()
    Xh = hist[feats].apply(pd.to_numeric, errors="coerce").fillna(med)
    Xt = test[feats].apply(pd.to_numeric, errors="coerce").fillna(med)
    sc = StandardScaler().fit(Xh)
    return sc.transform(Xh), sc.transform(Xt)


def bucket(pred, y, ret, n=5, label=""):
    q = pd.qcut(pd.Series(pred).rank(method="first"), n, labels=False)
    rows = []
    for k in range(n):
        m = (q == k).values
        rows.append(dict(bucket=k + 1, n=int(m.sum()), win=float((y[m] > 0).mean() * 100),
                         mean=float(ret[m].mean()), pred=float(np.asarray(pred)[m].mean())))
    t = pd.DataFrame(rows)
    print(f"  [{label}] 分档: n={len(y)}")
    print(t.round(2).to_string(index=False))
    return t


def main():
    df = load()
    hist = df[df.signalDate < "2026-01-01"].copy()
    test = df[df.signalDate >= "2026-01-01"].copy()
    print(f"hist n={len(hist)} win={hist.win.mean()*100:.2f}% mean={hist.ret30.mean():.2f}%")
    print(f"test n={len(test)} win={test.win.mean()*100:.2f}% mean={test.ret30.mean():.2f}%\n")

    feats = [f for f in FEATS if f in df.columns]
    if all(c in df.columns for c in CHIP_FEATS) and df["chip_n_peaks"].notna().sum() > 1000:
        feats += CHIP_FEATS
        print("含筹码特征", CHIP_FEATS)

    # ---------- 1. 单特征 ----------
    print("\n=== 1. 单特征：历史胜利 vs 失败（AUC、效应量），2026 偏移 ===")
    aucs = auc_by_feat(hist, feats)
    eff = effect(hist, feats)
    sd = hist[feats].std()
    shift = ((test[feats].mean() - hist[feats].mean()) / sd).reindex([a[0] for a in aucs])
    header = f"{'feature':18s} {'AUC':>6s} {'方向':>6s} {'效应量d':>8s} {'2026偏移z':>9s} {'hist均值':>10s} {'test均值':>10s}"
    print(header)
    for f, a, _ in aucs:
        print(f"{f:18s} {a:6.3f} {'win高' if a>0.5 else 'win低':>6s} {eff.get(f,0):8.3f} {shift.get(f,0):9.2f} {hist[f].mean():10.3f} {test[f].mean():10.3f}")

    # ---------- 2. 模型 ----------
    print("\n=== 2. 历史训练 -> 时间外验证 ===")
    Xh, Xt = prep(hist, test, feats)
    yh = hist["win"].values
    yt = test["win"].values

    # 内部时间验证：train < 2025 -> valid 2025
    tr_m = (hist.signalDate < "2025-01-01").values
    va_m = (hist.signalDate >= "2025-01-01").values
    Xtr, Xva = Xh[tr_m], Xh[va_m]
    ytr, yva = yh[tr_m], yh[va_m]
    print(f"time-split: train n={len(ytr)} valid-2025 n={len(yva)}")

    models = {}
    models["LR"] = LogisticRegression(C=0.5, max_iter=2000)
    models["HGB"] = HistGradientBoostingClassifier(max_iter=150, max_depth=4, learning_rate=0.05, random_state=0)
    models["KNN"] = KNeighborsClassifier(n_neighbors=300, weights="distance", n_jobs=-1)

    for name, m in models.items():
        m.fit(Xtr, ytr)
        p = m.predict_proba(Xva)[:, 1]
        print(f"\n  {name}  2025 AUC={roc_auc_score(yva, p):.4f}")
        bucket(p, yva, hist.loc[va_m, "ret30"].values, 5, f"{name} 2025")

    # 全历史训练 -> 2026
    print("\n=== 3. 全历史训练 -> 2026 ===")
    preds = {}
    for name, m in models.items():
        m.fit(Xh, yh)
        p = m.predict_proba(Xt)[:, 1]
        preds[name] = p
        print(f"\n  {name}: 2026 AUC={roc_auc_score(yt, p):.4f}  (AUC<0.5 表示反着来)")
        bucket(p, yt, test.ret30.values, 5, f"{name} 2026")
        # top/bottom 20%
        for side in ("top", "bottom"):
            thr = np.quantile(p, 0.8 if side == "top" else 0.2)
            mask = (p >= thr) if side == "top" else (p <= thr)
            print(f"    {side}20%: n={mask.sum()} win={yt[mask].mean()*100:.2f}% mean={test.ret30.values[mask].mean():.2f}%")

    # 组合打分（简单平均三个模型名次）
    from scipy.stats import rankdata
    comb = sum(rankdata(preds[k]) for k in preds) / len(preds)
    print(f"\n  三模型平均名次(ensemble): 2026 AUC={roc_auc_score(yt, comb):.4f}")
    bucket(comb, yt, test.ret30.values, 5, "ensemble 2026")

    test = test.copy()
    for k in preds:
        test[f"pred_{k}"] = preds[k]
    test["pred_ens"] = comb
    test.to_csv("output/ainvest_es_shape_2026_scored.csv", index=False, encoding="utf-8-sig")
    print("\nsaved output/ainvest_es_shape_2026_scored.csv")


if __name__ == "__main__":
    main()
