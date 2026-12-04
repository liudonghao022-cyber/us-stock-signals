# -*- coding: utf-8 -*-
"""形态过滤前后对比：被换掉的信号、原因分布、整天无信号的日子。"""
import os, sys
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE); sys.path.insert(0, os.path.join(BASE, "scripts"))
from run_daily_model import SPLITS, TOP_N, fit
from lib import candle_filter

OUT = os.path.join(BASE, "output")
z = np.load(os.path.join(OUT, "daily_ml.npz"))
X, y, day = z["X"], z["y"], z["day"]; cidx = z["cidx"]; codes = z["codes"]
c = np.load(os.path.join(OUT, "daily_ml_candle.npz"))
body_r, up_sh, dn_sh = c["body_r"], c["up_sh"], c["dn_sh"]
cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"), dtype={"date": str}).query("horizon == 1")["date"].unique())
years = np.array([int(cal[d][:4]) if 0 <= d < len(cal) else 0 for d in day])
prob = np.full(len(y), np.nan, np.float32)
for tr0, tr1, te0, te1 in SPLITS:
    tr = (years >= tr0) & (years <= tr1); te = (years >= te0) & (years <= te1)
    if tr.sum() < 1000 or te.sum() == 0: continue
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
    w, b = fit(np.clip((X[tr]-mu)/sd, -6, 6), y[tr].astype(np.float32))
    prob[te] = 1/(1+np.exp(-(np.clip((X[te]-mu)/sd, -6, 6) @ w + b)))
valid = np.isfinite(prob); bad = candle_filter.mask(body_r, up_sh, dn_sh)
idx = np.flatnonzero(valid); idx = idx[np.lexsort((-prob[idx], day[idx]))]

def pick(use_filter):
    picked, cnt, last = [], {}, {}
    for i in idx:
        d = day[i]
        if cnt.get(d, 0) >= TOP_N: continue
        if X[i, -1] < 0.5: continue
        if use_filter and bad[i]: continue
        cc = int(cidx[i])
        if d - last.get(cc, -10**9) <= 5: continue
        cnt[d] = cnt.get(d, 0)+1; last[cc] = d; picked.append(i)
    return set(picked)

old, new = pick(False), pick(True)
print(f"过滤前 {len(old)} 条 / 过滤后 {len(new)} 条，换掉 {len(old-new)} 条（{len(old-new)/len(old)*100:.0f}%）")
newdays = {day[j] for j in new}
print(f"整天变空的日子: {len({day[i] for i in old if day[i] not in newdays})} 天")

rows = []
for i in old-new:
    why = candle_filter.bad(body_r[i], up_sh[i], dn_sh[i])[1]
    rows.append(why or "让位(同日已满)")
print(pd.Series(rows).value_counts().to_string())

print("\n最近 10 条被换掉的：")
for i in sorted(old-new, key=lambda x: -day[x])[:10]:
    why = candle_filter.bad(body_r[i], up_sh[i], dn_sh[i])[1] or "让位"
    print(f"  {cal[day[i]]}  {codes[cidx[i]]:<6} p={prob[i]:.3f}  "
          f"实体/振幅={body_r[i]:.3f}  上缺口={up_sh[i]*100:+.2f}%  下缺口={dn_sh[i]*100:+.2f}%  → {why}")
