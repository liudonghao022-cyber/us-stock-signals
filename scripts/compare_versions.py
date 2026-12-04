# -*- coding: utf-8 -*-
"""版本对比：V0（改造前） / V2（新默认） / V3（精选）三套参数档的回测结果并排。

用法: python scripts/compare_versions.py
输出: output/版本对比.csv（汇总）, output/版本对比_分持有期.csv
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

VERSIONS = [("V0 改造前", "signals_v0.csv"), ("V2 默认", "signals.csv"),
            ("V3 精选", "signals_v3.csv")]
HORIZONS = [1, 3, 5, 7, 15, 30]
HNAME = {1: "1日", 3: "3日", 5: "5日", 7: "7日", 15: "15日", 30: "30日"}
TOP_N, MIN_SCORE = 5, 60


def attach_bench(df, path):
    if not os.path.exists(path):
        return df
    b = pd.read_csv(path, dtype={"date": str})
    bm = {(r["date"], int(r["horizon"])): r["median"] for _, r in b.iterrows()}
    df = df.copy()
    for h in HORIZONS:
        df[f"b{h}"] = [bm.get((d, h), np.nan) for d in df["date"]]
        df[f"e{h}"] = (pd.to_numeric(df[f"r{h}"], errors="coerce") - df[f"b{h}"]).round(2)
    return df


def rank_top(df):
    d = df[df["score"] >= MIN_SCORE].copy()
    d = d.sort_values(["date", "score", "vr"], ascending=[True, False, True])
    d["rank"] = d.groupby("date").cumcount() + 1
    return d[d["rank"] <= TOP_N]


def wr(s):
    s = pd.to_numeric(s, errors="coerce").dropna()
    return round((s > 0).mean() * 100, 2) if len(s) else np.nan


def main():
    d = mdirs("美股", create=True)
    summary, detail = [], []
    for label, fn in VERSIONS:
        fp = os.path.join(d.output, fn)
        if not os.path.exists(fp):
            print(f"跳过 {label}：缺 {fn}")
            continue
        df = pd.read_csv(fp, dtype={"code": str, "symbol": str})
        df["date"] = df["date"].astype(str)
        df = attach_bench(df, d.benchmark)
        top = rank_top(df)
        per_day = df.groupby("date").size()
        summary.append({
            "版本": label, "信号数": len(df), "有信号天数": int(per_day.size),
            "日均信号": round(per_day.mean(), 2), "中位": int(per_day.median()),
            "≥5只天数%": round((per_day >= 5).mean() * 100, 1),
            "1日胜率%": wr(df["r1"]), "5日胜率%": wr(df["r5"]),
            "30日胜率%": wr(df["r30"]),
            "5日均值%": round(pd.to_numeric(df["r5"], errors="coerce").mean(), 2),
            "30日均值%": round(pd.to_numeric(df["r30"], errors="coerce").mean(), 2),
            "30日超额中位%": round(pd.to_numeric(df["e30"], errors="coerce").median(), 2),
            "前5数": len(top), "前5_30日胜率%": wr(top["r30"]),
            "前5_30日均值%": round(pd.to_numeric(top["r30"], errors="coerce").mean(), 2),
        })
        for h in HORIZONS:
            s = pd.to_numeric(df[f"r{h}"], errors="coerce").dropna()
            detail.append({
                "版本": label, "持有期": HNAME[h], "样本数": len(s),
                "平均收益%": round(s.mean(), 2), "中位数%": round(s.median(), 2),
                "胜率%": round((s > 0).mean() * 100, 1),
                "最大%": round(s.max(), 1), "最小%": round(s.min(), 1),
            })

    sm = pd.DataFrame(summary)
    dt = pd.DataFrame(detail)
    sm.to_csv(os.path.join(d.output, "版本对比.csv"), index=False, encoding="utf-8-sig")
    dt.to_csv(os.path.join(d.output, "版本对比_分持有期.csv"), index=False, encoding="utf-8-sig")
    print(sm.to_string(index=False))
    print()
    print(dt.to_string(index=False))


if __name__ == "__main__":
    main()
