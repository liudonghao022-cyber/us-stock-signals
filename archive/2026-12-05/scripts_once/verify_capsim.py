# -*- coding: utf-8 -*-
"""资金模拟复核：成本敏感性 + 旧口径（991%）溯源。

回答两个问题：
  1) 现在表里的 97.3% 是怎么来的 —— 同一撮合，只改成本档；
  2) 旧截图的 991% 是哪来的 —— 每日精选里混了 1,688 条弱市反弹 + 零成本。

用法: python scripts\\verify_capsim.py
"""
import importlib.util
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

spec = importlib.util.spec_from_file_location("cp", os.path.join(BASE, "scripts", "capital_plan.py"))
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)
cs = cp.cs
from lib.paths import mdirs  # noqa: E402

INIT = 100000.0
FEES = [0.0, 0.0005, 0.001, 0.002, 0.003, 0.005]


def slots_for(df, cal, lo=3, hi=40):
    months = len(cal) / 21.0
    conc = max(1.0, (len(df) / months) * float(df["exit_day"].mean()) / 21.0)
    return round(max(lo, min(conc, hi)), 2)


def run(df, cal, fee, slots):
    pct = 1.0 / slots
    m, eq, used = cs.simulate2(df, cal, INIT, 0.0, pct, fee)
    return m, eq


def main():
    d = mdirs("美股", create=True)
    cal = cs.load_calendar(d)

    daily = cp.load_daily(d)
    reb = cp.load_rebound(d)
    mixed = pd.concat([daily, reb], ignore_index=True).sort_values(
        ["entry_date", "code"]).reset_index(drop=True)
    v3 = cs.load_strategy(d, "V3")

    print(f"每日精选（已拆出反弹）{len(daily)} 条 / 弱市反弹 {len(reb)} 条 / 混合 {len(mixed)} 条")
    print(f"V3 全量 {len(v3)} 条\n")

    for name, df in (("每日精选", daily), ("每日精选+反弹(旧口径)", mixed), ("V3", v3)):
        sl = slots_for(df, cal)
        print(f"=== {name}　槽位 {sl}（每笔 {100/sl:.2f}% 净值）===")
        print(f"{'双边成本':>9}{'笔数':>7}{'跳过':>7}{'期末权益':>13}{'总收益':>10}{'年化':>8}{'回撤':>8}{'累计成本':>12}")
        for f in FEES:
            m, _ = run(df, cal, f, sl)
            print(f"{f*100:>8.2f}%{m['笔数']:>7}{m['跳过']:>7}{m['期末权益']:>13,.0f}"
                  f"{m['总收益率%']:>9.1f}%{m['年化%']:>7.2f}%{m['最大回撤%']:>7.1f}%{m['累计成本']:>12,.0f}")
        print()


if __name__ == "__main__":
    main()
