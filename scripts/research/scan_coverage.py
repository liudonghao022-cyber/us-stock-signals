# -*- coding: utf-8 -*-
"""覆盖 vs 质量：逐条拆开 MACD 过滤、形态过滤、TOP_N，看「每天都有信号」要付多少代价。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
from run_daily_model import SPLITS, fit  # noqa: E402
from lib import candle_filter, hot_filter  # noqa: E402

OUT = os.path.join(BASE, "output")
z = np.load(os.path.join(OUT, "daily_ml.npz"))
X, y, day = z["X"], z["y"], z["day"]
cidx, codes = z["cidx"], z["codes"]
mg, md, r8 = z["mg"], z["md"], z["r8"]
c = np.load(os.path.join(OUT, "daily_ml_candle.npz"))
body_r, up_sh, dn_sh, r5, dm60 = c["body_r"], c["up_sh"], c["dn_sh"], c["r5"], c["dm60"]

cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"), dtype={"date": str})
             .query("horizon == 1")["date"].unique())
years = np.array([int(cal[d][:4]) if 0 <= d < len(cal) else 0 for d in day])

prob = np.full(len(y), np.nan, np.float32)
for tr0, tr1, te0, te1 in SPLITS:
    tr = (years >= tr0) & (years <= tr1)
    te = (years >= te0) & (years <= te1)
    if tr.sum() < 1000 or te.sum() == 0:
        continue
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
    w, b = fit(np.clip((X[tr] - mu) / sd, -6, 6), y[tr].astype(np.float32))
    prob[te] = 1 / (1 + np.exp(-(np.clip((X[te] - mu) / sd, -6, 6) @ w + b)))

valid = np.isfinite(prob)
macd_ok = X[:, -1] >= 0.5
bad_candle = candle_filter.mask(body_r, up_sh, dn_sh)
bad_hot = hot_filter.mask(r5, dm60)
idx = np.flatnonzero(valid)
idx = idx[np.lexsort((-prob[idx], day[idx]))]

ALLD = len(cal)


def pick(use_macd=True, use_candle=True, use_hot=True, top=3):
    picked, cnt, last = [], {}, {}
    for i in idx:
        d = day[i]
        if cnt.get(d, 0) >= top:
            continue
        if use_macd and not macd_ok[i]:
            continue
        if use_candle and bad_candle[i]:
            continue
        if use_hot and bad_hot[i]:
            continue
        cc = int(cidx[i])
        if d - last.get(cc, -10**9) <= 5:
            continue
        cnt[d] = cnt.get(d, 0) + 1
        last[cc] = d
        picked.append(i)
    return np.array(picked)


def ev(name, p):
    if len(p) == 0:
        print(f"{name:<38} 无信号")
        return
    days = len({day[i] for i in p})
    print(f"{name:<38} n={len(p):>6} 覆盖 {days:>4} 天({days/ALLD*100:5.1f}%) "
          f"胜率 {(r8[p] > 0).mean()*100:5.1f}% 均值 {r8[p].mean():+6.3f}% "
          f"摸8 {(mg[p] >= 8).mean()*100:5.1f}% 破15 {(md[p] <= -15).mean()*100:5.1f}%")


print(f"交易日 {ALLD}，候选样本 {valid.sum()}")
print()
ev("当前（MACD+形态+过热+TOP3）", pick())
print("\n-- 逐个去掉 --")
ev("去 MACD 过滤", pick(use_macd=False))
ev("去形态过滤", pick(use_candle=False))
ev("去过热过滤", pick(use_hot=False))
ev("去 MACD + 形态", pick(use_macd=False, use_candle=False))
ev("全去（只要 TOP3）", pick(use_macd=False, use_candle=False, use_hot=False))
print("\n-- 只做 MACD（去形态+过热）--")
ev("只 MACD + TOP3", pick(use_candle=False, use_hot=False))
print("\n-- 放宽 TOP_N --")
for t in (5, 8, 10):
    ev(f"当前过滤 + TOP{t}", pick(top=t))
    ev(f"只 MACD + TOP{t}", pick(use_candle=False, use_hot=False, top=t))

print("\n-- 无信号日到底发生了什么 --")
base = pick()
have = {day[i] for i in base}
miss = [d for d in range(ALLD) if d not in have]
print(f"当前缺 {len(miss)} 天")
# 这些天里，候选池的 MACD 通过率
for d in miss[:0]:
    pass
mok = pd.Series(macd_ok[valid]).groupby(day[valid]).mean()
print(f"缺信号日的 MACD 通过率：中位 {mok.reindex(miss).median():.3f}，"
      f"有信号日中位 {mok.reindex(list(have)).median():.3f}")
# 如果这些天强行按 TOP3 买（忽略 MACD），结果如何
pm = pick(use_macd=False, use_candle=False, use_hot=False)
force = [i for i in pm if day[i] in set(miss)]
if force:
    f_ = np.array(force)
    print(f"在缺信号日强行买（忽略 MACD）: n={len(f_)} 胜率 {(r8[f_] > 0).mean()*100:.1f}% "
          f"均值 {r8[f_].mean():+.3f}% 破15 {(md[f_] <= -15).mean()*100:.1f}%")
