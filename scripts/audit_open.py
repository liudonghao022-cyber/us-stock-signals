# -*- coding: utf-8 -*-
"""现存问题体检：分段样本外、资金口径、数据质量。"""
import json, os, sys
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE); sys.path.insert(0, os.path.join(BASE, "scripts"))
from run_daily_model import SPLITS, TOP_N, fit
from lib import candle_filter, hot_filter, engine
from lib.paths import mdirs

OUT = os.path.join(BASE, "output")
z = np.load(os.path.join(OUT, "daily_ml.npz"))
X, y, day = z["X"], z["y"], z["day"]; cidx = z["cidx"]
mg, md, r8 = z["mg"], z["md"], z["r8"]
c = np.load(os.path.join(OUT, "daily_ml_candle.npz"))
body_r, up_sh, dn_sh, r5, dm60 = c["body_r"], c["up_sh"], c["dn_sh"], c["r5"], c["dm60"]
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
bc = candle_filter.mask(body_r, up_sh, dn_sh)
bh = hot_filter.mask(r5, dm60)
idx = np.flatnonzero(valid); idx = idx[np.lexsort((-prob[idx], day[idx]))]

def picks(bad, lo=None, hi=None):
    out, cnt, last = [], {}, {}
    for i in idx:
        d = day[i]; yr = years[i]
        if lo is not None and not (lo <= yr <= hi): continue
        if cnt.get(d,0) >= TOP_N: continue
        if X[i,-1] < 0.5: continue
        if bad[i]: continue
        cc = int(cidx[i])
        if d - last.get(cc, -10**9) <= 5: continue
        cnt[d] = cnt.get(d,0)+1; last[cc] = d; out.append(i)
    return np.array(out)

def stat(p, tag):
    if len(p) == 0: return
    print(f"  {tag:<26} n={len(p):>5} 达标 {y[p].mean()*100:5.1f}%  破15 {(md[p]<-15).mean()*100:5.1f}%  均值 {r8[p].mean():+6.3f}%")

print("【A】分段看，两道门槛是真有效还是拟合噪声")
none = np.zeros(len(y), bool)
both = bc | bh
for lo, hi, nm in ((2010, 2019, "2010-2019"), (2020, 2026, "2020-2026")):
    print(f" {nm}:")
    stat(picks(none, lo, hi), "无门槛")
    stat(picks(bc, lo, hi), "只形态")
    stat(picks(bh, lo, hi), "只过热")
    stat(picks(both, lo, hi), "形态+过热")

print("\n【B】训练集里有多少是「会被过滤掉」的样本")
print(f"  形态剔除 {(bc[valid]).mean()*100:.1f}%   过热剔除 {(bh[valid]).mean()*100:.1f}%   两者 {(bc|bh)[valid].mean()*100:.1f}%")

print("\n【C】资金面板口径：等权月均 vs 加权")
s = open(os.path.join(BASE, "dashboard", "data", "capital_daily.js"), encoding="utf-8").read()
j = json.loads(s[s.index("=")+1:].rstrip().rstrip(";"))
mo = [m for m in j["months"] if m["月度收益率%"] is not None]
tot = sum(m["当月盈亏_1股"] for m in mo)
avg_cap = np.mean([m["月均在持本金_1股"] for m in mo])
eq = np.mean([m["月度收益率%"] for m in mo])
wt = tot / avg_cap * 100
print(f"  等权月均 {eq:.3f}%  → 年化 {((1+eq/100)**12-1)*100:.2f}%")
print(f"  加权月均 {wt:.3f}%  → 年化 {((1+wt/100)**12-1)*100:.2f}%   （总盈亏 {tot:,.0f} / 平均本金 {avg_cap:,.0f} / {len(mo)} 月）")
top = sorted(mo, key=lambda m: -abs(m["月度收益率%"]-eq))[:5]
print("  偏离最大的 5 个月：", [(m["月份"], m["月度收益率%"], round(m["月均在持本金_1股"])) for m in top])

print("\n【D】数据质量：单日 >3 倍跳变（未复权合股）")
d = mdirs("美股")
uni = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
syms = sorted({s for s in uni["symbol"].astype(str) if os.path.exists(os.path.join(d.bars, s.replace("/","_")+".csv.gz"))})
bad_syms = []
for s in syms:
    b = engine.load_bars(d.bars, s)
    if b is None: continue
    C = b["adjclose"].to_numpy(float)
    if len(C) < 2: continue
    rr = C[1:] / C[:-1]
    if (rr > 3).any() or (rr < 0.25).any():
        bad_syms.append(s)
print(f"  {len(bad_syms)} / {len(syms)} 只（{len(bad_syms)/len(syms)*100:.1f}%）有 >3 倍或 <1/4 的单日跳变")
