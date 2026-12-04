# -*- coding: utf-8 -*-
"""弱市反弹：结构性止损（跌破止跌 K 线低点）vs 固定止损。

止盈两种：
  a) 盈亏比倍数：TP = mult × |SL|
  b) 阻力位：TP = 最近阻力（hi20/MA20/斐波那契）
"""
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
df["y"] = df["date"].str[:4]


def run(tp, sl, hold=10):
    n = len(P)
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    done = np.zeros(n, bool)
    tp = np.broadcast_to(np.asarray(tp, float), (n,))
    sl = np.broadcast_to(np.asarray(sl, float), (n,))
    for k in range(min(hold, P.shape[1])):
        co, ch, cl = P[:, k, 0], P[:, k, 1], P[:, k, 2]
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl[s])
            day[s] = k + 1
            done |= s
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp[t])
            day[t] = k + 1
            done |= t
    r = ~done & np.isfinite(P[:, hold - 1, 3])
    ret[r] = P[r, hold - 1, 3]
    day[r] = hold
    return ret, day


def ev(name, mask, tp, sl, hold=10, quiet=False):
    ret, day = run(tp, sl, hold)
    mm = mask & (dma200 <= -15) & np.isfinite(ret)
    v = ret[mm]
    if len(v) < 20:
        if not quiet:
            print(f"  {name:<40} n={len(v):>4} 不足")
        return None
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    if not quiet:
        print(f"  {name:<40} n={len(v):>5} 胜率 {win.mean()*100:5.1f}%  均值 {v.mean():+6.3f}%  "
              f"盈亏比 {abs(aw/al) if al else 0:4.2f}  持有 {np.nanmean(day):4.1f}日")
    return v


base = ((df["d200"] <= -6) & (df["d200"] > -20) & (df["id1"] > -1)).to_numpy()
sig_low = df["sig_low"].to_numpy()

print("== 基准：固定 TP10 / SL-6 ==")
ev("固定 10% / -6%", base, 10, -6)

print("\n== 结构性止损：信号日低点 − pad×ATR，止盈 = mult×止损距离 ==")
for pad in (0.0, 0.3, 0.5):
    sl = np.clip(sig_low - pad * atr, -12, -2.5)
    for mult in (1.5, 2.0, 2.5):
        tp = np.clip(-sl * mult, 5, 25)
        ev(f"SL=低点-{pad}ATR, TP={mult}×SL", base, tp, sl)
    print()

print("== 结构性止损 + 固定止盈 ==")
for pad in (0.0, 0.3):
    sl = np.clip(sig_low - pad * atr, -12, -2.5)
    for tpv in (8, 10, 12):
        ev(f"SL=低点-{pad}ATR, TP={tpv}%", base, tpv, sl)
    print()

sl03 = np.clip(sig_low - 0.3 * atr, -12, -2.5)
print("== 止损分布 ==")
print(f"  信号日低点中位 {np.median(sig_low):.2f}%  → 止损中位 {np.median(sl03):.2f}%  "
      f"分位 10/90 {np.percentile(sl03,10):.2f} / {np.percentile(sl03,90):.2f}%")

print("\n== 分年（SL=低点-0.3ATR, TP=2×SL）==")
sl = np.clip(sig_low - 0.3 * atr, -12, -2.5)
tp = np.clip(-sl * 2.0, 5, 25)
ret, _ = run(tp, sl)
mm = base & (dma200 <= -15) & np.isfinite(ret)
for y in range(2008, 2027):
    sel = mm & (df["y"] == str(y)).to_numpy()
    v = ret[sel]
    if len(v) < 15:
        continue
    print(f"  {y} n={len(v):>4} 胜率 {(v>0).mean()*100:5.1f}%  均值 {v.mean():+6.3f}%")
