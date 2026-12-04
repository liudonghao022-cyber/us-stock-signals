# -*- coding: utf-8 -*-
"""弱市反弹精确回测：用完整路径算逐笔收益，找有正期望的子集与参数。"""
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
print(f"样本 {len(P)} 条，路径 {P.shape}")


def run(tp, sl, hold=10):
    """tp/sl 可为标量或数组（%）。返回逐笔收益。"""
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


def ev(name, mask, tp, sl, hold=10):
    ret, day = run(tp, sl, hold)
    m = mask & np.isfinite(ret)
    v = ret[m]
    if len(v) < 30:
        return
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    print(f"  {name:<40} n={len(v):>5} 胜率 {win.mean()*100:5.1f}%  均值 {v.mean():+6.3f}%  "
          f"盈亏比 {abs(aw/al) if al else 0:4.2f}  持有 {np.nanmean(day):4.1f}日")


allm = np.ones(len(P), bool)
print("\n=== 一、全样本，不同止盈止损（持有 10 日）===")
for tp, sl in ((6, -4), (8, -5), (8, -6), (10, -6), (12, -8), (10, -8), (15, -10)):
    ev(f"TP {tp}% / SL {sl}%", allm, tp, sl)

print("\n=== 二、ATR 动态（TP k1×ATR / SL k2×ATR）===")
for k1, k2 in ((2, 1), (2, 1.5), (2.5, 1.5), (3, 1.5), (3, 2), (4, 2)):
    ev(f"TP {k1}ATR / SL {k2}ATR",
       allm, np.clip(k1 * atr, 4, 25), -np.clip(k2 * atr, 3, 12))

print("\n=== 三、按距 MA200 切子集（TP 8% / SL -6%）===")
for lo, hi, nm in ((-100, -25, "深跌 <-25%"), (-25, -15, "-25~-15%"), (-15, -8, "-15~-8%"),
                   (-8, 0, "-8~0%"), (0, 100, "MA200 上方")):
    ev(nm, (dma200 > lo) & (dma200 <= hi), 8, -6)

print("\n=== 四、深跌子集（MA200 下方 >15%）+ 各参数 ===")
deep = dma200 <= -15
for tp, sl in ((6, -4), (8, -5), (8, -6), (10, -6), (12, -8), (10, -8), (15, -10)):
    ev(f"TP {tp}% / SL {sl}%", deep, tp, sl)
for k1, k2 in ((2, 1.5), (3, 1.5), (3, 2), (4, 2)):
    ev(f"TP {k1}ATR / SL {k2}ATR", deep, np.clip(k1 * atr, 4, 25), -np.clip(k2 * atr, 3, 12))

print("\n=== 五、深跌 + 20日跌幅 >18% ===")
deep2 = (dma200 <= -15) & (r20 <= -18)
print(f"  子集 {deep2.sum()} 条")
for tp, sl in ((8, -6), (10, -6), (12, -8), (10, -8)):
    ev(f"TP {tp}% / SL {sl}%", deep2, tp, sl)
for k1, k2 in ((3, 1.5), (3, 2), (4, 2)):
    ev(f"TP {k1}ATR / SL {k2}ATR", deep2, np.clip(k1 * atr, 4, 25), -np.clip(k2 * atr, 3, 12))

print("\n=== 六、深跌子集，持有期对比（TP 10% / SL -6%）===")
for hd in (5, 8, 10, 15, 20):
    ev(f"持有 {hd} 日", deep, 10, -6, hd)
