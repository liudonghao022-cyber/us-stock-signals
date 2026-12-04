# -*- coding: utf-8 -*-
"""第二轮：在 ATR 止损基础上加保本 / 移动止损，看能否救回胜率。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

d = mdirs("美股", create=True)
OUT = d.output
z = np.load(os.path.join(OUT, "daily_paths.npz"))
o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
T = {k: z[k] for k in z.files if k not in ("o30", "h30", "l30", "c30", "ok")}
atr = np.abs(T["atr"])
n = len(o30)

f = pd.read_csv(os.path.join(OUT, "每日精选_最终.csv"), dtype={"code": str})
f["date"] = f["date"].astype(str)
f = f[f["exit_ret"].notna()].reset_index(drop=True)


def run(tp, sl, hold=30, be_at=None, trail=None):
    """be_at: 盈利达到该 % 后止损上移到 0；trail: 从最高点回撤 k×ATR 离场。"""
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    done = np.zeros(n, bool)
    cur_sl = sl.astype(float).copy()
    peak = np.full(n, -1e9)
    for k in range(hold):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        g = np.isfinite(co) & (co <= cur_sl)
        h = np.isfinite(cl) & (cl <= cur_sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], cur_sl[s])
            day[s] = k + 1
            done |= s
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp[t])
            day[t] = k + 1
            done |= t
        # 更新最高点、保本止损、移动止损
        if be_at is not None or trail is not None:
            peak = np.where(np.isfinite(ch), np.maximum(peak, ch), peak)
            if be_at is not None:
                cur_sl = np.where((~done) & (peak >= be_at), np.maximum(cur_sl, 0.0), cur_sl)
            if trail is not None:
                cur_sl = np.where((~done) & np.isfinite(peak),
                                  np.maximum(cur_sl, peak - trail * atr), cur_sl)
    r = ~done & np.isfinite(c30[:, hold - 1])
    ret[r] = c30[r, hold - 1]
    day[r] = hold
    return ret, day


def cap(ret, day, init=100000.0):
    cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"), dtype={"date": str})
                 .query("horizon == 1")["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    hold = np.nanmean(day)
    nm = len(f) / (len(cal) / 21.0)
    slots = round(max(3.0, min(nm * hold / 21.0, 40.0)), 2)
    pct = 1.0 / slots
    by = {}
    for i in range(len(f)):
        j = pos.get(f["date"].iat[i])
        if j is not None:
            by.setdefault(min(j + 1, len(cal) - 1), []).append(i)
    cash, opens, last = init, [], init
    eq = np.zeros(len(cal))
    taken = skip = 0
    for t in range(len(cal)):
        keep = []
        for o in opens:
            if o["xi"] <= t:
                cash += o["sh"] * o["en"] * (1 + o["r"] / 100.0)
            else:
                keep.append(o)
        opens = keep
        for i in by.get(t, []):
            en = f["entry"].iat[i]
            if not np.isfinite(en) or en <= 0 or not np.isfinite(ret[i]):
                continue
            budget = last * pct
            if cash < budget:
                skip += 1
                continue
            sh = int(budget // en)
            if sh <= 0:
                skip += 1
                continue
            cash -= sh * en
            opens.append({"xi": min(t + int(day[i]), len(cal) - 1), "sh": sh, "en": en, "r": ret[i]})
            taken += 1
        eq[t] = cash + sum(o["sh"] * o["en"] for o in opens)
        last = eq[t]
    dd = (eq / np.maximum.accumulate(eq) - 1).min() * 100
    return ((eq[-1] / init) ** (252.0 / len(cal)) - 1) * 100, dd


def ev(name, tp, sl, **kw):
    ret, day = run(tp, sl, **kw)
    v = ret[np.isfinite(ret)]
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    a, dd = cap(ret, day)
    print(f"{name:<40} 胜率 {win.mean()*100:5.1f}%  均值 {v.mean():+6.3f}%  "
          f"盈亏比 {abs(aw/al) if al else 0:4.2f}  持有 {np.nanmean(day):4.1f}日 | "
          f"年化 {a:6.2f}%  回撤 {dd:7.2f}%")


print("=== 基准：4×ATR / 2×ATR ===")
tp4 = np.clip(4 * atr, 4, 30)
sl2 = -np.clip(2 * atr, 2.5, 12)
ev("4ATR/2ATR 纯固定", tp4, sl2)

print("\n=== 加保本止损（盈利 X% 后止损上移到成本）===")
for be in (3, 4, 5, 6, 8):
    ev(f"4ATR/2ATR + 保本 @{be}%", tp4, sl2, be_at=be)

print("\n=== 加移动止损（最高点回撤 k×ATR）===")
for tr in (1.5, 2.0, 2.5, 3.0):
    ev(f"4ATR/2ATR + 移动 {tr}ATR", tp4, sl2, trail=tr)

print("\n=== 保本 + 移动组合 ===")
for be, tr in ((4, 2.5), (5, 2.5), (5, 3.0), (6, 3.0)):
    ev(f"4ATR/2ATR + 保本{be}% + 移动{tr}ATR", tp4, sl2, be_at=be, trail=tr)

print("\n=== 3ATR/1.5ATR 系列（更短更快）===")
tp3 = np.clip(3 * atr, 4, 25)
sl15 = -np.clip(1.5 * atr, 2.5, 10)
ev("3ATR/1.5ATR 纯固定", tp3, sl15)
for be in (3, 4, 5):
    ev(f"3ATR/1.5ATR + 保本 @{be}%", tp3, sl15, be_at=be)
for tr in (2.0, 2.5):
    ev(f"3ATR/1.5ATR + 移动 {tr}ATR", tp3, sl15, trail=tr)

print("\n=== 3.5ATR / 2ATR ===")
tp35 = np.clip(3.5 * atr, 4, 28)
ev("3.5ATR/2ATR 纯固定", tp35, sl2)
for be in (4, 5):
    ev(f"3.5ATR/2ATR + 保本 @{be}%", tp35, sl2, be_at=be)
for tr in (2.0, 2.5):
    ev(f"3.5ATR/2ATR + 移动 {tr}ATR", tp35, sl2, trail=tr)
