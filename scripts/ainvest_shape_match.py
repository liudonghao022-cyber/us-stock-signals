# -*- coding: utf-8 -*-
"""2026 信号形态 → 历史形态近邻匹配（analog matching）评级测试。

问题：把 2026 年每个信号「信号日当天的形态」拿去和历史上（<2026）所有信号日的形态比对，
找最像的 k 个历史邻居；看这些匹配上的历史形态后来 30 日收益如何，2026 自己后来收益如何；
「匹配到的历史胜率」能不能当作信号评级标准。

口径：
- 标的：AInvest 八策略 SELECTED，securityType=ES（仅股票）
- 胜负：entryDate 开盘买 → 第 30 个交易日收盘卖，ret30>0 算胜，不设止盈止损、不扣费
- 形态特征：信号日当天可得的相对量（涨幅/K线形态/量比/均线距离/区间位置/波动/筹码）
- 距离：历史样本上做 1%/99% 缩尾 + z-score（缺失填历史中位），欧氏距离

输出：
- output/ainvest_shape_match_2026.csv    每条 2026 信号的匹配结果
- output/ainvest_shape_match_summary.json 汇总（分档/稳定性/逐年）
- output/ainvest_shape_match_oos.csv      2023-2026 逐年诊断
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import rankdata, spearmanr
from sklearn.metrics import roc_auc_score

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

PV_FEATS = ["pct", "body_pct", "range_pct", "upper_pct", "lower_pct", "close_pos", "gap_pct", "yang",
            "vr5", "vr20", "r5", "r20", "r60", "dist_ma20", "dist_ma60", "dist_ma200",
            "ma20_slope5", "ma60_slope20", "pos60", "dist_hi60", "pos252", "atr20_pct", "vol20", "mcd_pct"]
CHIP_FEATS = ["chip_n_peaks", "chip_main_share", "chip_width70", "chip_width90", "chip_below", "chip_cover90_up"]


def load_data():
    df = pd.read_csv(os.path.join(BASE, "output", "ainvest_es_shape.csv"))
    df = df[df.ret30.notna()].copy()
    df["win"] = (df.ret30 > 0).astype(int)
    return df


def build_xy(ref, qry, feats):
    """参考集统计量（中位/1%99%/均值/标准差）→ 标准化矩阵。"""
    H = ref[feats].apply(pd.to_numeric, errors="coerce")
    Q = qry[feats].apply(pd.to_numeric, errors="coerce")
    med = H.median()
    H = H.fillna(med).fillna(0)
    Q = Q.fillna(med).fillna(0)
    lo, hi = H.quantile(0.01), H.quantile(0.99)
    H = H.clip(lo, hi, axis=1)
    Q = Q.clip(lo, hi, axis=1)
    mu = H.mean()
    sd = H.std().replace(0, 1).fillna(1)
    H = ((H - mu) / sd).clip(-4, 4)
    Q = ((Q - mu) / sd).clip(-4, 4)
    return H.values.astype(np.float64), Q.values.astype(np.float64)


def knn_match(H, Q, k=200, chunk=512, exclude=None):
    """返回每条 query 的 k 个最近邻下标与欧氏距离。exclude=每条 query 在 H 中的自身下标（自测时用）。"""
    Rn = (H ** 2).sum(1)
    Qn = (Q ** 2).sum(1)
    nq = len(Q)
    kk = min(k + (1 if exclude is not None else 0), len(H))
    out_i = np.empty((nq, kk), dtype=np.int32)
    out_d = np.empty((nq, kk), dtype=np.float32)
    for s in range(0, nq, chunk):
        e = min(nq, s + chunk)
        D = Qn[s:e, None] + Rn[None, :] - 2 * Q[s:e] @ H.T
        np.maximum(D, 0, out=D)
        part = np.argpartition(D, kk - 1, axis=1)[:, :kk]
        dd = np.take_along_axis(D, part, axis=1)
        order = np.argsort(dd, axis=1)
        out_i[s:e] = np.take_along_axis(part, order, axis=1)
        out_d[s:e] = np.sqrt(np.take_along_axis(dd, order, axis=1))
    if exclude is not None:
        keep_i = np.empty((nq, k), dtype=np.int32)
        keep_d = np.empty((nq, k), dtype=np.float32)
        for j in range(nq):
            row_i, row_d = out_i[j], out_d[j]
            hit = np.where(row_i == exclude[j])[0]
            if len(hit):
                h = hit[0]
                keep_i[j] = np.delete(row_i, h)[:k]
                keep_d[j] = np.delete(row_d, h)[:k]
            else:
                keep_i[j] = row_i[:k]
                keep_d[j] = row_d[:k]
        return keep_i, keep_d
    return out_i, out_d


def agg_metrics(idx, dist, hist):
    w = hist["win"].values[idx]
    r = hist["ret30"].values[idx]
    return {
        "match_winrate": w.mean(1),
        "match_ret_mean": r.mean(1),
        "match_ret_med": np.median(r, axis=1),
        "match_dist": dist.mean(1),
        "match_near_dist": dist[:, 0],
    }


def bucket_table(test, mw, mret, bins=None, labels=None):
    mw = np.asarray(mw, dtype=float)
    mret = np.asarray(mret, dtype=float)
    y = (test.ret30 > 0).values
    r = test.ret30.values
    if bins is None:
        q = pd.qcut(pd.Series(mw).rank(method="first"), 5, labels=False).values
        labels = ["Q1 最低", "Q2", "Q3", "Q4", "Q5 最高"]
        masks = [(q == i) for i in range(5)]
    else:
        q = pd.cut(pd.Series(mw), bins, labels=labels)
        masks = [(q == lab).fillna(False).values for lab in labels]
    rows = []
    for lab, m in zip(labels, masks):
        n = int(m.sum())
        if n == 0:
            rows.append(dict(label=str(lab), n=0))
            continue
        rows.append(dict(
            label=str(lab), n=n,
            match_win=float(mw[m].mean() * 100),
            match_ret=float(mret[m].mean()),
            actual_win=float(y[m].mean() * 100),
            actual_ret=float(r[m].mean()),
            actual_med=float(np.median(r[m])),
        ))
    return rows


def diag(ref, qry, feats, k=200):
    """一次匹配 + 汇总诊断（含组合分 match_winrate - 0.02*dist）。"""
    H, Q = build_xy(ref, qry, feats)
    idx, dist = knn_match(H, Q, k=k)
    m = agg_metrics(idx, dist, ref)
    y = (qry.ret30 > 0).values
    r = qry.ret30.values
    mw, ds = m["match_winrate"], m["match_dist"]
    combo = mw - 0.02 * ds
    q5 = pd.qcut(pd.Series(mw).rank(method="first"), 5, labels=False).values
    qd = pd.qcut(pd.Series(ds).rank(method="first"), 5, labels=False).values
    out = dict(
        n=int(len(qry)), base=float(y.mean() * 100), base_ret=float(r.mean()),
        auc_mw=float(roc_auc_score(y, mw)),
        auc_negd=float(roc_auc_score(y, -ds)),
        auc_combo=float(roc_auc_score(y, combo)),
        auc_mret=float(roc_auc_score(y, m["match_ret_mean"])),
        spearman=float(spearmanr(combo, r).statistic),
        q1=float(y[q5 == 0].mean() * 100), q5=float(y[q5 == 4].mean() * 100),
        d1=float(y[qd == 0].mean() * 100), d5=float(y[qd == 4].mean() * 100),
        top10=float(y[combo >= np.percentile(combo, 90)].mean() * 100),
        bot10=float(y[combo <= np.percentile(combo, 10)].mean() * 100),
    )
    return out, m, idx, dist, combo


def fmt_row(name, d):
    return (f"{name:13s} n={d['n']:5d} base={d['base']:5.1f}% "
            f"AUC(mw)={d['auc_mw']:.3f} AUC(-d)={d['auc_negd']:.3f} AUC(combo)={d['auc_combo']:.3f} | "
            f"Q1={d['q1']:.1f} Q5={d['q5']:.1f} ({d['q5']-d['q1']:+.1f}) "
            f"D1={d['d1']:.1f} D5={d['d5']:.1f} ({d['d1']-d['d5']:+.1f}) | "
            f"top10={d['top10']:.1f} bot10={d['bot10']:.1f} ({d['top10']-d['bot10']:+.1f})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    df = load_data()
    hist = df[df.signalDate < "2026-01-01"].reset_index(drop=True)
    test = df[df.signalDate >= "2026-01-01"].reset_index(drop=True)
    feats_pv = [f for f in PV_FEATS if f in df.columns]
    feats_all = feats_pv + [f for f in CHIP_FEATS if f in df.columns]
    print(f"hist {len(hist)} win {hist.win.mean()*100:.2f}% | 2026 {len(test)} win {test.win.mean()*100:.2f}%", flush=True)

    # ---------- 配置对比 ----------
    configs = {}
    for name, fs, k in [("PV", feats_pv, 200), ("PV+筹码", feats_all, 200),
                        ("PV k=50", feats_pv, 50), ("PV k=400", feats_pv, 400),
                        ("PV+筹码 k=50", feats_all, 50), ("PV+筹码 k=400", feats_all, 400)]:
        d, m, idx, dist, combo = diag(hist, test, fs, k=k)
        configs[name] = d
        print(fmt_row(name, d), flush=True)
    main_name = "PV+筹码"
    d26, m, idx, dist, combo = diag(hist, test, feats_all, k=200)

    # ---------- 2026 主结果 ----------
    rows = bucket_table(test, m["match_winrate"], m["match_ret_mean"])
    print(f"\n=== 2026 按匹配胜率五分位（{main_name}, k=200） ===")
    for r in rows:
        print(f"  {r['label']:8s} n={r['n']:4d} 匹配历史胜率={r['match_win']:5.1f}% 匹配历史均值={r['match_ret']:6.2f}% | "
              f"2026实际胜率={r['actual_win']:5.1f}% 均值={r['actual_ret']:6.2f}% 中位={r['actual_med']:5.2f}%")

    bins = [-1, 0.50, 0.53, 0.56, 0.59, 1.01]
    labels = ["E <50%", "D 50~53%", "C 53~56%", "B 56~59%", "A ≥59%"]
    rows_fix = bucket_table(test, m["match_winrate"], m["match_ret_mean"], bins=bins, labels=labels)
    print("\n=== 固定阈值档 ===")
    for r in rows_fix:
        if r["n"]:
            print(f"  {r['label']:10s} n={r['n']:4d} 匹配胜率={r['match_win']:5.1f}% | 2026胜率={r['actual_win']:5.1f}% 均值={r['actual_ret']:6.2f}%")

    # 十分位（看两头）
    q10 = pd.qcut(pd.Series(m["match_winrate"]).rank(method="first"), 10, labels=False).values
    dec = []
    for i in range(10):
        s = q10 == i
        dec.append(dict(q=int(i), n=int(s.sum()), match_win=float(m["match_winrate"][s].mean() * 100),
                        actual_win=float(test.win.values[s].mean() * 100), actual_ret=float(test.ret30.values[s].mean())))
    print("\n=== 十分位 2026 ===")
    print("  " + " ".join(f"{x['actual_win']:.1f}" for x in dec))

    # ---------- 匹配距离 / 有没有先例 ----------
    rng = np.random.default_rng(7)
    samp = rng.choice(len(hist), size=min(1500, len(hist)), replace=False)
    Hs, Qs = build_xy(hist, hist.iloc[samp], feats_all)
    si, sd = knn_match(Hs, Qs, k=200, exclude=samp)
    dself = sd.mean(1)
    d2026 = m["match_dist"]
    print("\n=== 匹配距离（到最近 200 个历史邻居的平均欧氏距离）===")
    print("  2026 : mean %.2f p10 %.2f p50 %.2f p90 %.2f | nearest p50 %.2f" % (
        d2026.mean(), np.percentile(d2026, 10), np.percentile(d2026, 50), np.percentile(d2026, 90), np.percentile(m["match_near_dist"], 50)))
    print("  历史自测: mean %.2f p10 %.2f p50 %.2f p90 %.2f | nearest p50 %.2f" % (
        dself.mean(), np.percentile(dself, 10), np.percentile(dself, 50), np.percentile(dself, 90), np.percentile(sd[:, 0], 50)))
    # 覆盖率：2026 最近邻距离 <= 历史自测最近邻 95 分位
    thr = np.percentile(sd[:, 0], 95)
    cov = float((m["match_near_dist"] <= thr).mean() * 100)
    print(f"  2026 最近邻距离 <= 历史自测95分位({thr:.2f}) 的占比: {cov:.1f}%")

    # ---------- 逐策略 AUC ----------
    print("\n=== 2026 各策略内 AUC（全局匹配胜率） ===")
    strat_rows = []
    for k_, g in test.groupby("strategyCode"):
        if len(g) < 80:
            continue
        pos = g.index.values
        auc = roc_auc_score((g.ret30 > 0).values, m["match_winrate"][pos])
        strat_rows.append(dict(strategy=k_, n=int(len(g)), auc=float(auc), base=float(g.win.mean() * 100),
                               match_win=float(m["match_winrate"][pos].mean() * 100)))
        print(f"  {k_:22s} n={len(g):5d} 基准={g.win.mean()*100:5.1f}% AUC={auc:.3f} 平均匹配胜率={m['match_winrate'][pos].mean()*100:5.1f}%")

    # 同策略内匹配
    print("\n=== 同策略内匹配（2026） ===")
    for strat, gq in test.groupby("strategyCode"):
        ref = hist[hist.strategyCode == strat]
        if len(ref) < 300 or len(gq) < 80:
            continue
        dd, _, _, _, _ = diag(ref.reset_index(drop=True), gq.reset_index(drop=True), feats_all, k=min(200, len(ref)))
        print(f"  {strat:22s} ref={len(ref):5d} q={len(gq):4d} AUC={dd['auc_mw']:.3f} base={dd['base']:.1f}%")

    # ---------- 时间外逐年 ----------
    oos = []
    print("\n=== 逐年诊断（参考=该年之前全部，测试=该年） ===")
    for y_ in ["2023", "2024", "2025", "2026"]:
        ref = df[df.signalDate < f"{y_}-01-01"]
        qry = df[(df.signalDate >= f"{y_}-01-01") & (df.signalDate < f"{int(y_)+1}-01-01")]
        qry = qry[qry.ret30.notna()]
        dd, mm, _, _, _ = diag(ref.reset_index(drop=True), qry.reset_index(drop=True), feats_all, k=200)
        dd["year"] = y_
        oos.append(dd)
        print(fmt_row(y_, dd))
    pd.DataFrame(oos).to_csv(os.path.join(BASE, "output", "ainvest_shape_match_oos.csv"), index=False, encoding="utf-8-sig")

    # ---------- 保存 2026 逐条 ----------
    out = test.copy()
    out["match_winrate"] = m["match_winrate"]
    out["match_ret_mean"] = m["match_ret_mean"]
    out["match_ret_med"] = m["match_ret_med"]
    out["match_dist"] = m["match_dist"]
    out["match_near_dist"] = m["match_near_dist"]
    out["match_score"] = combo
    out["rating"] = pd.cut(pd.Series(m["match_winrate"]), bins=bins, labels=["E", "D", "C", "B", "A"])
    out.to_csv(os.path.join(BASE, "output", "ainvest_shape_match_2026.csv"), index=False, encoding="utf-8-sig")

    # ---------- 增量价值：相对已知因子（-ATR + 筹码主峰） ----------
    def rank_auc(yv, *arrs):
        return float(roc_auc_score(yv, sum(rankdata(a) for a in arrs)))
    incr = []
    for y_ in ["2024", "2025", "2026"]:
        ref = df[df.signalDate < f"{y_}-01-01"].reset_index(drop=True)
        qry = df[(df.signalDate >= f"{y_}-01-01") & (df.signalDate < f"{int(y_) + 1}-01-01")].reset_index(drop=True)
        qry = qry[qry.ret30.notna()].reset_index(drop=True)
        dd, mm, _, _, _ = diag(ref, qry, feats_all, k=200)
        yy = (qry.ret30 > 0).values
        atr = qry["atr20_pct"].fillna(qry["atr20_pct"].median()).values
        chip = qry["chip_main_share"].fillna(qry["chip_main_share"].median()).values
        row = dict(year=y_, auc_mw=float(roc_auc_score(yy, mm["match_winrate"])),
                   auc_known=rank_auc(yy, -atr, chip),
                   auc_both=rank_auc(yy, mm["match_winrate"], -atr, chip))
        incr.append(row)
        print(f"  增量 {y_}: mw={row['auc_mw']:.3f} 已知(-ATR+主峰)={row['auc_known']:.3f} 合并={row['auc_both']:.3f}")
    mw_pct = m["match_winrate"]
    low = test[mw_pct <= np.percentile(mw_pct, 20)]
    hi_ = test[mw_pct >= np.percentile(mw_pct, 80)]
    prof_cols = ["atr20_pct", "range_pct", "pct", "r60", "vr20", "chip_main_share", "chip_width70", "pos252", "vol20"]
    profile = {c: dict(low=float(low[c].mean()), high=float(hi_[c].mean()), all=float(test[c].mean())) for c in prof_cols}

    # ---------- 样例 ----------
    ex_rows = []
    order = np.argsort(-m["match_winrate"])
    for tag, js in [("高", order[:3]), ("低", order[-3:])]:
        print(f"\n=== 样例：评级{tag} 3 条 ===")
        for j in js:
            row = test.iloc[j]
            nb_list = []
            print(f"  {row.tick} {row.signalDate} {row.strategyCode} 匹配胜率={m['match_winrate'][j]*100:.1f}% 2026收益={row.ret30:.2f}%")
            for rank_i, b in enumerate(idx[j][:5]):
                hr = hist.iloc[b]
                dist_b = float(np.sqrt(((dist[j][rank_i]) ** 2)))  # 已是欧氏距离
                nb_list.append(dict(tick=str(hr.tick), d=str(hr.signalDate), ret30=float(hr.ret30),
                                    strat=str(hr.strategyCode), dist=float(dist_b)))
                print(f"      邻居 {hr.tick} {hr.signalDate} {hr.strategyCode} ret30={hr.ret30:.2f}%")
            ex_rows.append(dict(side=tag, tick=str(row.tick), d=str(row.signalDate), strat=str(row.strategyCode),
                                match_win=float(m["match_winrate"][j] * 100), ret30=float(row.ret30),
                                dist=float(m["match_dist"][j]), neighbors=nb_list))

    # ---------- 汇总 JSON ----------
    summary = dict(
        n_hist=int(len(hist)), n_test=int(len(test)),
        base_hist_win=float(hist.win.mean() * 100), base_test_win=float(test.win.mean() * 100),
        base_hist_ret=float(hist.ret30.mean()), base_test_ret=float(test.ret30.mean()),
        configs=configs, main=d26,
        buckets2026=rows, fixed2026=rows_fix, deciles2026=dec,
        strat2026=strat_rows,
        dist2026=dict(mean=float(d2026.mean()), p10=float(np.percentile(d2026, 10)), p50=float(np.percentile(d2026, 50)),
                      p90=float(np.percentile(d2026, 90)), near_p50=float(np.percentile(m["match_near_dist"], 50))),
        dist_hist=dict(mean=float(dself.mean()), p10=float(np.percentile(dself, 10)), p50=float(np.percentile(dself, 50)),
                       p90=float(np.percentile(dself, 90)), near_p50=float(np.percentile(sd[:, 0], 50))),
        coverage=dict(thr=float(thr), share=float(cov)),
        incremental=incr, profile=profile, examples=ex_rows,
        oos=oos,
    )
    with open(os.path.join(BASE, "output", "ainvest_shape_match_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(f"\n完成，用时 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
