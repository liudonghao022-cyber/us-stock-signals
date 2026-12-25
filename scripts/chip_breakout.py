# -*- coding: utf-8 -*-
"""筹码分布研究（第 3 步）：全市场「筹码密集突破」候选扫描回测。

思路：筹码理论最典型的用法是「筹码单峰密集 → 放量突破密集区上沿 → 主升」。
这里不预设结论，先把全市场的「接近 60 日新高 + 放量 + 阳线」候选全部扫出来
（基础池与全系统一致：raw≥5 / adv20≥2e7 / bar_no≥120 / 非排除项），
再对每个候选日算筹码指标，看哪些筹码条件有区分度。

入场：次日开盘，高开≥1% 放弃（与弱市反弹/扫荡一致）
出场：+8% 止盈 / −15% 止损 / 30 个交易日，同日双触按止损，到期按收盘
成本：0.3% 双边
输出：output/筹码分布_突破扫描.csv

用法：python scripts/chip_breakout.py
"""
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import engine, profiles  # noqa: E402
from lib.chip_dist import chip_profile  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

MIN_VR = 1.2          # 量比门槛（V / VMA5）
NEAR_HIGH = 0.97      # 收盘 ≥ 前 60 日最高收盘 * 0.97
MAX_GAP = 0.01        # 次日高开 ≥1% 放弃
TP_PCT = 8.0
SL_PCT = 15.0
HOLD = 30
COST = 0.3


def main():
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"].astype(str), univ["name"].fillna("")))
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    print(f"筹码突破扫描 · {len(syms)} 只…", flush=True)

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
        if len(dd) < 160:
            continue
        C, O, H, L, V = (dd[c].to_numpy(float) for c in ("C", "O", "H", "L", "V"))
        raw = dd["raw"].to_numpy(float)
        adv20 = dd["adv20"].to_numpy(float)
        bar_no = dd["bar_no"].to_numpy()
        exc = dd["excluded"].fillna(False).to_numpy(bool)
        vr = (dd["V"] / dd["VMA5"].replace(0, np.nan)).to_numpy(float)
        pct = dd["pct"].to_numpy(float)
        prior_high = dd["C"].rolling(60).max().shift(1).to_numpy(float)
        dta = dd["date"].astype(str).to_numpy()
        n = len(C)

        ok = ((raw >= 5) & (adv20 >= 2e7) & (bar_no >= 120) & (~exc)
              & (C > O) & (vr >= MIN_VR)
              & (C >= prior_high * NEAR_HIGH))
        idx = np.flatnonzero(np.nan_to_num(ok, nan=False))
        for i in idx:
            j = i + 1
            if j >= n:
                continue
            entry = O[j]
            if entry <= 0 or O[j] / C[i] - 1 >= MAX_GAP:
                continue
            cp = chip_profile(H, L, C, V, i)
            if cp is None:
                continue
            # 出场：+8% / -15% / 30 日，止损优先
            tp = entry * (1 + TP_PCT / 100)
            sl = entry * (1 - SL_PCT / 100)
            exit_ret = exit_day = exit_way = None
            exit_date = ""
            for m in range(j, min(j + HOLD, n)):
                if L[m] <= sl:
                    px = O[m] if O[m] <= sl else sl
                    exit_ret = (px / entry - 1) * 100
                    exit_day, exit_way, exit_date = m - j + 1, "止损", dta[m]
                    break
                if H[m] >= tp:
                    px = O[m] if O[m] >= tp else tp
                    exit_ret = (px / entry - 1) * 100
                    exit_day, exit_way, exit_date = m - j + 1, "止盈", dta[m]
                    break
            if exit_ret is None:
                if j + HOLD - 1 >= n:
                    exit_ret = (C[-1] / entry - 1) * 100
                    exit_day, exit_way, exit_date = n - j, "持有中", dta[-1]
                else:
                    m = j + HOLD - 1
                    exit_ret = (C[m] / entry - 1) * 100
                    exit_day, exit_way, exit_date = HOLD, "到期", dta[m]
            row = dict(code=sym, name=names.get(sym, ""), date=dta[i], entry_date=dta[j],
                       close=round(float(C[i]), 4), entry=round(float(entry), 4),
                       pct=round(float(pct[i] * 100), 2), vr=round(float(vr[i]), 2),
                       exit_date=exit_date, exit_day=exit_day, exit_way=exit_way,
                       exit_ret=round(float(exit_ret), 3), net_ret=round(float(exit_ret - COST), 3))
            row.update(cp)
            rows.append(row)
        if k % 300 == 0:
            print(f"  {k}/{len(syms)} 候选 {len(rows)} {time.time() - t0:.0f}s", flush=True)

    r = pd.DataFrame(rows)
    if r.empty:
        print("无候选")
        return
    r = r.sort_values(["date", "code"]).reset_index(drop=True)
    out = os.path.join(d.output, "筹码分布_突破扫描.csv")
    r.to_csv(out, index=False, encoding="utf-8-sig")
    done = r[r["exit_way"] != "持有中"]
    print(f"\n筹码突破候选 {len(r)} 条，覆盖 {r['date'].nunique()} 天  {r['date'].min()}~{r['date'].max()}")
    print(f"  基准：净胜率 {(done['net_ret']>0).mean()*100:.2f}%  净均值 {done['net_ret'].mean():+.3f}%  "
          f"中位 {done['net_ret'].median():+.2f}%")
    print(f"-> {out}  耗时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
