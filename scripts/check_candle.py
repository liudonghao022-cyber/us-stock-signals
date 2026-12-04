# -*- coding: utf-8 -*-
"""校验：最终每日精选表里，是否还有「跳空/小实体/十字星」的信号日。"""
import os, sys
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import candle_filter, engine
from lib.paths import mdirs

d = mdirs("美股", create=True)
f = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
f["date"] = f["date"].astype(str)
print(f"最终表 {len(f)} 条，覆盖 {f['date'].nunique()} 天")
rows = []
for code, g in f.groupby("code"):
    b = engine.load_bars(d.bars, code)
    if b is None: continue
    ratio = (b["adjclose"] / b["close"]).to_numpy(float)
    O = b["open"].to_numpy(float)*ratio; H = b["high"].to_numpy(float)*ratio
    L = b["low"].to_numpy(float)*ratio; C = b["adjclose"].to_numpy(float)
    idx = {dt: i for i, dt in enumerate(b["date"].astype(str))}
    for r in g.itertuples():
        i = idx.get(r.date)
        if i is None or i < 1: continue
        rng = H[i]-L[i]
        br = abs(C[i]-O[i])/rng if rng > 1e-9 else 0.0
        up = O[i]/H[i-1]-1 if H[i-1] > 0 else 0.0
        dn = L[i-1]/O[i]-1 if O[i] > 0 else 0.0
        bad, why = candle_filter.bad(br, up, dn)
        rows.append(dict(code=code, date=r.date, body_r=br, up=up, dn=dn, bad=bad, why=why))
df = pd.DataFrame(rows)
print(f"可校验 {len(df)} 条，命中形态 {int(df['bad'].sum())}（{df['bad'].mean()*100:.2f}%）")
if df["bad"].any():
    print(df[df["bad"]].groupby("why").size().to_string())
    print(df[df["bad"]].head(10).to_string(index=False))
print("实体/振幅 最低 3 个:", np.round(np.sort(df.body_r)[:3], 4))
print("向上缺口 最大 3 个:", np.round(np.sort(df.up)[-3:]*100, 3), "%")
print("向下缺口 最大 3 个:", np.round(np.sort(df.dn)[-3:]*100, 3), "%")
