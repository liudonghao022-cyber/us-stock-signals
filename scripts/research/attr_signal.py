# -*- coding: utf-8 -*-
"""信号质量归因：哪些特征能同时提高胜率和均值（而不是简单拿均值换胜率）。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

d = mdirs("美股", create=True)
f = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
f["date"] = f["date"].astype(str)
f = f[f["exit_ret"].notna()].copy()

# 补充信号日的位置/趋势特征
ma20_above, ma20_up, ma60_up, ma5_10, r20, rsi_like = [], [], [], [], [], []
for code, g in f.groupby("code"):
    b = engine.load_bars(d.bars, code)
    if b is None:
        for _ in g.itertuples():
            ma20_above.append(np.nan); ma20_up.append(np.nan); ma60_up.append(np.nan)
            ma5_10.append(np.nan); r20.append(np.nan)
        continue
    C = b["adjclose"].to_numpy(float)
    idx = {dt: i for i, dt in enumerate(b["date"].astype(str))}
    ma5 = pd.Series(C).rolling(5).mean().to_numpy()
    ma10 = pd.Series(C).rolling(10).mean().to_numpy()
    ma20 = pd.Series(C).rolling(20).mean().to_numpy()
    ma60 = pd.Series(C).rolling(60).mean().to_numpy()
    for r in g.itertuples():
        i = idx.get(r.date)
        if i is None or i < 65:
            ma20_above.append(np.nan); ma20_up.append(np.nan); ma60_up.append(np.nan)
            ma5_10.append(np.nan); r20.append(np.nan)
            continue
        ma20_above.append(C[i] > ma20[i])
        ma20_up.append(ma20[i] > ma20[i - 5])
        ma60_up.append(ma60[i] > ma60[i - 10])
        ma5_10.append(ma5[i] > ma10[i])
        r20.append((C[i] / C[i - 20] - 1) * 100)
f["ma20上"] = ma20_above
f["ma20上行"] = ma20_up
f["ma60上行"] = ma60_up
f["ma5>ma10"] = ma5_10
f["r20"] = r20

# 市场状态
mkt = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
okmap = dict(zip(mkt["date"], mkt["ok"].astype(str).str.lower().isin(["true", "1"])))
f["强市"] = f["date"].map(okmap)

pd.set_option("display.width", 200)


def grp(col, bins, label):
    print(f"\n== {label} ==")
    x = f[col]
    if x.dtype == bool:
        g = f.groupby(col)
    else:
        f["_b"] = pd.cut(x, bins=bins, right=False)
        g = f.groupby("_b", observed=True)
    t = g.agg(n=("exit_ret", "size"), 胜率=("exit_ret", lambda s: (s > 0).mean() * 100),
              均值=("exit_ret", "mean"), 中位=("exit_ret", "median"),
              标准差=("exit_ret", "std"), 摸8=("r8", lambda s: (s >= 8).mean() * 100),
              破15=("exit_ret", lambda s: (s <= -15).mean() * 100))
    print(t.round(2).to_string())
    f.drop(columns=["_b"], inplace=True, errors="ignore")


grp("score", [0, 50, 60, 70, 80, 90, 101], "模型分")
grp("at", [0, 1.5, 2.5, 3.5, 5, 100], "ATR%（波动）")
grp("dm", [-100, -10, -5, 0, 5, 10, 20, 100], "距 MA60 偏离%")
grp("g6", [-100, -20, 0, 20, 40, 1000], "60 日涨幅%")
grp("vr", [0, 0.8, 1.2, 2, 3, 100], "量比")
grp("pc", [-100, -5, -2, 0, 2, 5, 100], "当日涨跌%")
grp("r20", [-100, -10, 0, 10, 25, 1000], "近 20 日涨幅%")
for c in ("ma20上", "ma20上行", "ma60上行", "ma5>ma10", "强市"):
    grp(c, None, c)

print("\n== 组合：趋势确认 × 强市 ==")
f["_k"] = f["ma20上"].astype(str) + "|" + f["ma60上行"].astype(str) + "|" + f["强市"].astype(str)
t = f.groupby("_k").agg(n=("exit_ret", "size"), 胜率=("exit_ret", lambda s: (s > 0).mean() * 100),
                        均值=("exit_ret", "mean"), 中位=("exit_ret", "median"),
                        标准差=("exit_ret", "std"))
print(t[t.n >= 100].round(2).to_string())

f.to_csv(os.path.join(d.output, "research_信号归因.csv"), index=False, encoding="utf-8-sig")
print(f"\n-> output/research_信号归因.csv")
