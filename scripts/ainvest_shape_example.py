# -*- coding: utf-8 -*-
"""单个信号的历史形态匹配明细（复核 walk-forward 预测口径）。

用法:
  python scripts/ainvest_shape_example.py --date 2026-11-04 --tick AVBP [--top 20]

口径与 ainvest_shape_predict.py 完全一致：
- 信号池 = output/ainvest_es_shape.csv 中 ret30 非空的行
- 形态 = 信号日前 25 根（含信号日）复权收盘价累计对数收益 z-score 路径
- 匹配池 = 日期严格早于该信号的全部历史信号（同一信号日之前的全部行）
- 相似度 = Pearson 相关 × 100；取 top200，相似度平方加权汇总胜率/成功涨幅
输出: 控制台明细 + output/ainvest_shape_example_{tick}_{date}.csv
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
sys.path.insert(0, BASE)

from scripts.ainvest_shape_kline import build_paths  # noqa: E402

K = 200
N_BARS = 25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--tick", required=True)
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()

    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].reset_index(drop=True)
    print("信号池 %d 条，日期 %s ~ %s" % (len(df), df.signalDate.min(), df.signalDate.max()))

    # 与 ainvest_shape_predict 相同：按日期稳定排序（同一日期内保持 CSV 原顺序）
    df = df.iloc[np.argsort(df.signalDate.values, kind="stable")].reset_index(drop=True)
    paths, ok = build_paths(df, [N_BARS])
    P = paths[N_BARS]
    okm = ok[N_BARS]

    hit = df[(df.signalDate == args.date) & (df.tick == args.tick)]
    if hit.empty:
        raise SystemExit("未找到该信号: %s %s" % (args.date, args.tick))
    qi = hit.index.values[0]
    if not okm[qi]:
        raise SystemExit("该信号 K 线路径无效（不足 25 根或数据缺失）")

    q = P[qi]
    # 严格早于该信号日期（同日不互相参考）
    sp = int((df.signalDate < args.date).values.sum())
    H = P[:sp]
    okh = okm[:sp]
    S = H @ q  # 余弦 = Pearson（已单位化）
    S = np.where(okh, S, -np.inf)
    kk = min(K, sp)
    part = np.argpartition(-S, kk - 1)[:kk]
    order = part[np.argsort(-S[part])]
    sims = S[order].astype(np.float64)

    pool = df.iloc[:sp].copy()
    pool["sim"] = np.where(okh, S, np.nan) * 100
    pool["win"] = (pool.ret30 > 0).astype(int)

    w = np.clip(sims, 0, None) ** 2
    sw = pool.win.values[order]
    sr = pool.ret30.values[order]
    pred_win_w = float((w * sw).sum() / max(w.sum(), 1e-12))
    pred_win_eq = float(sw.mean())
    pred_gain_w = float((w * sr * sw).sum() / max((w * sw).sum(), 1e-12))
    pred_gain_eq = float((sr * sw).sum() / max(sw.sum(), 1))
    pred_loss_w = float((w * sr * (1 - sw)).sum() / max((w * (1 - sw)).sum(), 1e-12)) if (w * (1 - sw)).sum() > 0 else np.nan

    row = df.iloc[qi]
    print("\n==== 选中信号 ====")
    print("tick=%s  信号日=%s  入场日=%s  策略=%s(%s)  市场=%s" % (
        row.tick, row.signalDate, row.entryDate, row.strategyCode, row.source, row.marketState))
    print("实际 30 日收益（信号日收盘买入）= %+.2f%%  %s" % (row.ret30, "赢" if row.ret30 > 0 else "输"))
    print("匹配池 = 日期 < %s 的历史有效信号，共 %d 条" % (args.date, int(okh.sum())))
    print("本报告复算: 等权胜率=%.2f%%  相似度平方加权胜率=%.2f%%  加权成功涨幅=%.2f%%  加权失败均亏=%.2f%%" % (
        pred_win_eq * 100, pred_win_w * 100, pred_gain_w, pred_loss_w if not np.isnan(pred_loss_w) else float("nan")))
    try:
        pv = pd.read_csv("output/ainvest_shape_predict.csv")
        pr = pv[(pv.signalDate == args.date) & (pv.tick == args.tick)]
        if not pr.empty:
            r0 = pr.iloc[0]
            print("明细表原值: pred_win_w=%.2f%%  pred_gain_w=%.2f%%  pred_ev_w=%.2f%%  pool_size=%d" % (
                r0.pred_win_w * 100, r0.pred_gain_w, r0.pred_ev_w, r0.pool_size))
    except FileNotFoundError:
        pass

    print("\n---- top %d 最相似历史信号 ----" % args.top)
    print("%3s %-10s %-6s %-22s %7s %9s %4s" % ("#", "信号日", "tick", "策略", "相似度", "30日收益", "胜"))
    top = pool.iloc[order[: args.top]]
    for i, (_, r) in enumerate(top.iterrows(), 1):
        print("%3d %-10s %-6s %-22s %7.2f %+8.2f%% %4s" % (
            i, r.signalDate, r.tick, "%s/%s" % (r.strategyCode, r.source), r["sim"], r.ret30, "赢" if r.ret30 > 0 else "输"))

    # top200 的胜率/收益统计
    print("\n---- top%d 邻居汇总 ----" % kk)
    for label, sl in [("top20", slice(0, min(20, kk))), ("top50", slice(0, min(50, kk))), ("top200", slice(0, kk))]:
        s = pool.iloc[order[sl]]
        print("%-7s n=%3d 胜率=%.1f%% 上涨均值=%+.2f%% 下跌均值=%+.2f%% 全体均值=%+.2f%%" % (
            label, len(s), (s.ret30 > 0).mean() * 100,
            s.loc[s.ret30 > 0, "ret30"].mean(), s.loc[s.ret30 <= 0, "ret30"].mean(), s.ret30.mean()))

    out = pool.iloc[order].copy()
    out.insert(0, "rank", np.arange(1, len(out) + 1))
    out["weight"] = w / w.sum()
    out["sel_tick"] = row.tick
    out["sel_date"] = row.signalDate
    fp = "output/ainvest_shape_example_%s_%s.csv" % (row.tick, args.date)
    out[["rank", "sel_tick", "sel_date", "tick", "signalDate", "entryDate", "strategyCode", "source",
         "sim", "weight", "ret30", "win"]].to_csv(fp, index=False, encoding="utf-8-sig")
    print("\n明细已存: %s（全部 top%d）" % (fp, kk))


if __name__ == "__main__":
    main()
