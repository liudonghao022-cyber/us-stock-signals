# -*- coding: utf-8 -*-
"""综合验证：止盈 7% + 弱市加严，看胜率/均值/回撤/年化一起怎么走。

对齐说明：research_信号归因.csv 与 daily_paths.npz 都来自 每日精选_最终.csv
的「已完成退出」行，顺序一致，可直接按位置索引。
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

d = mdirs("美股", create=True)
f = pd.read_csv(os.path.join(d.output, "research_信号归因.csv"), dtype={"code": str})
z = np.load(os.path.join(d.output, "daily_paths.npz"))
o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
assert len(f) == len(o30), (len(f), len(o30))

cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"), dtype={"date": str})
             .query("horizon == 1")["date"].unique())
pos = {x: i for i, x in enumerate(cal)}


def fixed(tp, sl, hold=30):
    n = len(o30)
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    done = np.zeros(n, bool)
    for k in range(hold):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl); day[s] = k + 1; done |= s
        g = np.isfinite(co) & (co >= tp)
        h = np.isfinite(ch) & (ch >= tp)
        t = (~done) & (g | h)
        if t.any():
            ret[t] = np.where(g[t], co[t], tp); day[t] = k + 1; done |= t
    r = ~done & np.isfinite(c30[:, hold - 1])
    ret[r] = c30[r, hold - 1]; day[r] = hold
    return ret, day


def capital_sim(mask, ret, day, init=100000.0):
    """固定本金、每笔=净值/槽位、逐日盯市、现金不足跳过。"""
    hold = day[mask].mean()
    nm = mask.sum() / (len(cal) / 21.0)
    slots = round(max(3.0, min(nm * hold / 21.0, 40.0)), 2)
    pct = 1.0 / slots
    by = {}
    for i in np.flatnonzero(mask):
        j = pos.get(f["date"].iat[i])
        if j is None:
            continue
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
            if not np.isfinite(en) or en <= 0:
                continue
            budget = last * pct
            if cash < budget:
                skip += 1; continue
            sh = int(budget // en)
            if sh <= 0:
                skip += 1; continue
            cash -= sh * en
            opens.append({"xi": min(t + int(day[i]), len(cal) - 1), "sh": sh, "en": en, "r": ret[i]})
            taken += 1
        eq[t] = cash + sum(o["sh"] * o["en"] * (1 + (ret[[k for k in by.get(0, [])]] and 0) / 100.0) for o in [])
        eq[t] = cash + sum(o["sh"] * o["en"] for o in opens)
        last = eq[t]
    dd = (eq / np.maximum.accumulate(eq) - 1).min() * 100
    cagr = (eq[-1] / init) ** (252.0 / len(cal)) - 1
    return dict(年化=round(cagr * 100, 2), 回撤=round(dd, 2), 期末=round(eq[-1]),
                成交=taken, 跳过=skip, 槽位=slots)


def ev(name, mask, ret, day):
    v = ret[mask]
    v = v[np.isfinite(v)]
    cs = capital_sim(mask, ret, day)
    print(f"{name:<30} n={len(v):>5} 胜率 {(v>0).mean()*100:5.1f}% 均值 {v.mean():+6.3f}% "
          f"σ {v.std():5.2f} 持 {day[mask].mean():4.1f}日 | 年化 {cs['年化']:6.2f}% "
          f"回撤 {cs['回撤']:7.2f}% 期末 ${cs['期末']:,}")


allm = np.ones(len(f), bool)
r8, d8 = fixed(8, -15)
r7, d7 = fixed(7, -15)
r6, d6 = fixed(6, -15)

print("== 只改止盈 ==")
ev("8%（当前）", allm, r8, d8)
ev("7%", allm, r7, d7)
ev("6%", allm, r6, d6)

print("\n== 弱市加严（2010 年后口径）==")
post2010 = (f["date"] >= "2010-01-01").to_numpy()
strong = f["强市"].to_numpy()
ma60up = (f["ma60上行"] == True).to_numpy()   # noqa: E712
r20lo = (f["r20"] < 10).to_numpy()
vr_ok = (f["vr"] >= 1.2).to_numpy()
ma5_10 = (f["ma5>ma10"] == True).to_numpy()   # noqa: E712

weak_ok = ma60up & r20lo
weak_strict = ma60up & r20lo & vr_ok
for nm, keep_weak in (("弱市不做", np.zeros(len(f), bool)),
                      ("弱市要 ma60上行+r20<10", weak_ok),
                      ("弱市要 ma60上行+r20<10+放量", weak_strict)):
    m = post2010 & (strong | keep_weak)
    print(f"\n-- {nm} --")
    ev("  7% 止盈", m, r7, d7)
    ev("  8% 止盈", m, r8, d8)

print("\n== 再叠加 ma5>ma10（全样本）==")
for nm, m in (("2010后 + 弱市加严 + ma5>ma10", post2010 & (strong | weak_ok) & ma5_10),):
    ev(nm, m, r7, d7)
