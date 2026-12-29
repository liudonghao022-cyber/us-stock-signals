# -*- coding: utf-8 -*-
"""AInvest 信号「真实 K 线形态」近邻匹配（对照同花顺形态选股思路）。

上一版用的是 30 个数值特征（涨幅/量比/均线距离/ATR/筹码）的欧氏距离 —— 是指标相似，
不是 K 线形态。这里改成：取信号日往前 N 根日 K 的复权收盘价路径，归一化成
「累计对数收益的 z-score 曲线」，用 Pearson 相关当匹配度（0~100），到历史信号里找最像的。

检验：
- 2026 信号在历史(<2026)信号里的最近邻匹配度、匹配到的历史胜率/均值 vs 2026 实际；
- 按匹配度/匹配胜率分档的 2026 实际胜率，AUC；
- 「越像历史赢家、越不像历史输家」的判别分（margin）有没有用；
- 2023-2025 时间外逐年。
输出：output/ainvest_shape_kline_summary.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)


def build_paths(df, n_list):
    """对每条信号取往前 N 根（含信号日）复权收盘价路径，z-score 归一化、单位化。"""
    out = {n: np.zeros((len(df), n), dtype=np.float32) for n in n_list}
    ok = {n: np.zeros(len(df), dtype=bool) for n in n_list}
    cache = {}
    for tick, g in df.groupby("tick", sort=False):
        p = f"data/bars/{tick}.csv.gz"
        if not os.path.exists(p):
            continue
        b = pd.read_csv(p, usecols=["date", "adjclose"])
        b = b.dropna(subset=["adjclose"])
        dates = b["date"].astype(str).values
        c = b["adjclose"].values.astype(np.float64)
        pos = {d: i for i, d in enumerate(dates)}
        for idx, row in zip(g.index.values, g.itertuples(index=False)):
            i = pos.get(str(row.signalDate))
            if i is None:
                continue
            for n in n_list:
                s = i - n + 1
                if s < 0:
                    continue
                v = np.log(c[s:i + 1])
                v = v - v[0]
                sd = v.std()
                if sd < 1e-8:
                    out[n][idx] = 0
                else:
                    z = (v - v.mean()) / sd
                    nz = np.linalg.norm(z)
                    out[n][idx] = (z / nz).astype(np.float32)
                ok[n][idx] = True
    return out, ok


def topk_sim(Q, H, k):
    """Q,H 行单位化；返回每行 top-k 相似度（降序）与其下标。"""
    nq = len(Q)
    k = min(k, len(H))
    sims = np.empty((nq, k), dtype=np.float32)
    inds = np.empty((nq, k), dtype=np.int32)
    for s in range(0, nq, 512):
        e = min(nq, s + 512)
        S = Q[s:e] @ H.T
        part = np.argpartition(-S, k - 1, axis=1)[:, :k]
        sv = np.take_along_axis(S, part, axis=1)
        order = np.argsort(-sv, axis=1)
        sims[s:e] = np.take_along_axis(sv, order, axis=1)
        inds[s:e] = np.take_along_axis(part, order, axis=1)
    return sims, inds


def topk_mean_sim(Q, H, k):
    sims, _ = topk_sim(Q, H, k)
    return sims.mean(1)


def score_year(df, year, paths, ok, k=200, m=50):
    ref_mask = (df.signalDate < f"{year}-01-01").values & ok
    qry_mask = ((df.signalDate >= f"{year}-01-01") & (df.signalDate < f"{int(year) + 1}-01-01")).values & ok
    ref = df[ref_mask].reset_index(drop=True)
    qry = df[qry_mask].reset_index(drop=True)
    H = paths[ref_mask]
    Q = paths[qry_mask]
    # 全量近邻
    sims, inds = topk_sim(Q, H, k)
    wr = ref["win"].values[inds].mean(1)
    rr = ref["ret30"].values[inds].mean(1)
    sim_mean = sims.mean(1)
    # 与历史赢家/输家各自最近 m 个的相似度
    hw = H[ref["win"].values == 1]
    hl = H[ref["win"].values == 0]
    sw = topk_mean_sim(Q, hw, m)
    sl = topk_mean_sim(Q, hl, m)
    margin = sw - sl
    y = (qry.ret30.values > 0).astype(int)
    r = qry.ret30.values
    res = dict(
        year=year, n=int(len(qry)), base=float(y.mean() * 100), base_ret=float(r.mean()),
        auc_sim=float(roc_auc_score(y, sim_mean)),
        auc_wr=float(roc_auc_score(y, wr)),
        auc_margin=float(roc_auc_score(y, margin)),
        auc_mret=float(roc_auc_score(y, rr)),
        sp_sim=float(spearmanr(sim_mean, r).statistic),
        sp_wr=float(spearmanr(wr, r).statistic),
        sp_margin=float(spearmanr(margin, r).statistic),
    )
    # 分位表（按匹配胜率 wr）
    q5 = pd.qcut(pd.Series(wr).rank(method="first"), 5, labels=False).values
    buckets = []
    for b in range(5):
        mk = q5 == b
        buckets.append(dict(q=b + 1, n=int(mk.sum()), sim=float(sim_mean[mk].mean()),
                            pred_win=float(wr[mk].mean() * 100), pred_ret=float(rr[mk].mean()),
                            act_win=float(y[mk].mean() * 100), act_ret=float(r[mk].mean()),
                            act_med=float(np.median(r[mk]))))
    return res, buckets, qry, sims, inds, ref, (sim_mean, wr, margin, sw, sl)


def main():
    t0 = time.time()
    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].reset_index(drop=True)
    df["win"] = (df.ret30 > 0).astype(int)
    n_list = [10, 20, 25, 40, 60]
    print("构建 K 线路径...", flush=True)
    paths, ok = build_paths(df, n_list)
    print("完成 %.1fs" % (time.time() - t0), flush=True)
    summary = {}
    for n in n_list:
        t1 = time.time()
        res, buckets, qry, sims, inds, ref, sc = score_year(df, "2026", paths[n], ok[n], k=200, m=50)
        # 也存 2023-2025 OOS 简表
        oos = []
        for y in ["2023", "2024", "2025"]:
            o, _, _, _, _, _, _ = score_year(df, y, paths[n], ok[n], k=200, m=50)
            oos.append({k: v for k, v in o.items() if k != "year"} | {"year": y})
        summary[str(n)] = dict(main=res, buckets=buckets, oos=oos)
        print(f"\n=== N={n} 根K线 === ({time.time()-t1:.1f}s)", flush=True)
        print(f"2026 n={res['n']} base={res['base']:.2f}% | AUC sim={res['auc_sim']:.3f} wr={res['auc_wr']:.3f} margin={res['auc_margin']:.3f} | spearman sim={res['sp_sim']:.3f} wr={res['sp_wr']:.3f} margin={res['sp_margin']:.3f}", flush=True)
        for b in buckets:
            print(f"  Q{b['q']} n={b['n']:4d} 平均匹配度={b['sim']*100:5.1f} 匹配胜率={b['pred_win']:5.1f}% 匹配均值={b['pred_ret']:5.2f}% | 2026胜率={b['act_win']:5.1f}% 均值={b['act_ret']:5.2f}%", flush=True)
        for o in oos:
            print(f"  OOS {o['year']}: AUC sim={o['auc_sim']:.3f} wr={o['auc_wr']:.3f} margin={o['auc_margin']:.3f} | base={o['base']:.1f}%", flush=True)
        if n == 25:
            # 保存逐条（N=25 主口径）与样例
            sim_mean, wr, margin, sw, sl = sc
            out = qry.copy()
            out["shape_sim_top200"] = sim_mean
            out["shape_match_win"] = wr
            out["shape_margin_winloss"] = margin
            out["shape_sim_win50"] = sw
            out["shape_sim_loss50"] = sl
            out.to_csv("output/ainvest_shape_kline_2026.csv", index=False, encoding="utf-8-sig")
            # 匹配度最高/最低样例（附最近 5 个历史邻居）
            ex = []
            order = np.argsort(-wr)
            for tag, js in [("高", order[:3]), ("低", order[-3:])]:
                for j in js:
                    row = qry.iloc[j]
                    nb = []
                    for q in range(5):
                        b = inds[j, q]
                        hr = ref.iloc[b]
                        nb.append(dict(tick=str(hr.tick), d=str(hr.signalDate), sim=float(sims[j, q] * 100),
                                       ret30=float(hr.ret30), strat=str(hr.strategyCode)))
                    ex.append(dict(side=tag, tick=str(row.tick), d=str(row.signalDate), strat=str(row.strategyCode),
                                   sim=float(sim_mean[j] * 100), match_win=float(wr[j] * 100),
                                   ret30=float(row.ret30), neighbors=nb))
            summary["examples_N25"] = ex
            print("\n样例（N=25）匹配胜率最高/最低：", flush=True)
            for e in ex:
                print(f"  [{e['side']}] {e['tick']} {e['d']} {e['strat']} 匹配度={e['sim']:.1f} 匹配胜率={e['match_win']:.1f}% 2026收益={e['ret30']:.2f}% | 邻居: " +
                      ", ".join(f"{x['tick']} {x['d']} {x['sim']:.1f}% {x['ret30']:.1f}%" for x in e["neighbors"][:3]), flush=True)
    with open("output/ainvest_shape_kline_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(f"\n全部完成 {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
