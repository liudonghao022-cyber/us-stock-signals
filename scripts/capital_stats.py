# -*- coding: utf-8 -*-
"""资金占用统计：平均每月要压多少钱。

口径：
- 每条信号按「清仓标准」的实际持有天数（止盈/止损/到期）占用资金
- 占用金额 = 每笔固定 10,000 美元（等额口径）
  早先用「1 股 × 建仓价」，高价股（MKL 985、FCNCA 898）权重被放大，
  与等权收益差 0.2~0.3 个百分点；现在与「每日精选 / D1」资金面板统一为等额。
- 逐日统计「当日在持仓位的成本合计」，再按月求平均

用法: python scripts/capital_stats.py
输出: output/资金占用_日度.csv、output/资金占用_月度.csv、dashboard/data/capital.js
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib.paths import mdirs  # noqa: E402

UNIT = 10000.0          # 每笔等额本金


def main():
    d = mdirs("美股", create=True)
    sig = pd.read_csv(os.path.join(d.output, "signals_v3.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    sig["entry"] = pd.to_numeric(sig["entry"], errors="coerce")

    ex = pd.read_csv(os.path.join(d.output, "信号退出明细.csv"), dtype={"code": str})
    ex["date"] = ex["date"].astype(str)
    df = sig.merge(ex[["code", "date", "exit_day", "exit_way", "exit_ret"]],
                   on=["code", "date"], how="left")
    df = df[df["exit_day"].notna() & df["entry"].notna()].copy()
    df["exit_day"] = df["exit_day"].astype(int)

    # 交易日历：用信号里出现过的所有建仓日 + 前后，保证连续
    cal = pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"), dtype={"date": str})
    cal = sorted(cal[cal["horizon"] == 1]["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    n = len(cal)

    diff = np.zeros(n + 1)
    diff_cnt = np.zeros(n + 1)
    entry_amt = pd.Series(0.0, index=cal)      # 当日新开仓金额（每笔等额）
    pnl = pd.Series(0.0, index=cal)            # 当日平仓的盈亏（每笔等额口径）
    cnt_close = pd.Series(0, index=cal)        # 当日平仓笔数
    rows = 0
    for r in df.itertuples():
        i = pos.get(r.entry_date)
        if i is None:
            continue
        hold = max(1, int(r.exit_day))
        j = min(i + hold, n)
        diff[i] += UNIT
        diff[j] -= UNIT
        diff_cnt[i] += 1
        diff_cnt[j] -= 1
        entry_amt.iloc[i] += UNIT
        # 平仓日归属盈亏：建仓日起第 hold 个交易日收盘卖出 → 索引 i+hold-1
        exit_i = min(i + hold - 1, n - 1)
        pnl.iloc[exit_i] += UNIT * float(r.exit_ret) / 100
        cnt_close.iloc[exit_i] += 1
        rows += 1
    daily = np.cumsum(diff)[:n]
    daily_cnt = np.cumsum(diff_cnt)[:n]

    dd = pd.DataFrame({"date": cal, "在持仓位数": daily_cnt.astype(int),
                       "占用本金_1股": np.round(daily, 2),
                       "当日新开仓额_1股": np.round(entry_amt.values, 2),
                       "当日平仓盈亏_1股": np.round(pnl.values, 2),
                       "当日平仓笔数": cnt_close.values.astype(int)})
    dd["月份"] = dd["date"].str[:7]
    dd.to_csv(os.path.join(d.output, "资金占用_日度.csv"), index=False, encoding="utf-8-sig")

    m = dd.groupby("月份").agg(
        交易日数=("date", "size"),
        平均在持仓位数=("在持仓位数", "mean"),
        最大在持仓位数=("在持仓位数", "max"),
        月均在持本金_1股=("占用本金_1股", "mean"),
        月内峰值占用_1股=("占用本金_1股", "max"),
        当月新开仓额_1股=("当日新开仓额_1股", "sum"),
        当月平仓笔数=("当日平仓笔数", "sum"),
        当月盈亏_1股=("当日平仓盈亏_1股", "sum"),
    ).round(2).reset_index()
    # 月度收益率：本金太小的月份（账户基本空仓）不计算，避免除零放大
    m["月度收益率%"] = np.where(
        m["月均在持本金_1股"] >= 100,
        (m["当月盈亏_1股"] / m["月均在持本金_1股"].replace(0, np.nan) * 100).round(3),
        np.nan)
    m.to_csv(os.path.join(d.output, "资金占用_月度.csv"), index=False, encoding="utf-8-sig")

    tot_pnl = float(m["当月盈亏_1股"].sum())
    valid = m[m["月度收益率%"].notna()]
    # 月均口径只在「有持仓的月份」上平均：用全部自然月（含空仓月）会把月均摊薄 20%+
    avg_cap = float(valid["月均在持本金_1股"].mean())
    avg_ret = float(tot_pnl / len(valid) / avg_cap * 100) if len(valid) and avg_cap else 0.0
    win_m = int((valid["月度收益率%"] > 0).sum())
    print(f"信号 {rows} 条，交易日 {n} 天，月份 {len(m)} 个（有效 {len(valid)}）")
    print(f"全期月均在持本金（1 股口径）: {avg_cap:,.0f} 美元")
    print(f"全期月均持仓只数: {m['平均在持仓位数'].mean():.2f} 只")
    print(f"峰值占用: {dd['占用本金_1股'].max():,.0f} 美元（{dd.loc[dd['占用本金_1股'].idxmax(),'date']}）")
    print(f"月均新开仓额: {m['当月新开仓额_1股'].mean():,.0f} 美元")
    print(f"\n合计盈亏（1 股口径）: {tot_pnl:,.0f} 美元")
    print(f"月均盈亏: {tot_pnl/len(m):,.1f} 美元")
    print(f"月均收益率（总盈亏÷月数÷平均本金）: {avg_ret:.3f}%   年化约 {((1+avg_ret/100)**12-1)*100:.2f}%")
    print(f"月度收益率中位: {valid['月度收益率%'].median():.3f}%   盈利月 {win_m}/{len(valid)}（{win_m/len(valid)*100:.1f}%）")
    print(f"最好月: {valid['月度收益率%'].max():.2f}%   最差月: {valid['月度收益率%'].min():.2f}%")
    print("\n最近 12 个月:")
    print(m.tail(12)[["月份", "平均在持仓位数", "月均在持本金_1股", "当月平仓笔数",
                      "当月盈亏_1股", "月度收益率%"]].to_string(index=False))

    # 给看板的数据
    # 严格 IRR：按每笔建仓/平仓的现金流折现
    flow = np.zeros(n)
    for r in df.itertuples():
        i = pos.get(r.entry_date)
        if i is None:
            continue
        j = min(i + max(1, int(r.exit_day)), n - 1)
        p = float(r.entry)
        flow[i] -= p
        flow[j] += p * (1 + float(r.exit_ret) / 100)
    tt = np.arange(n) / 252.0

    def npv(rate):
        return float(np.sum(flow / np.power(1 + rate, tt)))

    lo, hi = -0.95, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    irr = (lo + hi) / 2

    js = {
        "months": m.to_dict(orient="records"),
        "overall": {
            "n": int(rows),
            "days": int(n),
            "months": int(len(valid)),
            "all_months": int(len(m)),
            "sizing": f"每笔等额 ${UNIT:,.0f}",
            "unit": UNIT,
            "avg_month_capital_1": round(avg_cap, 2),
            "avg_month_new_1": round(float(m["当月新开仓额_1股"].mean()), 2),
            "avg_positions": round(float(m["平均在持仓位数"].mean()), 2),
            "peak_capital_1": round(float(dd["占用本金_1股"].max()), 2),
            "peak_date": str(dd.loc[dd["占用本金_1股"].idxmax(), "date"]),
            "total_pnl_1": round(tot_pnl, 2),
            "avg_month_pnl_1": round(tot_pnl / max(len(valid), 1), 2),
            "avg_month_ret": round(avg_ret, 3),
            "simple_annual": round(avg_ret * 12, 2),
            "median_month_ret": round(float(valid["月度收益率%"].median()), 3),
            "win_months": win_m,
            "valid_months": int(len(valid)),
            "best_month_ret": round(float(valid["月度收益率%"].max()), 2),
            "worst_month_ret": round(float(valid["月度收益率%"].min()), 2),
            "annual_ret": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
            "annual_irr": round(irr * 100, 2),
            "years": round(n / 252.0, 2),
        },
    }
    import json
    with open(os.path.join(d.base, "dashboard", "data", "capital.js"), "w", encoding="utf-8") as f:
        f.write("window.__CAPITAL=")
        json.dump(js, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("\n-> dashboard/data/capital.js")


if __name__ == "__main__":
    main()
