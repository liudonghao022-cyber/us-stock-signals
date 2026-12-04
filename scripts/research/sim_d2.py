# -*- coding: utf-8 -*-
"""D2 信号的资金模拟（简化口径：只在开/平仓日结算，不做逐日盯市）

用途：和「每日精选」的 11.47% / -31.7% 做同量级对比。
口径：本金 10 万，每笔 = 上一结算日净值 × pct，现金不足跳过，同一天先平后开。
注意：不做逐日盯市，回撤会偏小；真实回撤看 build_daily_model_dashboard 的口径。
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

INIT = 100000.0


def run(df, pct, label, fee=0.0):
    df = df[df["exit_ret"].notna() & (df["exit_way"] != "持有中")].copy()
    ev = []
    for r in df.itertuples():
        ev.append((str(r.entry_date), 1, 0.0, r.code + str(r.date)))          # 开仓
        ev.append((str(r.exit_date), 0, (r.exit_ret - fee) / 100.0,
                   r.code + str(r.date)))                                     # 平仓（扣成本）
    ev.sort(key=lambda x: (x[0], x[1]))          # 同一天：先平仓(0)再开仓(1)

    cash, eq, opens = INIT, INIT, {}
    realized = 0.0
    peak, mdd = INIT, 0.0
    n_take = n_skip = 0
    for d, kind, ret, key in ev:
        if kind == 0:
            if key in opens:
                c = opens.pop(key)
                cash += c * (1 + ret)
                realized += c * ret
        else:
            budget = eq * pct
            if cash < budget:
                n_skip += 1
                continue
            cash -= budget
            opens[key] = budget
            n_take += 1
        eq = INIT + realized
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    days = (pd.to_datetime(df["exit_date"].max()) - pd.to_datetime(df["entry_date"].min())).days
    cagr = (eq / INIT) ** (365.25 / days) - 1 if eq > 0 and days > 0 else -1
    print(f"{label:16s} pct={pct*100:4.1f}%  成交 {n_take:5d} 跳过 {n_skip:5d} "
          f"({n_skip/max(n_take+n_skip,1)*100:4.1f}%)  期末 ${eq:,.0f}  "
          f"年化 {cagr*100:5.2f}%  回撤 {mdd*100:6.2f}%")
    return cagr, mdd


def main():
    d = mdirs("美股", create=True)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0] if args else "D2_MA60缠绕_信号.csv"
    fee = 0.0
    for a in sys.argv[1:]:
        if a.startswith("--fee="):
            fee = float(a.split("=", 1)[1])
    d2 = pd.read_csv(os.path.join(d.output, name), dtype={"code": str})
    print(f"{name}: {len(d2)} 条，{d2['date'].nunique()} 天，"
          f"日均 {len(d2)/d2['date'].nunique():.1f} 条，"
          f"同时在手 ≈ {len(d2)/d2['date'].nunique()*d2['exit_day'].mean():.0f} 笔"
          + (f"，成本 {fee}%" if fee else ""))
    for pct in (0.01, 0.02, 0.03):
        run(d2, pct, name.replace("D2_MA60缠绕_信号", "D2").replace(".csv", ""), fee)


if __name__ == "__main__":
    main()
