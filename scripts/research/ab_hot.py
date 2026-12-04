# -*- coding: utf-8 -*-
"""测「位置过热」过滤：短期涨幅 / 距 MA60 偏离 上限，对每日精选的影响。"""
import os, sys
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE); sys.path.insert(0, os.path.join(BASE, "scripts"))
from run_daily_model import SPLITS, TOP_N, fit
from lib import candle_filter
OUT = os.path.join(BASE, "output")
z = np.load(os.path.join(OUT, "daily_ml.npz"))
X, y, day = z["X"], z["y"], z["day"]; cidx = z["cidx"]; codes = z["codes"]
mg, md, r8 = z["mg"], z["md"], z["r8"]
c = np.load(os.path.join(OUT, "daily_ml_candle.npz"))
body_r, up_sh, dn_sh = c["body_r"], c["up_sh"], c["dn_sh"]
r3, r5, r10, dm60 = c["r3"], c["r5"], c["r10"], c["dm60"]
cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"), dtype={"date": str}).query("horizon == 1")["date"].unique())
years = np.array([int(cal[d][:4]) if 0 <= d < len(cal) else 0 for d in day])
prob = np.full(len(y), np.nan, np.float32)
for tr0, tr1, te0, te1 in SPLITS:
    tr = (years >= tr0) & (years <= tr1); te = (years >= te0) & (years <= te1)
    if tr.sum() < 1000 or te.sum() == 0: continue
    mu, sd = X[tr].mean(0), X[tr].std(0)+1e-6
    w, b = fit(np.clip((X[tr]-mu)/sd, -6, 6), y[tr].astype(np.float32))
    prob[te] = 1/(1+np.exp(-(np.clip((X[te]-mu)/sd, -6, 6) @ w + b)))
valid = np.isfinite(prob)
base_bad = candle_filter.mask(body_r, up_sh, dn_sh)
idx = np.flatnonzero(valid); idx = idx[np.lexsort((-prob[idx], day[idx]))]

def run(name, extra_bad):
    bad = base_bad | extra_bad
    picked, cnt, last = [], {}, {}
    for i in idx:
        d = day[i]
        if cnt.get(d,0) >= TOP_N: continue
        if X[i,-1] < 0.5: continue
        if bad[i]: continue
        cc = int(cidx[i])
        if d - last.get(cc, -10**9) <= 5: continue
        cnt[d] = cnt.get(d,0)+1; last[cc] = d; picked.append(i)
    p = np.array(picked); yy = y[p]
    print(f"{name:<32} 条数 {len(p):>6} 达标 {yy.mean()*100:5.1f}% 摸8 {(mg[p]>=8).mean()*100:5.1f}% "
          f"破15 {(md[p]<-15).mean()*100:5.1f}% 胜率 {(r8[p]>0).mean()*100:5.1f}% 均值 {r8[p].mean():+6.3f}%")

no = np.zeros(len(y), bool)
run("当前（只有形态过滤）", no)
print("\n-- 5日涨幅上限 --")
for t in (0.08, 0.10, 0.12, 0.15, 0.20):
    run(f"r5 <= {t*100:.0f}%", r5 > t)
print("\n-- 10日涨幅上限 --")
for t in (0.10, 0.15, 0.20, 0.25):
    run(f"r10 <= {t*100:.0f}%", r10 > t)
print("\n-- 距 MA60 偏离上限 --")
for t in (0.10, 0.15, 0.20, 0.25, 0.30):
    run(f"dm60 <= {t*100:.0f}%", dm60 > t)
print("\n-- 组合 --")
run("r5<=12% + dm60<=20%", (r5 > 0.12) | (dm60 > 0.20))
run("r5<=15% + dm60<=20%", (r5 > 0.15) | (dm60 > 0.20))
run("r5<=15% + dm60<=25%", (r5 > 0.15) | (dm60 > 0.25))
run("r5<=20% + dm60<=25%", (r5 > 0.20) | (dm60 > 0.25))
