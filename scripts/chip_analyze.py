# -*- coding: utf-8 -*-
"""筹码分布研究（第 2 步）：把筹码指标分档，看对组合胜率/收益的区分度。

输入：output/筹码分布_combo_指标.csv
输出：output/筹码分布_分档统计.csv（控制台同时打印）

口径：净收益 = ex - 0.3（双边成本 0.3%）；净胜率 = 净收益 > 0 的占比。
"""
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "output", "筹码分布_combo_指标.csv")
OUT = os.path.join(BASE, "output", "筹码分布_分档统计.csv")
FEE = 0.3


def stats(g):
    net = g["ex"].values - FEE
    return pd.Series({
        "n": len(g),
        "win%": round(float((net > 0).mean() * 100), 2),
        "mean%": round(float(net.mean()), 3),
        "med%": round(float(np.median(net)), 3),
        "p25%": round(float(np.percentile(net, 25)), 2),
        "p75%": round(float(np.percentile(net, 75)), 2),
    })


def add(rows, dim, name, g):
    s = stats(g)
    rows.append({"维度": dim, "分组": name, **s.to_dict()})


def bucket(df, col, edges, labels, dim, rows):
    x = df[col]
    for i, lab in enumerate(labels):
        lo, hi = edges[i], edges[i + 1]
        if i == 0:
            m = x <= hi
        elif i == len(labels) - 1:
            m = x > lo
        else:
            m = (x > lo) & (x <= hi)
        g = df[m]
        if len(g):
            add(rows, dim, lab, g)


def main():
    df = pd.read_csv(SRC)
    df = df[df["ex"].notna()].copy()
    df["net"] = df["ex"] - FEE
    base = stats(df)
    print("基准（全部组合信号）:", base.to_dict())
    rows = []
    add(rows, "基准", "全部 combo 信号", df)

    # ---- 1. 单维分档 ----
    bucket(df, "chip_n_peaks", [-1, 1, 2, 3, 99], ["1 峰", "2 峰", "3 峰", "4+ 峰"], "峰数量", rows)
    bucket(df, "chip_width90", [0, 0.10, 0.15, 0.20, 0.30, 0.50, 99],
           ["≤10%", "10~15%", "15~20%", "20~30%", "30~50%", ">50%"], "90%筹码区间宽度", rows)
    bucket(df, "chip_width70", [0, 0.06, 0.10, 0.15, 0.25, 99],
           ["≤6%", "6~10%", "10~15%", "15~25%", ">25%"], "70%筹码区间宽度", rows)
    bucket(df, "chip_main_share", [0, 0.04, 0.06, 0.09, 0.14, 1],
           ["≤4%", "4~6%", "6~9%", "9~14%", ">14%"], "主峰占比", rows)
    bucket(df, "chip_below", [0, 0.15, 0.35, 0.50, 0.65, 0.85, 1.01],
           ["≤15%", "15~35%", "35~50%", "50~65%", "65~85%", ">85%"], "获利盘（现价以下筹码）", rows)
    bucket(df, "chip_main_dist", [-1, -0.15, -0.05, 0.05, 0.15, 99],
           ["现价低于主峰>15%", "低于主峰5~15%", "主峰附近±5%", "高于主峰5~15%", "高于主峰>15%"], "现价 vs 主峰", rows)
    bucket(df, "chip_cover90_up", [-1, -0.15, -0.05, 0.0, 0.05, 99],
           ["低于上沿>15%(区间内偏下)", "低于上沿5~15%", "低于上沿0~5%", "站上上沿0~5%", "站上上沿>5%"], "现价 vs 90%区间上沿", rows)
    bucket(df, "chip_hhi", [0, 0.008, 0.012, 0.018, 0.03, 1],
           ["≤0.008", "0.008~0.012", "0.012~0.018", "0.018~0.03", ">0.03"], "HHI 集中度", rows)
    ng = df["chip_nearest_gap"]
    add(rows, "相邻峰间距", "单峰(无间距)", df[ng.isna()])
    bucket(df[ng.notna()], "chip_nearest_gap", [0, 0.05, 0.10, 0.20, 0.35, 99],
           ["≤5%", "5~10%", "10~20%", "20~35%", ">35%"], "相邻峰间距", rows)
    un = df["chip_up_near_dist"]
    add(rows, "上方最近套牢峰距离", "无上方峰", df[un.isna()])
    bucket(df[un.notna()], "chip_up_near_dist", [0, 0.03, 0.08, 0.15, 0.30, 99],
           ["≤3%", "3~8%", "8~15%", "15~30%", ">30%"], "上方最近套牢峰距离", rows)

    # ---- 2. 单峰密集 / 多峰组合 ----
    dense = (df["chip_width70"] <= 0.10)
    single = df["chip_n_peaks"] == 1
    multi = df["chip_n_peaks"] >= 2
    above = df["chip_below"] >= 0.65
    below = df["chip_below"] <= 0.35
    conds = [
        ("单峰密集(1峰 & w70≤10%)", single & dense),
        ("单峰但不密集(1峰 & w70>10%)", single & ~dense),
        ("双峰(2峰)", df["chip_n_peaks"] == 2),
        ("多峰(≥3峰)", df["chip_n_peaks"] >= 3),
        ("多峰且密集(≥2峰 & w90≤15%)", multi & (df["chip_width90"] <= 0.15)),
        ("单峰密集+获利盘≥65%", single & dense & above),
        ("单峰密集+现价高于主峰", single & dense & (df["chip_main_dist"] > 0)),
        ("单峰密集+现价低于主峰", single & dense & (df["chip_main_dist"] < 0)),
        ("单峰密集+站上90%上沿", single & dense & (df["chip_cover90_up"] > 0)),
        ("单峰密集+获利盘≤35%", single & dense & below),
        ("现价在主峰上方>5%", df["chip_main_dist"] > 0.05),
        ("现价在主峰下方>10%", df["chip_main_dist"] < -0.10),
        ("获利盘≥80%(高位)", df["chip_below"] >= 0.80),
        ("获利盘≤20%(深跌)", df["chip_below"] <= 0.20),
        ("站上90%上沿(突破密集区)", df["chip_cover90_up"] > 0),
        ("跌破90%下沿(现价<下沿)", df["chip_cover90_dn"] < 0),
        ("跌破90%下沿>10%", df["chip_cover90_dn"] < -0.10),
    ]
    for name, m in conds:
        g = df[m]
        if len(g):
            add(rows, "组合条件", name, g)

    # ---- 3. 按来源策略 ----
    for stg, g in df.groupby("stg"):
        if len(g) >= 30:
            add(rows, "来源策略", stg, g)

    out = pd.DataFrame(rows)
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    show = out.copy()
    show["vs基准胜率"] = (show["win%"] - base["win%"]).round(2)
    show["vs基准均值"] = (show["mean%"] - base["mean%"]).round(3)
    with pd.option_context("display.max_rows", 200, "display.width", 240):
        print(show.to_string(index=False))
    print("→", OUT)


if __name__ == "__main__":
    main()
