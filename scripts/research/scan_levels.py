# -*- coding: utf-8 -*-
"""止盈止损方案对比：固定百分比 vs ATR 倍数 vs 技术位（支撑/阻力）。

所有方案共用同一批信号与同一条 30 日路径，只改出场规则，因此可以直接比。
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
z = np.load(os.path.join(OUT, "daily_paths.npz"))
o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
ok = z["ok"]
T = {k: z[k] for k in z.files if k not in ("o30", "h30", "l30", "c30", "ok")}

f = pd.read_csv(os.path.join(OUT, "每日精选_最终.csv"), dtype={"code": str})
f["date"] = f["date"].astype(str)
f = f[f["exit_ret"].notna()].reset_index(drop=True)
assert len(f) == len(ok), (len(f), len(ok))


def run(tp, sl, hold=30):
    """tp/sl 为 N 元素数组（相对 entry 的 %，sl 为负）。返回收益与持有天数。"""
    n = len(ok)
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    done = np.zeros(n, bool)
    tp = np.asarray(tp, float)
    sl = np.asarray(sl, float)
    for k in range(hold):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        # 止损：开盘已跌破 → 开盘价成交；盘中跌破 → 按 sl 成交
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl[s])
            day[s] = k + 1
            done |= s
        # 止盈
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp[t])
            day[t] = k + 1
            done |= t
    r = ~done & np.isfinite(c30[:, hold - 1])
    ret[r] = c30[r, hold - 1]
    day[r] = hold
    return ret, day


def cap(ret, day, init=100000.0):
    """逐日盯市资金模拟，槽位与实盘同口径。"""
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
    cagr = (eq[-1] / init) ** (252.0 / len(cal)) - 1
    return cagr * 100, dd, eq[-1], taken, skip


def ev(name, tp, sl):
    ret, day = run(tp, sl)
    v = ret[np.isfinite(ret)]
    win = v > 0
    aw = v[win].mean() if win.any() else 0
    al = v[~win].mean() if (~win).any() else 0
    a, dd, end, tk, sk = cap(ret, day)
    print(f"{name:<38} 胜率 {win.mean()*100:5.1f}%  均值 {v.mean():+6.3f}%  "
          f"盈亏比 {abs(aw/al) if al else 0:4.2f}  均盈 {aw:+5.2f}  均亏 {al:+6.2f}  "
          f"持有 {np.nanmean(day):4.1f}日 | 年化 {a:6.2f}%  回撤 {dd:7.2f}%")
    return a, dd


n = len(ok)
print(f"样本 {n} 条\n")
print("=== 一、固定百分比 ===")
for tp, sl in ((6, -15), (8, -15), (10, -10), (12, -6), (15, -7.5), (9, -6), (6, -6), (8, -8)):
    ev(f"止盈 {tp}% / 止损 {sl}%", np.full(n, tp), np.full(n, sl))

print("\n=== 二、ATR 倍数（止盈 = k1×ATR，止损 = -k2×ATR）===")
atr = np.abs(T["atr"])
for k1, k2 in ((2, 1), (2.5, 1), (3, 1), (3, 1.5), (4, 1.5), (4, 2), (5, 2), (6, 2)):
    tp = np.clip(k1 * atr, 4, 30)
    sl = -np.clip(k2 * atr, 2.5, 12)
    ev(f"TP {k1}×ATR / SL {k2}×ATR", tp, sl)

print("\n=== 三、技术位（止损=支撑-0.3ATR，止盈=阻力）===")
sup, res = T["sup"], T["res"]
for pad in (0.2, 0.3, 0.5):
    for rmin in (1.5, 2.0):
        sl = np.clip(sup - pad * atr, -10, -2.5)
        need = -sl * rmin                       # 要求的止盈距离
        tp = np.where(np.isfinite(res), np.maximum(res, need), need)
        tp = np.clip(tp, 3, 30)
        ev(f"SL=支撑-{pad}ATR, TP≥{rmin}×止损", tp, sl)

print("\n=== 四、技术位止盈（阻力）配 ATR 止损 ===")
for k2 in (1.0, 1.5):
    sl = -np.clip(k2 * atr, 2.5, 10)
    for cap_ in (15, 20, 25):
        tp = np.where(np.isfinite(res), np.minimum(res, cap_), cap_)
        tp = np.maximum(tp, -sl * 1.5)
        ev(f"TP=阻力(≤{cap_}%) / SL {k2}×ATR", tp, sl)
