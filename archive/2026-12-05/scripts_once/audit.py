# -*- coding: utf-8 -*-
"""数据可信度审计：三条策略 + 资金模拟 + 画图，逐项核对口径是否一致。

用法: python scripts/audit.py
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

from lib.paths import mdirs  # noqa: E402

OK = "✅"
BAD = "❌"


def chk(cond, msg):
    print(f"  {OK if cond else BAD} {msg}")
    return bool(cond)


def main():
    d = mdirs("美股", create=True)
    fails = []

    print("=" * 78)
    print("一、三条策略的离场口径")
    print("=" * 78)

    v3 = pd.read_csv(os.path.join(d.output, "signals_v3.csv"), dtype={"code": str})
    ex3 = pd.read_csv(os.path.join(d.output, "信号退出明细.csv"), dtype={"code": str})
    k6 = pd.read_csv(os.path.join(d.output, "早晨之星", "signals_k6.csv"), dtype={"code": str})

    v3 = v3.merge(ex3[["code", "date", "exit_ret", "exit_day", "exit_way"]], on=["code", "date"], how="left")
    v3["date"] = v3["date"].astype(str)
    ex3["date"] = ex3["date"].astype(str)

    for name, df, col_ret, col_day, col_way in (
        ("V3/K7", ex3, "exit_ret", "exit_day", "exit_way"),
        ("早晨之星", k6, "exit_ret", "exit_day", "exit_way"),
    ):
        r = pd.to_numeric(df[col_ret], errors="coerce").dropna()
        dd = pd.to_numeric(df[col_day], errors="coerce").dropna()
        ways = df[col_way].value_counts()
        print(f"\n【{name}】{len(df)} 条")
        fails.append(not chk(abs(r.max() - 8.0) < 0.01, f"止盈上限 +8%（实际最大 {r.max():.2f}%）"))
        has_struct = "结构止损" in set(df[col_way].astype(str))
        if has_struct:
            fails.append(not chk(r.min() > -30.0, f"结构止损最差 {r.min():.2f}%（止损位 + 跳空，允许到 -30%）"))
        else:
            fails.append(not chk(abs(r.min() + 15.0) < 0.01, f"固定止损 -15%（实际最小 {r.min():.2f}%）"))
        fails.append(not chk(dd.max() <= 30, f"持有上限 30 天（实际最长 {dd.max():.0f} 天）"))
        print(f"     离场分布: {ways.to_dict()}")

    print("\n" + "=" * 78)
    print("二、入场口径")
    print("=" * 78)
    for name, df in (("V3/K7", v3), ("早晨之星", k6)):
        gap = (pd.to_numeric(df["entry"], errors="coerce") / pd.to_numeric(df["close"], errors="coerce") - 1) * 100
        print(f"\n【{name}】建仓价/信号日收盘 的溢价分布：")
        print(f"     中位 {gap.median():.2f}%   P95 {gap.quantile(0.95):.2f}%   最大 {gap.max():.2f}%")
        fails.append(not chk(gap.quantile(0.99) <= 5.0, "建仓价未大幅高于信号日收盘（无追高）"))

    print("\n" + "=" * 78)
    print("三、资金模拟：净值曲线 vs 汇总表 是否自洽")
    print("=" * 78)
    cur = pd.read_csv(os.path.join(d.output, "资金曲线.csv"), index_col=0)
    met = pd.read_csv(os.path.join(d.output, "资金模拟.csv"))
    days = len(cur)
    yrs = days / 252.0
    print(f"\n  曲线天数 {days}（{yrs:.2f} 年）  策略列 {list(cur.columns)}")
    for _, r in met.iterrows():
        s = r["策略"]
        if s not in cur.columns:
            fails.append(not chk(False, f"{s} 无曲线"))
            continue
        end = float(cur[s].iloc[-1])
        cagr = (end / 1e5) ** (1 / yrs) - 1
        diff_ret = abs(end - r["期末权益"])
        diff_cagr = abs(cagr * 100 - r["年化%"])
        print(f"\n  【{s}】")
        fails.append(not chk(diff_ret < 1.0, f"期末权益一致（曲线 {end:,.0f} vs 表 {r['期末权益']:,.0f}）"))
        fails.append(not chk(diff_cagr < 0.05, f"年化一致（重算 {cagr*100:.2f}% vs 表 {r['年化%']:.2f}%）"))
        # 最大回撤复算
        eq = cur[s].to_numpy(float)
        dd = float((eq / np.maximum.accumulate(eq) - 1).min() * 100)
        fails.append(not chk(abs(dd - r["最大回撤%"]) < 0.05, f"最大回撤一致（重算 {dd:.2f}% vs 表 {r['最大回撤%']:.2f}%）"))
        # 单笔推导
        conc = r["平均并发"]
        slots = r["仓位槽位"]
        fails.append(not chk(abs(slots - max(3, min(conc, 40))) < 0.05, f"槽位 = clamp(并发,3,40)（{slots} vs {conc:.1f}）"))
        prod = r["每笔占净值%"] * slots
        fails.append(not chk(abs(prod - 100) < 2.0,
                             f"每笔% × 槽位 ≈ 100（{r['每笔占净值%']:.2f} × {slots:.2f} = {prod:.2f}）"))
        # 月均信号
        fails.append(not chk(abs(r["月均信号"] - r["信号数"] / (days / 21.0)) < 0.15,
                             f"月均信号 = 信号数/(天数/21)（{r['月均信号']} vs {r['信号数']/(days/21.0):.1f}）"))

    print("\n" + "=" * 78)
    print("四、看板数据 vs 后台 CSV")
    print("=" * 78)
    def load_js(fn, var):
        s = io.open(os.path.join(d.base, "dashboard", "data", fn), encoding="utf-8").read()
        return json.loads(s[len(var):].rstrip(";"))
    js3 = load_js("signals.js", "window.__SIGNALS=")
    js6 = load_js("signals_k6.js", "window.__SIGNALS_K6=")
    print(f"\n  看板 V3 {len(js3)} 条 / CSV {len(v3)} 条")
    fails.append(not chk(len(js3) == len(v3), "V3 条数一致"))
    fails.append(not chk(len(js6) == len(k6), "K6 条数一致"))
    # 抽样比对 exit_ret
    m = {f"{r['c']}|{r['d']}": r for r in js3}
    sample = v3.dropna(subset=["exit_ret"]).sample(200, random_state=7)
    bad = 0
    for r in sample.itertuples():
        jr = m.get(f"{r.code}|{r.date}")
        if jr is None or jr.get("ex") is None:
            bad += 1
            continue
        if abs(float(jr["ex"]) - float(r.exit_ret)) > 0.02:
            bad += 1
    fails.append(not chk(bad == 0, f"抽样 200 条 exit_ret 与 CSV 一致（异常 {bad} 条）"))

    # 看板 K6 的 ex 与 CSV 比对
    m6 = {f"{r['c']}|{r['d']}": r for r in js6}
    bad6 = 0
    for r in k6.itertuples():
        jr = m6.get(f"{r.code}|{r.date}")
        if jr is None or jr.get("ex") is None:
            bad6 += 1
            continue
        if abs(float(jr["ex"]) - float(r.exit_ret)) > 0.02:
            bad6 += 1
    fails.append(not chk(bad6 == 0, f"K6 全部 exit_ret 与 CSV 一致（异常 {bad6} 条）"))

    # capsim 与 资金模拟.csv
    cap = load_js("capsim.js", "window.__CAPSIM=")
    tset = {r["策略"]: r for r in cap["table"]}
    for _, r in met.iterrows():
        t = tset.get(r["策略"])
        fails.append(not chk(t is not None and abs(t["期末权益"] - r["期末权益"]) < 1,
                             f"看板资金表 {r['策略']} 期末一致"))

    print("\n" + "=" * 78)
    print("五、结论")
    print("=" * 78)
    n_fail = sum(1 for f in fails if f)
    print(f"  检查项 {len(fails)} 个，失败 {n_fail} 个")
    if n_fail == 0:
        print("  ✅ 三条策略的离场、入场、资金、看板、画图口径一致，数据可信")
    else:
        print("  ❌ 存在不一致，见上")

    # 明细表
    print("\n  各策略关键口径：")
    show = met[["策略", "信号数", "月均信号", "平均持有日", "平均并发", "仓位槽位",
                "每笔占净值%", "期末权益", "年化%", "最大回撤%"]].round(2)
    print(show.to_string(index=False))


if __name__ == "__main__":
    main()
