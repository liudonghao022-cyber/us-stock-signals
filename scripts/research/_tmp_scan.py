# -*- coding: utf-8 -*-
import os, sys
import numpy as np, pandas as pd
BASE = "E:/THS OPC/日常对话/运营功能之收费选股指标/美股"
sys.path.insert(0, BASE)
from lib.paths import mdirs
d = mdirs("美股", create=True)
f = pd.read_csv(os.path.join(d.output, "research_信号归因.csv"), dtype={"code": str})
z = np.load(os.path.join(d.output, "daily_paths.npz"))
o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"), dtype={"date": str})
             .query("horizon == 1")["date"].unique())
pos = {x: i for i, x in enumerate(cal)}

def fixed(tp, sl, hold=30):
    n = len(o30); ret = np.full(n, np.nan); day = np.zeros(n, int); done = np.zeros(n, bool)
    for k in range(hold):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        g = np.isfinite(co) & (co <= sl); h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any(): ret[s] = np.where(g[s], co[s], sl); day[s] = k+1; done |= s
        g = np.isfinite(co) & (co >= tp); h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any(): ret[t] = np.where(g[t], co[t], tp); day[t] = k+1; done |= t
    r = ~done & np.isfinite(c30[:, hold-1])
    ret[r] = c30[r, hold-1]; day[r] = hold
    return ret, day

def cap(mask, ret, day, init=100000.0):
    hold = day[mask].mean(); nm = mask.sum()/(len(cal)/21.0)
    slots = round(max(3.0, min(nm*hold/21.0, 40.0)), 2); pct = 1.0/slots
    by = {}
    for i in np.flatnonzero(mask):
        j = pos.get(f["date"].iat[i])
        if j is not None: by.setdefault(min(j+1, len(cal)-1), []).append(i)
    cash, opens, last = init, [], init
    eq = np.zeros(len(cal)); taken = skip = 0
    for t in range(len(cal)):
        keep = []
        for o in opens:
            if o["xi"] <= t: cash += o["sh"]*o["en"]*(1+o["r"]/100.0)
            else: keep.append(o)
        opens = keep
        for i in by.get(t, []):
            en = f["entry"].iat[i]
            if not np.isfinite(en) or en <= 0: continue
            budget = last*pct
            if cash < budget: skip += 1; continue
            sh = int(budget//en)
            if sh <= 0: skip += 1; continue
            cash -= sh*en
            opens.append({"xi": min(t+int(day[i]), len(cal)-1), "sh": sh, "en": en, "r": ret[i]})
            taken += 1
        eq[t] = cash + sum(o["sh"]*o["en"] for o in opens)
        last = eq[t]
    dd = (eq/np.maximum.accumulate(eq)-1).min()*100
    cagr = (eq[-1]/init)**(252.0/len(cal))-1
    return cagr*100, dd, eq[-1]

def ev(name, mask, ret, day):
    v = ret[mask]; v = v[np.isfinite(v)]
    a, dd, end = cap(mask, ret, day)
    print(f"{name:<34} n={len(v):>5} 胜率 {(v>0).mean()*100:5.1f}% 均值 {v.mean():+6.3f}% σ {v.std():5.2f} | 年化 {a:6.2f}% 回撤 {dd:7.2f}% 期末 ${end:,.0f}")

post2010 = (f["date"] >= "2010-01-01").to_numpy()
strong = f["强市"].to_numpy()
ma60up = (f["ma60上行"] == True).to_numpy(); r20lo = (f["r20"] < 10).to_numpy()
vr_ok = (f["vr"] >= 1.2).to_numpy()
print("== 弱市不做 + 各止盈 ==")
for tp in (4,5,6,7,8,10):
    r, dd = fixed(tp, -15); ev(f"{tp}% 止盈", post2010 & strong, r, dd)
print("\n== 弱市严格(ma60上行+r20<10+放量) ==")
for tp in (5,6,7,8):
    r, dd = fixed(tp, -15); ev(f"{tp}% 止盈", post2010 & (strong | (ma60up & r20lo & vr_ok)), r, dd)
print("\n== 全期（含 2005-2009）弱市不做 ==")
for tp in (6,7,8):
    r, dd = fixed(tp, -15); ev(f"{tp}% 止盈", strong, r, dd)
