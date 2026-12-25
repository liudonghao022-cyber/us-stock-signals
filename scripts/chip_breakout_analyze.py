# -*- coding: utf-8 -*-
"""筹码分布研究（第 4 步）：突破候选按筹码指标分档，看有没有区分度。

输入：output/筹码分布_突破扫描.csv
输出：output/筹码分布_突破分档统计.csv + 控制台打印
"""
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "output", "筹码分布_突破扫描.csv")
OUT = os.path.join(BASE, "output", "筹码分布_突破分档统计.csv")


def stats(g):
    net = g["net_ret"].values
    return pd.Series({
        "n": len(g),
        "win%": round(float((net > 0).mean() * 100), 2),
        "mean%": round(float(net.mean()), 3),
        "med%": round(float(np.median(net)), 3),
        "止盈%": round(float((g["exit_way"] == "止盈").mean() * 100), 1),
        "止损%": round(float((g["exit_way"] == "止损").mean() * 100), 1),
    })


def add(rows, dim, name, g):
    if len(g):
        rows.append({"维度": dim, "分组": name, **stats(g).to_dict()})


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
        add(rows, dim, lab, df[m])


def main():
    df = pd.read_csv(SRC)
    df = df[df["exit_way"] != "持有中"].copy()
    base = stats(df)
    print("基准（全部突破候选）:", base.to_dict())
    rows = []
    add(rows, "基准", "全部突破候选", df)

    bucket(df, "chip_n_peaks", [-1, 1, 2, 3, 99], ["1 峰", "2 峰", "3 峰", "4+ 峰"], "峰数量", rows)
    bucket(df, "chip_width90", [0, 0.10, 0.15, 0.20, 0.30, 0.50, 99],
           ["≤10%", "10~15%", "15~20%", "20~30%", "30~50%", ">50%"], "90%筹码区间宽度", rows)
    bucket(df, "chip_width70", [0, 0.06, 0.10, 0.15, 0.25, 99],
           ["≤6%", "6~10%", "10~15%", "15~25%", ">25%"], "70%筹码区间宽度", rows)
    bucket(df, "chip_main_share", [0, 0.04, 0.06, 0.09, 0.14, 1],
           ["≤4%", "4~6%", "6~9%", "9~14%", ">14%"], "主峰占比", rows)
    bucket(df, "chip_below", [0, 0.15, 0.35, 0.50, 0.65, 0.85, 1.01],
           ["≤15%", "15~35%", "35~50%", "50~65%", "65~85%", ">85%"], "获利盘(现价以下筹码)", rows)
    bucket(df, "chip_main_dist", [-1, -0.15, -0.05, 0.05, 0.15, 99],
           ["现价低于主峰>15%", "低于主峰5~15%", "主峰附近±5%", "高于主峰5~15%", "高于主峰>15%"], "现价 vs 主峰", rows)
    bucket(df, "chip_cover90_up", [-1, -0.15, -0.05, 0.0, 0.05, 99],
           ["低于上沿>15%", "低于上沿5~15%", "低于上沿0~5%", "站上上沿0~5%", "站上上沿>5%"], "现价 vs 90%区间上沿", rows)
    un = df["chip_up_near_dist"]
    add(rows, "上方最近套牢峰距离", "无上方峰", df[un.isna()])
    bucket(df[un.notna()], "chip_up_near_dist", [0, 0.03, 0.08, 0.15, 0.30, 99],
           ["≤3%", "3~8%", "8~15%", "15~30%", ">30%"], "上方最近套牢峰距离", rows)

    single = df["chip_n_peaks"] == 1
    dense90 = df["chip_width90"] <= 0.15
    dense70 = df["chip_width70"] <= 0.10
    above = df["chip_below"] >= 0.65
    breakout = df["chip_cover90_up"] > 0
    conds = [
        ("单峰密集(1峰 & w70≤10%)", single & dense70),
        ("单峰密集(1峰 & w90≤15%)", single & dense90),
        ("单峰密集+站上90%上沿", single & dense90 & breakout),
        ("单峰密集+站上90%上沿+获利盘≥65%", single & dense90 & breakout & above),
        ("单峰密集+获利盘≥80%", single & dense90 & (df["chip_below"] >= 0.80)),
        ("单峰不密集(1峰 & w90>15%)", single & ~dense90),
        ("双峰(2峰)", df["chip_n_peaks"] == 2),
        ("多峰(≥3峰)", df["chip_n_peaks"] >= 3),
        ("多峰且密集(≥2峰 & w90≤15%)", (df["chip_n_peaks"] >= 2) & dense90),
        ("站上90%上沿", breakout),
        ("现价在主峰上方>5%", df["chip_main_dist"] > 0.05),
        ("现价在主峰下方>10%", df["chip_main_dist"] < -0.10),
        ("无上方套牢峰", df["chip_up_near_dist"].isna()),
        ("上方套牢峰≤8%", df["chip_up_near_dist"].fillna(9) <= 0.08),
    ]
    for name, m in conds:
        add(rows, "组合条件", name, df[m])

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
