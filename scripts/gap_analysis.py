# -*- coding: utf-8 -*-
"""按「次日开盘跳空幅度」分档，看胜率/均值/达标率，找排除阈值。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402


def main():
    d = mdirs("美股", create=True)
    p = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
    p["date"] = p["date"].astype(str)
    p["entry_date"] = p["entry_date"].astype(str)
    out = []
    for code, g in p.groupby("code"):
        b = engine.load_bars(d.bars, code)
        if b is None:
            continue
        ratio = (b["adjclose"] / b["close"]).to_numpy(float)
        O = b["open"].to_numpy(float) * ratio
        H = b["high"].to_numpy(float) * ratio
        L = b["low"].to_numpy(float) * ratio
        C = b["adjclose"].to_numpy(float)
        idx = {dt: i for i, dt in enumerate(b["date"].astype(str))}
        for r in g.itertuples():
            i = idx.get(r.date); j = idx.get(r.entry_date)
            if i is None or j is None or j + 30 >= len(C):
                continue
            gap = O[j] / C[i] - 1
            hi = H[j:j + 31].max() / O[j] - 1
            lo = L[j:j + 31].min() / O[j] - 1
            out.append({"gap": gap * 100, "ret": r.exit_ret,
                        "hit8": hi >= 0.08, "brk15": lo < -0.15, "qual": (hi >= 0.08 and lo >= -0.15)})
    df = pd.DataFrame(out)
    bins = [-99, -1, 0, 0.5, 1, 1.5, 2, 2.5, 3, 99]
    labels = ["<−1%", "−1~0%", "0~0.5%", "0.5~1%", "1~1.5%", "1.5~2%", "2~2.5%", "2.5~3%", "≥3%"]
    df["band"] = pd.cut(df["gap"], bins, labels=labels)
    g = df.groupby("band", observed=True).agg(
        n=("ret", "size"), 占比=("ret", lambda v: len(v) / len(df) * 100),
        胜率=("ret", lambda v: (v > 0).mean() * 100), 均值=("ret", "mean"),
        摸8=("hit8", "mean"), 破15=("brk15", "mean"), 达标=("qual", "mean")).round(3)
    print(g.to_string())
    print(f"\n总体 {len(df)} 条，跳空 ≥0 的占比 {(df['gap']>=0).mean()*100:.1f}%，"
          f"≥1% 的占比 {(df['gap']>=1).mean()*100:.1f}%，≥1.5% {(df['gap']>=1.5).mean()*100:.1f}%")
    print("\n逐档排除（剔除 gap ≥ 阈值）：")
    rows = []
    for th in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        sub = df[df["gap"] < th]
        rows.append({"剔除阈值": f"≥{th}%", "保留": len(sub), "剔除": len(df) - len(sub),
                     "胜率": round((sub["ret"] > 0).mean() * 100, 2), "均值": round(sub["ret"].mean(), 3),
                     "摸8%": round(sub["hit8"].mean() * 100, 1), "达标率": round(sub["qual"].mean() * 100, 1)})
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
