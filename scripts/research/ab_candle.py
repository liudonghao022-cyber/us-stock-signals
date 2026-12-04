# -*- coding: utf-8 -*-
"""单变量敏感性：只改小实体阈值 / 只改缺口阈值。"""
import os, sys
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE); sys.path.insert(0, os.path.join(BASE, "scripts"))
from run_daily_model import SPLITS, TOP_N, fit
OUT = os.path.join(BASE, "output")
z = np.load(os.path.join(OUT, "daily_ml.npz"))
X, y, day = z["X"], z["y"], z["day"]; cidx = z["cidx"]; mg, md, r8 = z["mg"], z["md"], z["r8"]
c = np.load(os.path.join(OUT, "daily_ml_candle.npz"))
body_r, up_sh, dn_sh = c["body_r"], c["up_sh"], c["dn_sh"]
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
idx = np.flatnonzero(valid); idx = idx[np.lexsort((-prob[idx], day[idx]))]

def run(name, bad):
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
    print(f"{name:<40} 条数 {len(p):>6} 达标 {yy.mean()*100:5.1f}% 摸8 {(mg[p]>=8).mean()*100:5.1f}% "
          f"破15 {(md[p]<-15).mean()*100:5.1f}% 8%胜率 {(r8[p]>0).mean()*100:5.1f}% 均值 {r8[p].mean():+6.3f}%")

run("关掉（基线）", np.zeros(len(y), bool))
for b in (0.15, 0.20, 0.25, 0.30):
    run(f"小实体<={b:.2f} + 缺口0.5%", (body_r <= b) | (up_sh >= 0.005) | (dn_sh >= 0.005))
for g in (0.0, 0.003, 0.005, 0.01):
    run(f"小实体<=0.30 + 缺口{g*100:.1f}%", (body_r <= 0.30) | (up_sh >= g) | (dn_sh >= g))
run("只剔小实体<=0.30（不剔跳空）", body_r <= 0.30)
run("只剔跳空0.5%（不剔实体）", (up_sh >= 0.005) | (dn_sh >= 0.005))
