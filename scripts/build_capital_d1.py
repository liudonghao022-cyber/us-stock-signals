# -*- coding: utf-8 -*-
"""D1 资金占用面板（每笔等额口径）· 与「每日精选」资金面板同口径。

原来用「1 股」口径，D1 没有价格上限，样本里有拆股前几百上千美元一股的票，
单笔占用被放大，月度盈亏会被极少数高价股主导（等权收益 +0.6%，1 股口径却 -2.6%）。
现在统一为每笔 $10,000，月度收益率 = 当月盈亏 / 月均在持本金。
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine  # noqa: E402

OUT = os.path.join(BASE, "output")
DD = os.path.join(BASE, "dashboard", "data")
UNIT = 10000.0          # 每笔等额本金


def main():
    sig = pd.read_csv(os.path.join(OUT, "D1_MA60回踩_信号.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    n = len(cal)

    add = np.zeros(n + 1); sub = np.zeros(n + 1)
    ev = np.zeros(n + 1); ev2 = np.zeros(n + 1)
    pnl, cnt_by_month = {}, {}
    used = 0
    for r in sig.itertuples():
        i0 = pos.get(r.entry_date)          # 建仓日
        if i0 is None or pd.isna(r.exit_day) or pd.isna(r.exit_ret):
            continue
        i1 = min(i0 + int(r.exit_day) - 1, n - 1)   # 第 exit_day 个交易日（建仓日 = 第 1 天）
        add[i0] += UNIT; sub[i1] += UNIT
        ev[i0] += 1; ev2[i1] += 1
        m = cal[i1][:7]
        pnl[m] = pnl.get(m, 0.0) + UNIT * float(r.exit_ret) / 100.0
        cnt_by_month[m] = cnt_by_month.get(m, 0) + 1
        used += 1

    cap = np.cumsum(add - sub)[:n]
    cnt = np.cumsum(ev - ev2)[:n]
    df = pd.DataFrame({"date": cal, "cap": cap, "cnt": cnt})
    df["ym"] = df["date"].str[:7]
    g = df.groupby("ym").agg(avg_cap=("cap", "mean"), avg_cnt=("cnt", "mean"), new_n=("cnt", "size"))
    g["pnl"] = [pnl.get(m, 0.0) for m in g.index]
    g["ret"] = np.where(g["avg_cap"] > 0, g["pnl"] / g["avg_cap"] * 100, np.nan)
    months = [{"月份": ym, "平均在持仓位数": round(float(r["avg_cnt"]), 1),
               "月均在持本金_1股": round(float(r["avg_cap"]), 0),
               "当月平仓笔数": int(cnt_by_month.get(ym, 0)),
               "当月盈亏_1股": round(float(r["pnl"]), 2),
               "月度收益率%": None if pd.isna(r["ret"]) else round(float(r["ret"]), 2)}
              for ym, r in g.iterrows()]
    total_pnl = sum(pnl.values())
    nm = len(months)
    valid_rows = [m for m in months if m["月度收益率%"] is not None]
    nv = len(valid_rows)
    avg_cap = float(np.mean([m["月均在持本金_1股"] for m in valid_rows])) if nv else 0.0
    avg_pnl = total_pnl / nv if nv else 0.0
    avg_ret = float(np.mean([m["月度收益率%"] for m in valid_rows])) if nv else 0.0
    valid = [m["月度收益率%"] for m in valid_rows]
    peak_i = int(np.argmax(cap))
    overall = {"n": used, "days": n, "months": nm, "all_months": nm,
               "sizing": f"每笔等额 ${UNIT:,.0f}", "unit": UNIT,
               "avg_month_capital_1": round(avg_cap, 0),
               "avg_month_new_1": 0,
               "avg_positions": round(float(g["avg_cnt"].mean()), 1),
               "avg_month_pnl_1": round(avg_pnl, 2), "avg_month_ret": round(avg_ret, 2),
               "annual_ret": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "simple_annual": round(avg_ret * 12, 2),
               "annual_irr": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "peak_capital_1": round(float(cap[peak_i]), 0), "peak_date": cal[peak_i],
               "win_months": int(sum(1 for v in valid if v > 0)), "valid_months": len(valid)}
    with io.open(os.path.join(DD, "capital_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__CAPITAL_D1=")
        json.dump({"months": months, "overall": overall}, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("overall:", {k: overall[k] for k in ("n", "avg_month_capital_1", "avg_positions",
                                              "avg_month_pnl_1", "avg_month_ret", "peak_capital_1", "peak_date")})
    print("total pnl", round(total_pnl, 0), "avg cap", round(avg_cap, 0))


if __name__ == "__main__":
    main()
