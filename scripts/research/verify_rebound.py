# -*- coding: utf-8 -*-
"""弱市反弹：稳定性验证（分段 / 分年 / 信号密度）。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

d = mdirs("美股", create=True)
OUT = d.output
z = np.load(os.path.join(OUT, "research_弱市反弹路径.npz"), allow_pickle=True)
P, atr, dma200, r20 = z["path"], z["atr"], z["dma200"], z["r20"]
df = pd.read_csv(os.path.join(OUT, "research_弱市反弹候选.csv"), dtype={"code": str})
df["y"] = df["date"].str[:4].astype(int)


def run(tp, sl, hold=10):
    n = len(P)
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    done = np.zeros(n, bool)
    for k in range(min(hold, P.shape[1])):
        co, ch, cl = P[:, k, 0], P[:, k, 1], P[:, k, 2]
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl)
            day[s] = k + 1
            done |= s
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp)
            day[t] = k + 1
            done |= t
    r = ~done & np.isfinite(P[:, hold - 1, 3])
    ret[r] = P[r, hold - 1, 3]
    day[r] = hold
    return ret, day


def ev(name, mask, tp, sl):
    ret, day = run(tp, sl)
    m = mask & np.isfinite(ret)
    v = ret[m]
    if len(v) < 20:
        print(f"  {name:<14} n={len(v):>4} 样本不足")
        return
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    print(f"  {name:<14} n={len(v):>5} 胜率 {win.mean()*100:5.1f}%  均值 {v.mean():+6.3f}%  "
          f"盈亏比 {abs(aw/al) if al else 0:4.2f}  持有 {np.nanmean(day):4.1f}日")


deep = (dma200 <= -15)
print(f"深跌子集 {deep.sum()} / {len(P)} 条\n")
print("== 分段（TP 10% / SL -6%）==")
for lo, hi in ((2005, 2014), (2015, 2020), (2021, 2026)):
    ev(f"{lo}-{hi}", deep & df["y"].between(lo, hi).to_numpy(), 10, -6)

print("\n== 按年 ==")
ret, _ = run(10, -6)
for y in range(2005, 2027):
    m = deep & (df["y"] == y).to_numpy()
    v = ret[m]
    v = v[np.isfinite(v)]
    if len(v) < 20:
        continue
    print(f"  {y} n={len(v):>4} 胜率 {(v>0).mean()*100:5.1f}%  均值 {v.mean():+6.3f}%")

print("\n== 信号密度（深跌子集）==")
c = df[deep].groupby("date").size()
print(f"覆盖 {len(c)} 天，日均 {c.mean():.1f} 条，中位 {c.median():.0f}")
print("每日条数分布:", dict(c.value_counts().sort_index().head(10)))

print("\n== 深跌子集画像 ==")
s = df[deep]
print(f"ATR 中位 {s.atr.median():.2f}%   r20 中位 {s.r20.median():.2f}%   "
      f"距 MA20 {s.dma20.median():.2f}%   距 MA200 {s.below_ma200.median():.2f}%")
print(f"ATR 分位 10/50/90: {np.percentile(s.atr,10):.2f} / {np.percentile(s.atr,50):.2f} / {np.percentile(s.atr,90):.2f}%")
