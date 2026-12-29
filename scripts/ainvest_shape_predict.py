# -*- coding: utf-8 -*-
"""AInvest 信号「严格历史池」K线形态匹配预测（walk-forward）。

口径（按用户要求）：
- 对每条信号，匹配池 = 日期严格早于该信号的全部历史信号（同一天不互相参考）。
- 形态：信号日前 25 根日 K 复权收盘价累计对数收益路径，z-score 后按 Pearson 相关当匹配度。
- 在匹配池取最像的 k=200 条历史信号：
  1) 上涨概率：邻居中 30 日上涨的比例（等权 / 相似度加权）；
  2) 成功涨幅：邻居中上涨信号的 30 日平均收益率（等权 / 相似度加权）。
- 与实际（固定持有 30 交易日，收益>0 算胜）逐条对账：
  - 概率校准（分档、AUC、Brier）；
  - 成功涨幅对账（分档、相关、MAE）；
  - 逐年 2022-2026 稳定性。
输出：output/ainvest_shape_predict.csv / _summary.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
sys.path.insert(0, BASE)

from scripts.ainvest_shape_kline import build_paths  # noqa: E402

K = 200
N_BARS = 25


def walkforward(df, paths, ok, k=K, min_pool=500, start_date="2022-01-01"):
    """按交易日严格 walk-forward，返回逐条预测表。"""
    n = len(df)
    out = dict(
        pred_win_eq=np.full(n, np.nan), pred_win_w=np.full(n, np.nan),
        pred_gain_eq=np.full(n, np.nan), pred_gain_w=np.full(n, np.nan),
        pred_ev_w=np.full(n, np.nan), pred_loss_w=np.full(n, np.nan),
        sim_mean=np.full(n, np.nan), pool_size=np.zeros(n, dtype=np.int32),
    )
    dates = df["signalDate"].values
    win = df["win"].values.astype(np.float32)
    ret = df["ret30"].values.astype(np.float32)
    use = ok.copy()
    # 需要日期有序
    order = np.argsort(dates, kind="stable")
    df2 = df.iloc[order].reset_index(drop=True)
    P = paths[order]
    use = use[order]
    w2 = win[order]
    r2 = ret[order]
    d2 = df2["signalDate"].values
    uniq = pd.Index(d2).unique().sort_values()
    # 每天结束位置
    end_pos = df2.groupby("signalDate", sort=True).size().cumsum().values
    day_dates = df2.groupby("signalDate", sort=True).size().index.values
    qpos = 0
    for d, ep in zip(day_dates, end_pos):
        sp = qpos
        qpos = ep
        if str(d) < start_date:
            continue
        if sp < min_pool:
            continue
        day_rows = np.arange(sp, qpos)
        valid_rows = day_rows[use[sp:qpos]]
        if len(valid_rows) == 0:
            continue
        Q = P[valid_rows]
        H = P[:sp]
        # 相似度矩阵（已单位化，点积即 Pearson 相关）
        S = Q @ H.T
        kk = min(k, sp)
        part = np.argpartition(-S, kk - 1, axis=1)[:, :kk]
        sv = np.take_along_axis(S, part, axis=1)
        od = np.argsort(-sv, axis=1)
        sims = np.take_along_axis(sv, od, axis=1).astype(np.float64)
        inds = np.take_along_axis(part, od, axis=1)
        sw = w2[inds]
        sr = r2[inds]
        wgt = np.clip(sims, 0, None)
        wgt2 = wgt ** 2
        sw_sum = wgt2.sum(1)
        sw_sum = np.where(sw_sum <= 1e-12, 1e-12, sw_sum)
        # 等权
        out["pred_win_eq"][valid_rows] = sw.mean(1)
        win_cnt = sw.sum(1)
        out["pred_gain_eq"][valid_rows] = np.where(win_cnt > 0, (sr * sw).sum(1) / np.maximum(win_cnt, 1), np.nan)
        # 相似度平方加权
        out["pred_win_w"][valid_rows] = (wgt2 * sw).sum(1) / sw_sum
        out["pred_gain_w"][valid_rows] = np.where(
            (wgt2 * sw).sum(1) > 1e-12,
            (wgt2 * sr * sw).sum(1) / np.maximum((wgt2 * sw).sum(1), 1e-12),
            np.nan,
        )
        out["pred_loss_w"][valid_rows] = np.where(
            (wgt2 * (1 - sw)).sum(1) > 1e-12,
            (wgt2 * sr * (1 - sw)).sum(1) / np.maximum((wgt2 * (1 - sw)).sum(1), 1e-12),
            np.nan,
        )
        out["pred_ev_w"][valid_rows] = (wgt2 * sr).sum(1) / sw_sum
        out["sim_mean"][valid_rows] = sims.mean(1)
        out["pool_size"][valid_rows] = sp
        qpos = ep
    return out, df2


def eval_pred(d, label):
    """对一份预测表做对账评估。"""
    d = d[d.pred_win_w.notna()].copy()
    y = (d.ret30 > 0).astype(int).values
    r = d.ret30.values
    base = y.mean()
    rp = d.pred_win_w.values
    rpe = d.pred_win_eq.values
    gw = d.pred_gain_w.values
    ge = d.pred_gain_eq.values
    res = dict(label=label, n=int(len(d)), base_win=float(base * 100), base_ret=float(r.mean()),
               pred_win_mean=float(rp.mean() * 100), pred_win_eq_mean=float(rpe.mean() * 100),
               auc_win=float(roc_auc_score(y, rp)), auc_win_eq=float(roc_auc_score(y, rpe)),
               brier=float(np.mean((rp - y) ** 2)), brier_base=float(np.mean((base - y) ** 2)),
               sp_win=float(spearmanr(rp, r).statistic), sp_win_eq=float(spearmanr(rpe, r).statistic),
               win_bias_pp=float((rp.mean() - base) * 100))
    # 概率校准（五分位）
    q = pd.qcut(pd.Series(rp).rank(method="first"), 5, labels=False).values
    b = []
    for i in range(5):
        m = q == i
        b.append(dict(q=i + 1, n=int(m.sum()), pred_win=float(rp[m].mean() * 100), pred_win_eq=float(rpe[m].mean() * 100),
                      act_win=float(y[m].mean() * 100), act_ret=float(r[m].mean()),
                      act_med=float(np.median(r[m])), pred_gain=float(gw[m].mean()),
                      act_gain=float(r[m & (y == 1)].mean()) if (m & (y == 1)).any() else None,
                      pred_ev=float(d.pred_ev_w.values[m].mean())))
    res["win_buckets"] = b
    # 成功涨幅分位表
    qg = pd.qcut(pd.Series(np.where(np.isnan(gw), np.nanmedian(gw), gw)).rank(method="first"), 5, labels=False).values
    bg = []
    for i in range(5):
        m = qg == i
        mw = m & (y == 1)
        ml = m & (y == 0)
        bg.append(dict(q=i + 1, n=int(m.sum()), pred_gain=float(gw[m].mean()), pred_gain_eq=float(ge[m].mean()),
                       act_gain=float(r[mw].mean()) if mw.any() else None,
                       act_gain_med=float(np.median(r[mw])) if mw.any() else None,
                       act_ret=float(r[m].mean()), act_win=float(y[m].mean() * 100),
                       act_loss=float(r[ml].mean()) if ml.any() else None))
    res["gain_buckets"] = bg
    # 成功涨幅预测 vs 实际赢家收益
    mw = y == 1
    valid = ~np.isnan(gw)
    res["gain_sp"] = float(spearmanr(gw[valid], r[valid]).statistic)
    res["gain_sp_win"] = float(spearmanr(gw[mw & valid], r[mw & valid]).statistic)
    res["gain_mae_win"] = float(np.mean(np.abs(gw[mw & valid] - r[mw & valid])))
    res["gain_bias_win"] = float(np.mean(gw[mw & valid] - r[mw & valid]))
    res["act_gain_mean"] = float(r[mw].mean())
    res["act_loss_mean"] = float(r[~mw].mean())
    res["pred_gain_mean"] = float(gw[valid].mean())
    # 成功/失败条件对账：预测成功涨幅 vs 实际成功涨幅（赢家子集）
    res["win_rate_win"] = float(y.mean() * 100)
    # EV 估算 = pred_win*pred_gain + (1-pred_win)*pred_loss（用预测的失败均值）
    pl = d.pred_loss_w.values
    ev_hat = rp * gw + (1 - rp) * pl
    res["ev_hat_mean"] = float(np.nanmean(ev_hat))
    res["ev_act_mean"] = float(r.mean())
    res["ev_sp"] = float(spearmanr(ev_hat, r).statistic) if np.nanstd(ev_hat) > 0 else None
    res["ev_mae"] = float(np.nanmean(np.abs(ev_hat - r)))
    return res


def main():
    t0 = time.time()
    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].reset_index(drop=True)
    df["win"] = (df.ret30 > 0).astype(int)
    print("行数", len(df), "日期", df.signalDate.min(), df.signalDate.max(), flush=True)
    print("构建 %d 根 K 线路径..." % N_BARS, flush=True)
    paths, ok = build_paths(df, [N_BARS])
    P = paths[N_BARS]
    okm = ok[N_BARS]
    print("路径完成 %.1fs, 有效 %d / %d" % (time.time() - t0, okm.sum(), len(df)), flush=True)
    out, df2 = walkforward(df, P, okm, k=K, start_date="2022-01-01")
    pred = df2.copy()
    for k_, v in out.items():
        pred[k_] = v
    pred["year"] = pred.signalDate.str[:4]
    pred["win"] = (pred.ret30 > 0).astype(int)
    pred.to_csv("output/ainvest_shape_predict.csv", index=False, encoding="utf-8-sig")
    print("walk-forward 完成 %.1fs，有效预测 %d 条" % (time.time() - t0, pred.pred_win_w.notna().sum()), flush=True)

    summary = {}
    # 2026 主口径
    d26 = pred[pred.year == "2026"]
    s26 = eval_pred(d26, "2026")
    summary["2026"] = s26
    # 逐年
    years = []
    for y in ["2022", "2023", "2024", "2025", "2026"]:
        dy = pred[pred.year == y]
        if len(dy) < 100:
            continue
        ey = eval_pred(dy, y)
        years.append({k_: v for k_, v in ey.items() if k_ not in ("win_buckets", "gain_buckets")})
    summary["by_year"] = years
    # 2023-2026 合并
    s_all = eval_pred(pred[pred.year >= "2023"], "2023-2026")
    summary["2023_2026"] = s_all
    # 2022-2026 合并
    s_full = eval_pred(pred, "2022-2026")
    summary["all"] = s_full

    # 打印
    print("\n================ 2026 主结果 ================", flush=True)
    print(f"n={s26['n']} 实际胜率={s26['base_win']:.2f}% 预测胜率(加权)={s26['pred_win_mean']:.2f}% 预测胜率(等权)={s26['pred_win_eq_mean']:.2f}%", flush=True)
    print(f"AUC(加权)={s26['auc_win']:.3f} AUC(等权)={s26['auc_win_eq']:.3f} Brier={s26['brier']:.4f} (基准 {s26['brier_base']:.4f})", flush=True)
    print(f"实际赢家均值={s26['act_gain_mean']:.2f}% 预测成功涨幅均值={s26['pred_gain_mean']:.2f}% 偏差={s26['gain_bias_win']:.2f}pp MAE={s26['gain_mae_win']:.2f}pp", flush=True)
    print(f"成功涨幅预测 vs 实际赢家收益 spearman={s26['gain_sp_win']:.3f}; vs 全体收益 spearman={s26['gain_sp']:.3f}", flush=True)
    print("\n--- 按预测上涨概率五分位 ---", flush=True)
    for b in s26["win_buckets"]:
        print(f"  Q{b['q']} n={b['n']:4d} 预测胜率={b['pred_win']:.2f}% 预测等权={b['pred_win_eq']:.2f}% 实际胜率={b['act_win']:.2f}% 实际均值={b['act_ret']:.2f}% 预测成功涨幅={b['pred_gain']:.2f}% 实际赢家均值={b['act_gain'] if b['act_gain'] is None else round(b['act_gain'],2)}", flush=True)
    print("\n--- 按预测成功涨幅五分位 ---", flush=True)
    for b in s26["gain_buckets"]:
        print(f"  Q{b['q']} n={b['n']:4d} 预测成功涨幅={b['pred_gain']:.2f}% 实际赢家均值={b['act_gain'] if b['act_gain'] is None else round(b['act_gain'],2)}% 实际赢家中位={b['act_gain_med'] if b['act_gain_med'] is None else round(b['act_gain_med'],2)} 实际全体均值={b['act_ret']:.2f}% 实际胜率={b['act_win']:.2f}%", flush=True)
    print("\n--- 2022-2026 逐年 ---", flush=True)
    for o in years:
        print(f"{o['label']}: n={o['n']:5d} base={o['base_win']:.2f}% pred={o['pred_win_mean']:.2f}% AUC={o['auc_win']:.3f} Brier={o['brier']:.4f}/{o['brier_base']:.4f} 实际赢家={o['act_gain_mean']:.2f}% 预测成功={o['pred_gain_mean']:.2f}% sp={o['gain_sp_win']:.3f} ev={o['ev_hat_mean']:.2f}/{o['ev_act_mean']:.2f}", flush=True)
    print(f"\n2023-2026: n={s_all['n']} base={s_all['base_win']:.2f}% pred={s_all['pred_win_mean']:.2f}% AUC={s_all['auc_win']:.3f}", flush=True)
    for b in s_all["win_buckets"]:
        print(f"  Q{b['q']} n={b['n']:5d} 预测={b['pred_win']:.2f}% 实际={b['act_win']:.2f}% 均值={b['act_ret']:.2f}%", flush=True)
    print("\n--- 2023-2026 按成功涨幅五分位 ---", flush=True)
    for b in s_all["gain_buckets"]:
        print(f"  Q{b['q']} n={b['n']:5d} 预测={b['pred_gain']:.2f}% 实际赢家={b['act_gain'] if b['act_gain'] is None else round(b['act_gain'],2)}% 实际全体均值={b['act_ret']:.2f}%", flush=True)

    with open("output/ainvest_shape_predict_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print("\n全部完成 %.1fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
