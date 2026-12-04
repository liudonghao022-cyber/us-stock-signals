# -*- coding: utf-8 -*-
"""量化「路径质量」：30 天内是否摸到 +8%、是否破 -15%。

对每日精选的票逐笔计算：
  max_gain30 = 30 日内最高价 / 建仓价 - 1
  max_dd30   = 30 日内最低价 / 建仓价 - 1
  达标 = max_gain30 >= 8% 且 max_dd30 >= -15%
并按分数、RSI、年份拆开看。
"""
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
    picks = pd.read_csv(os.path.join(d.output, "每日精选_信号.csv"), dtype={"code": str})
    picks["date"] = picks["date"].astype(str)
    rows = []
    for code, g in picks.groupby("code"):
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
            i = idx.get(r.date)
            if i is None or i + 1 >= len(C):
                continue
            j = i + 1
            entry = O[j]
            last = min(j + 29, len(C) - 1)
            mg = H[j:last + 1].max() / entry - 1
            md = L[j:last + 1].min() / entry - 1
            rows.append({"code": code, "date": r.date, "score": r.score,
                         "rsi": getattr(r, "rsi", np.nan), "k": getattr(r, "k", np.nan),
                         "d": getattr(r, "d", np.nan), "j": getattr(r, "j", np.nan),
                         "div": bool(getattr(r, "div", False)),
                         "mg": mg * 100, "md": md * 100,
                         "hit8": mg >= 0.08, "break15": md < -0.15})
    df = pd.DataFrame(rows)
    df["qualified"] = df["hit8"] & (~df["break15"])
    n = len(df)
    print(f"票数 {n}")
    print(f"30 日内摸到 +8%：{df['hit8'].mean()*100:.1f}%")
    print(f"30 日内破 -15%：{df['break15'].mean()*100:.1f}%")
    print(f"达标（+8% 且不破 -15%）：{df['qualified'].mean()*100:.1f}%")
    print(f"平均最大涨幅 {df['mg'].mean():.2f}% / 最大回撤 {df['md'].mean():.2f}%")
    print("\n按分数：")
    df["band"] = pd.cut(df["score"], [0, 90, 95, 99, 100.1], labels=["<90", "90-95", "95-99", "100"])
    print(df.groupby("band", observed=True).agg(n=("code", "size"), hit8=("hit8", "mean"),
                                                brk=("break15", "mean"), qual=("qualified", "mean")).round(3).to_string())
    print("\n按 RSI：")
    df["rb"] = pd.cut(df["rsi"], [0, 40, 50, 60, 70, 100], labels=["<40", "40-50", "50-60", "60-70", ">70"])
    print(df.groupby("rb", observed=True).agg(n=("code", "size"), hit8=("hit8", "mean"),
                                              brk=("break15", "mean"), qual=("qualified", "mean")).round(3).to_string())
    df.to_csv(os.path.join(d.output, "每日精选_路径质量.csv"), index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
