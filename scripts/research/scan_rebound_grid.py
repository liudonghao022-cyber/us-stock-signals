# -*- coding: utf-8 -*-
"""弱市反弹：指数位置区间 × 每日只数 × 排序方式的组合对比。"""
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
P, atr, dma200 = z["path"], z["atr"], z["dma200"]
df = pd.read_csv(os.path.join(OUT, "research_弱市反弹候选.csv"), dtype={"code": str})
m = pd.read_csv(os.path.join(OUT, "市场状态.csv"), dtype={"date": str})
m["d200"] = (m["index"] / m.ma200 - 1) * 100
m["id1"] = (m["index"] / m["index"].shift(1) - 1) * 100
df = df.merge(m[["date", "d200", "id1"]], on="date", how="left")
sig_low = df["sig_low"].to_numpy()
SL = np.clip(sig_low - 0.3 * atr, -12, -3.0)
TP = np.clip(-SL * 2.0, 5, 25)


def run(hold=10):
    n = len(P)
    ret = np.full(n, np.nan)
    done = np.zeros(n, bool)
    tp = np.broadcast_to(TP, (n,))
    sl = np.broadcast_to(SL, (n,))
    for k in range(min(hold, P.shape[1])):
        co, ch, cl = P[:, k, 0], P[:, k, 1], P[:, k, 2]
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl[s])
            done |= s
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp[t])
            done |= t
    r = ~done & np.isfinite(P[:, hold - 1, 3])
    ret[r] = P[r, hold - 1, 3]
    return ret


ret = run()


def report(name, mask, topn=None, order=None):
    d2 = df[mask].copy()
    d2["ret"] = ret[mask]
    d2 = d2[np.isfinite(d2["ret"])]
    if topn:
        key = order or "score"
        if key == "score":
            d2["_s"] = (d2.sig_close - d2.sig_low).clip(lower=0) / d2.atr * 0.5 + d2.vr.clip(upper=3) / 3 * 0.3 + (-d2.r20 / 30).clip(upper=1) * 0.2
        elif key == "r20":
            d2["_s"] = -d2.r20
        elif key == "vr":
            d2["_s"] = d2.vr
        elif key == "atr":
            d2["_s"] = -d2.atr
        d2 = d2.sort_values(["date", "_s"], ascending=[True, False]).groupby("date", sort=False).head(topn)
    v = d2["ret"].to_numpy()
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    print(f"  {name:<34} n={len(v):>5} 天={d2.date.nunique():>4} 胜率 {win.mean()*100:5.1f}%  "
          f"均值 {v.mean():+6.3f}%  盈亏比 {abs(aw/al) if al else 0:4.2f}")


deep = (dma200 <= -15)
d1ok = (df["id1"] > -1).to_numpy()

print("== 指数位置区间（不限只数）==")
for lo, hi in ((-25, -4), (-22, -5), (-20, -6), (-18, -8)):
    report(f"指数 {lo}~{hi}%", deep & d1ok & (df["d200"] > lo).to_numpy() & (df["d200"] <= hi).to_numpy())
report("不限指数位置", deep & d1ok)

print("\n== 不限指数位置 + 每日只数（不同排序）==")
for topn in (1, 2, 3, 5):
    report(f"TOP{topn} 按综合分", deep & d1ok, topn, "score")
for topn in (2, 3):
    report(f"TOP{topn} 按 r20 最深", deep & d1ok, topn, "r20")
    report(f"TOP{topn} 按量比最大", deep & d1ok, topn, "vr")
    report(f"TOP{topn} 按 ATR 最小", deep & d1ok, topn, "atr")

print("\n== 指数 -25~-4% + 每日只数 ==")
mask25 = deep & d1ok & (df["d200"] > -25).to_numpy() & (df["d200"] <= -4).to_numpy()
for topn in (1, 2, 3, 5):
    report(f"TOP{topn} 按综合分", mask25, topn, "score")
report("不限只数", mask25)

print("\n== 指数 -20~-6% + 每日只数 ==")
mask20 = deep & d1ok & (df["d200"] > -20).to_numpy() & (df["d200"] <= -6).to_numpy()
for topn in (1, 2, 3):
    report(f"TOP{topn} 按综合分", mask20, topn, "score")
report("不限只数", mask20)
