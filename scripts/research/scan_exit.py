# -*- coding: utf-8 -*-
"""止盈/止损/持有期 参数扫描：胜率、均值、波动、以及真实资金口径的年化与回撤。

用法:
  python scripts/research/scan_exit.py            # 单变量扫描
  python scripts/research/scan_exit.py --grid     # 组合扫描（慢）
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402


def sim(tp, sl, hold, o30, h30, l30, c30):
    """返回 (收益%, 持有天数, 出场方式) 三个数组；1=止盈 2=止损 3=到期。

    跳空越过阈值时按开盘价成交；同一天两者都触发时保守按止损算。
    """
    n = len(o30)
    ret = np.full(n, np.nan)
    day = np.zeros(n, int)
    way = np.zeros(n, int)
    done = np.zeros(n, bool)
    for k in range(min(hold, o30.shape[1])):
        co, ch, cl = o30[:, k], h30[:, k], l30[:, k]
        # 止损
        g_sl = np.isfinite(co) & (co <= sl)
        h_sl = np.isfinite(cl) & (cl <= sl)
        s = (~done) & (g_sl | h_sl)
        if s.any():
            ret[s] = np.where(g_sl[s], co[s], sl)
            day[s] = k + 1
            way[s] = 2
            done |= s
        # 止盈
        if np.isfinite(tp):
            g_tp = np.isfinite(co) & (co >= tp)
            h_tp = np.isfinite(ch) & (ch >= tp)
            t = (~done) & (g_tp | h_tp)
            if t.any():
                ret[t] = np.where(g_tp[t], co[t], tp)
                day[t] = k + 1
                way[t] = 1
                done |= t
    # 到期：第 hold 天收盘（数据不足的退回最后一个可用收盘）
    rest = ~done & np.isfinite(c30[:, hold - 1])
    if rest.any():
        ret[rest] = c30[rest, hold - 1]
        day[rest] = hold
        way[rest] = 3
    return ret, day, way


def stats(ret, day, way, label):
    v = ret[np.isfinite(ret)]
    if len(v) == 0:
        return None
    win = (v > 0).mean() * 100
    avg = v.mean()
    sd = v.std()
    sharpe = avg / sd * np.sqrt(252 / max(day[np.isfinite(ret)].mean(), 1)) if sd > 0 else 0
    tp_r = (way == 1).sum() / len(v) * 100
    sl_r = (way == 2).sum() / len(v) * 100
    return dict(方案=label, 笔数=len(v), 胜率=round(win, 1), 均值=round(avg, 3),
                中位=round(float(np.median(v)), 2), 标准差=round(sd, 2),
                盈亏比=round(avg / abs(v[v < 0].mean()) if (v < 0).any() else 0, 2),
                止盈占比=round(tp_r, 1), 止损占比=round(sl_r, 1),
                平均持有=round(float(day[np.isfinite(ret)].mean()), 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", action="store_true")
    a = ap.parse_args()

    d = mdirs("美股", create=True)
    z = np.load(os.path.join(d.output, "daily_paths.npz"))
    o30, h30, l30, c30 = z["o30"], z["h30"], z["l30"], z["c30"]
    print(f"路径 {len(o30)} 条")

    rows = []
    base = sim(8, -15, 30, o30, h30, l30, c30)
    rows.append(stats(*base, "当前 8%/-15%/30日"))

    print("\n== 只改止盈（止损 -15%，持 30 日）==")
    for tp in (3, 4, 5, 6, 8, 10, 12, 15, 20, np.inf):
        r, dd, w = sim(tp, -15, 30, o30, h30, l30, c30)
        s = stats(r, dd, w, f"止盈 {'不设' if not np.isfinite(tp) else f'{tp}%'}")
        if s:
            rows.append(s)
            print(f"  {s['方案']:<14} 胜率 {s['胜率']:5.1f}%  均值 {s['均值']:+6.3f}%  "
                  f"中位 {s['中位']:+6.2f}%  σ {s['标准差']:5.2f}  盈亏比 {s['盈亏比']:.2f}  "
                  f"止盈 {s['止盈占比']:4.1f}%  止损 {s['止损占比']:4.1f}%")

    print("\n== 只改止损（止盈 8%，持 30 日）==")
    for sl in (-5, -6, -8, -10, -12, -15, -20):
        r, dd, w = sim(8, sl, 30, o30, h30, l30, c30)
        s = stats(r, dd, w, f"止损 {sl}%")
        if s:
            rows.append(s)
            print(f"  {s['方案']:<14} 胜率 {s['胜率']:5.1f}%  均值 {s['均值']:+6.3f}%  "
                  f"σ {s['标准差']:5.2f}  盈亏比 {s['盈亏比']:.2f}  止损 {s['止损占比']:4.1f}%  "
                  f"持有 {s['平均持有']:.1f}")

    print("\n== 只改持有期（止盈 8%，止损 -15%）==")
    for hd in (5, 10, 15, 20, 25, 30):
        r, dd, w = sim(8, -15, hd, o30, h30, l30, c30)
        s = stats(r, dd, w, f"持 {hd} 日")
        if s:
            rows.append(s)
            print(f"  {s['方案']:<14} 胜率 {s['胜率']:5.1f}%  均值 {s['均值']:+6.3f}%  "
                  f"σ {s['标准差']:5.2f}  到期占比 {100-s['止盈占比']-s['止损占比']:4.1f}%")

    if a.grid:
        print("\n== 组合（止盈 × 止损，持 30 日）==")
        best = []
        for tp in (5, 6, 8, 10, 12):
            for sl in (-6, -8, -10, -12):
                r, dd, w = sim(tp, sl, 30, o30, h30, l30, c30)
                s = stats(r, dd, w, f"{tp}/{sl}")
                if s:
                    best.append(s)
        b = pd.DataFrame(best).sort_values("均值", ascending=False)
        print(b.head(10).to_string(index=False))

    pd.DataFrame(rows).to_csv(os.path.join(d.output, "research_出场扫描.csv"),
                              index=False, encoding="utf-8-sig")
    print(f"\n-> output/research_出场扫描.csv")


if __name__ == "__main__":
    main()
