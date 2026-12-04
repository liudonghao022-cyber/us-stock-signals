# -*- coding: utf-8 -*-
"""把 A 股的 D1「MA60 突破回踩」策略搬到美股，跑一遍完整信号 + 清仓回测。

D1 规则（照 A 股 说明/四策略说明.md）：
  ① 过去 30 个交易日内出现过 C 上穿 MA60
  ② 上穿后收盘从未跌破 MA60 × 0.97
  ③ 当日首次回踩：L ≤ MA60×1.02 且 C ≥ MA60×0.99
  ④ 缩量：当日量比 ∈ [0.5, 1.5]，且上穿以来至少有一天 VR < 0.8
  ⑤ 形态：阳线 或 下影 ≥ 1.5×实体 或 K1 或 K2（任一）
  ⑥ 位置：C ≥ 120 日最高 × 0.80
  ⑦ 干净：E1~E5 不命中、60 日涨幅 ≤ 40%、非一字、非停牌、上市 ≥ 252 根
  ⑧ 2+3 区间：C > MA60 > MA120
  ⑨ 换手率 ≤ 5% —— 美股没有流通市值数据，跳过（A 股专属）

入场：次日开盘；高开 ≥ 3% 放弃。清仓：+8% 止盈 / −15% 止损 / 30 日。

用法: python scripts/run_d1_ma60.py
输出: output/D1_MA60回踩_信号.csv、output/D1_MA60回踩_汇总.csv
"""
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine, profiles  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

WINDOW = 30
BAND_LO, BAND_HI = 0.99, 1.02
BREAK_TOL = 0.97
VR_LO, VR_HI = 0.5, 1.5
COOL = 10


def d1_mask(d):
    C, O, H, L = d["C"], d["O"], d["H"], d["L"]
    ma60 = d["MA60"]
    ma120 = C.rolling(120).mean()
    vr = d["vr"]
    cross = (C > ma60) & (C.shift(1) <= ma60.shift(1))
    cid = cross.cumsum()
    g = cid
    ratio = C / ma60 - 1
    never_break = ratio.groupby(g).cummin() > (BREAK_TOL - 1)
    low_vol = (vr < 0.8)
    had_low_vol = low_vol.astype(int).groupby(g).cummax().astype(bool)
    touch = (L <= ma60 * BAND_HI) & (C >= ma60 * BAND_LO)
    touch_n = touch.astype(int).groupby(g).cumsum()
    days_since = cid.groupby(cid).cumcount()
    body = (C - O).abs()
    lower = np.minimum(O, C) - L
    pattern = (C > O) | (lower >= 1.5 * body) | d["K1"].fillna(False) | d["K2"].fillna(False)
    hi120 = H.rolling(120).max()
    pos = C >= hi120 * 0.80
    clean = (~d["excluded"].fillna(False)) & (d["gain60"] <= 0.40) & (d["bar_no"] >= 252) \
        & (~d["yizi"].fillna(False)) & (~d["halt"].fillna(False))
    return (
        (cid > 0) & (days_since <= WINDOW) & never_break
        & touch & (touch_n == 1) & (vr >= VR_LO) & (vr <= VR_HI) & had_low_vol
        & pattern.fillna(False) & pos.fillna(False)
        & (C > ma60) & (ma60 > ma120) & clean
    )


def simulate(O, H, L, C, i, entry_i, stop_ret=-15.0, tp=1.08, maxd=30):
    entry = O[entry_i]
    for j in range(entry_i, min(entry_i + maxd, len(C))):
        if L[j] <= entry * (1 + stop_ret / 100):
            px = O[j] if O[j] < entry * (1 + stop_ret / 100) else entry * (1 + stop_ret / 100)
            return px / entry - 1, j - entry_i + 1, "止损"
        if H[j] >= entry * tp:
            px = O[j] if O[j] > entry * tp else entry * tp
            return px / entry - 1, j - entry_i + 1, "止盈"
    j = min(entry_i + maxd - 1, len(C) - 1)
    return C[j] / entry - 1, j - entry_i + 1, "到期"


def main():
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    print(f"股票 {len(syms)}，开始跑 D1 …", flush=True)

    rows = []
    t0 = time.time()
    for k, sym in enumerate(syms, 1):
        df = engine.load_bars(d.bars, sym)
        if df is None:
            continue
        try:
            dd = build(df, p)
        except Exception:  # noqa: BLE001
            continue
        if len(dd) < 260:
            continue
        m = d1_mask(dd)
        # 不加任何 V3 准入条件：D1 是独立策略，只用它自己的 ⑦「干净」条款
        idx = np.flatnonzero(np.asarray(m.fillna(False), dtype=bool))
        if len(idx) == 0:
            continue
        O = dd["O"].to_numpy(float); H = dd["H"].to_numpy(float)
        L = dd["L"].to_numpy(float); C = dd["C"].to_numpy(float)
        V = dd["V"].to_numpy(float)
        last = -10 ** 9
        for i in idx:
            if i - last < COOL:
                continue
            j = i + 1
            if j >= len(C) or V[j] <= 0:
                continue
            if O[j] / C[i] - 1 >= p.gap_skip:
                continue
            ret, days, how = simulate(O, H, L, C, i, j)
            rows.append({"code": sym, "date": dd["date"].iloc[i], "entry_date": dd["date"].iloc[j],
                         "entry": O[j], "close": C[i], "r30": (C[min(j + 29, len(C) - 1)] / O[j] - 1) * 100,
                         "exit_ret": ret * 100, "exit_day": days, "exit_way": how})
            last = i
        if k % 1000 == 0:
            print(f"  {k}/{len(syms)} 信号 {len(rows)} {time.time()-t0:.0f}s", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(d.output, "D1_MA60回踩_信号.csv"), index=False, encoding="utf-8-sig")
    e = out["exit_ret"]
    r30 = out["r30"].dropna()
    summ = pd.DataFrame([{
        "策略": "D1 MA60回踩（美股）", "信号数": len(out), "覆盖股票": out["code"].nunique(),
        "区间": f"{out['date'].min()} ~ {out['date'].max()}",
        "清仓胜率%": round((e > 0).mean() * 100, 2),
        "清仓均值%": round(e.mean(), 3), "清仓中位%": round(e.median(), 2),
        "30日胜率%": round((r30 > 0).mean() * 100, 2), "30日均值%": round(r30.mean(), 3),
        "平均持有日": round(out["exit_day"].mean(), 1),
        "止盈%": round((out["exit_way"] == "止盈").mean() * 100, 1),
        "止损%": round((out["exit_way"] == "止损").mean() * 100, 1),
        "到期%": round((out["exit_way"] == "到期").mean() * 100, 1),
    }])
    summ.to_csv(os.path.join(d.output, "D1_MA60回踩_汇总.csv"), index=False, encoding="utf-8-sig")
    print(summ.T.to_string())
    print(f"用时 {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
