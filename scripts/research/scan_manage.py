# -*- coding: utf-8 -*-
"""出场结构对比：固定止盈 vs 分批止盈 vs 移动止盈 vs 时间止损。

目标不是「均值最高」，而是「胜率高 + 波动小 + 年化不明显变差」。
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

d = mdirs("美股", create=True)
z = np.load(os.path.join(d.output, "daily_paths.npz"))
o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
N, H = o30.shape


def fixed(tp, sl, hold):
    """固定止盈/止损/到期。"""
    ret = np.full(N, np.nan)
    day = np.zeros(N, int)
    done = np.zeros(N, bool)
    for k in range(min(hold, H)):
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


def partial(tp1, frac, sl, hold, tp2=np.inf):
    """分批止盈：摸到 tp1 先卖 frac 比例，剩余持到 tp2 / 止损 / 到期。"""
    ret = np.full(N, np.nan)
    day = np.zeros(N, int)
    sold = np.zeros(N)                 # 已卖出比例
    acc = np.zeros(N)                  # 已实现收益（加权）
    done = np.zeros(N, bool)
    for k in range(min(hold, H)):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        # 第一部分：摸 tp1
        g = np.isfinite(co) & (co >= tp1)
        h = np.isfinite(ch) & (ch >= tp1)
        t = (sold < 1e-9) & (g | h)
        if t.any():
            px = np.where(g[t], co[t], tp1)
            acc[t] += frac * px
            sold[t] = frac
        # 剩余部分止损
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            px = np.where(g[s], co[s], sl)
            ret[s] = acc[s] + (1 - sold[s]) * px
            day[s] = k + 1
            done |= s
        # 剩余部分摸 tp2
        if np.isfinite(tp2):
            g = np.isfinite(co) & (co >= tp2)
            h = np.isfinite(ch) & (ch >= tp2)
            t2 = (~done) & (sold > 1e-9) & (g | h)
            if t2.any():
                px = np.where(g[t2], co[t2], tp2)
                ret[t2] = acc[t2] + (1 - sold[t2]) * px
                day[t2] = k + 1
                done |= t2
    r = ~done & np.isfinite(c30[:, hold - 1])
    px = c30[r, hold - 1]
    ret[r] = acc[r] + (1 - sold[r]) * px
    day[r] = hold
    return ret, day


def trailing(sl, hold, arm=5.0, back=3.0):
    """移动止盈：浮盈达到 arm% 后启动，从最高点回撤 back% 出场。"""
    ret = np.full(N, np.nan)
    day = np.zeros(N, int)
    done = np.zeros(N, bool)
    peak = np.full(N, -np.inf)
    armed = np.zeros(N, bool)
    for k in range(min(hold, H)):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        # 更新最高（用当日最高价，保守用收盘更真实，这里用 high）
        peak = np.where(np.isfinite(ch), np.maximum(peak, ch), peak)
        armed |= peak >= arm
        # 止损
        g = np.isfinite(co) & (co <= sl)
        h = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g | h)
        if s.any():
            ret[s] = np.where(g[s], co[s], sl); day[s] = k + 1; done |= s
        # 移动止盈：当日最低跌破 peak-back
        trig = armed & np.isfinite(cl) & (cl <= peak - back)
        t = (~done) & trig
        if t.any():
            px = np.minimum(np.where(np.isfinite(co[t]), co[t], peak[t] - back), peak[t] - back)
            ret[t] = px; day[t] = k + 1; done |= t
    r = ~done & np.isfinite(c30[:, hold - 1])
    ret[r] = c30[r, hold - 1]; day[r] = hold
    return ret, day


def timestop(tp, sl, hold, t_days, t_min):
    """持有 t_days 天后若浮盈仍低于 t_min%，就出场（释放资金）。"""
    ret, day = fixed(tp, sl, hold)
    need = (~np.isfinite(c30[:, t_days - 1])) | (day > t_days)
    c = c30[:, t_days - 1]
    hit = need & np.isfinite(c) & (c < t_min) & (day > t_days)
    ret[hit] = c[hit]
    day[hit] = t_days
    return ret, day


def ev(name, ret, day):
    v = ret[np.isfinite(ret)]
    if len(v) == 0:
        return
    win = (v > 0).mean() * 100
    avg = v.mean()
    sd = v.std()
    hold = day[np.isfinite(ret)].mean()
    # 年化近似：每笔均值 × 每年周转次数
    turn = 252 / max(hold, 1)
    print(f"{name:<32} 胜率 {win:5.1f}%  均值 {avg:+6.3f}%  σ {sd:5.2f}  "
          f"持有 {hold:4.1f}日  年化≈{avg*turn:6.2f}%  最差 {v.min():6.1f}%  "
          f"5%分位 {np.percentile(v,5):6.2f}%")


print("基线")
ev("8%/-15%/30日", *fixed(8, -15, 30))
print("\n固定止盈（找胜率拐点）")
for tp in (4, 5, 6, 7, 8):
    ev(f"{tp}%/-15%/30日", *fixed(tp, -15, 30))
print("\n分批止盈（先锁一半，剩一半跑）")
for tp1, fr in ((4, 0.5), (5, 0.5), (5, 0.6), (6, 0.5), (6, 0.6), (8, 0.5)):
    ev(f"{tp1}%出{int(fr*100)}% + 剩余30日", *partial(tp1, fr, -15, 30))
    ev(f"{tp1}%出{int(fr*100)}% + 剩余12%/-15%", *partial(tp1, fr, -15, 30, 12))
print("\n移动止盈（浮盈5%启动，回撤3%出）")
for arm, bk in ((5, 3), (5, 2), (8, 3), (6, 3), (6, 4)):
    ev(f"启动{arm}% 回撤{bk}%", *trailing(-15, 30, arm, bk))
print("\n时间止损（10 日不达 +2% 就换）")
ev("6%/-15%/30日 + 10日止", *timestop(6, -15, 30, 10, 2))
ev("8%/-15%/30日 + 10日止", *timestop(8, -15, 30, 10, 2))
ev("6%/-15%/30日 + 15日止", *timestop(6, -15, 30, 15, 2))
print("\n组合：分批 + 时间止损")
r, dd = partial(5, 0.5, -15, 30)
ev("5%出50% + 剩余30日", r, dd)
r2, dd2 = timestop(8, -15, 30, 10, 2)
ev("时间止损(6%版) 对照", *timestop(6, -15, 30, 10, 2))
