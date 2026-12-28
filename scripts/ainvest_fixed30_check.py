# -*- coding: utf-8 -*-
"""用本地行情复算 AInvest 八策略信号的「固定持有 30 交易日」胜率，并校验接口口径下的收益。

背景：接口 us-signals 的 returnPct 是规则出场（+8% 止盈 / -15% 止损 / 30 日到期）。
如果完全不加止盈止损、纯买入持有 30 个交易日（30 天到期收盘卖），胜率是多少？
本脚本对 status=SELECTED 且本地有行情的信号做复算。

用法: python scripts/ainvest_fixed30_check.py
"""
import os
import time

import numpy as np
import pandas as pd

BARS = "data/bars"


def main():
    df = pd.read_csv("output/ainvest_us_signals.csv")
    s = df[df.status == "SELECTED"].copy()
    s["tick"] = s.symbol.str.split(":").str[-1]
    s = s[s.tick.map(lambda t: os.path.exists(f"{BARS}/{t}.csv.gz"))]
    print("matched signals", len(s), flush=True)

    out = []
    t0 = time.time()
    for tick, g in s.groupby("tick"):
        try:
            b = pd.read_csv(f"{BARS}/{tick}.csv.gz", usecols=["date", "open", "high", "low", "close", "adjclose"])
        except Exception:
            continue
        b = b.dropna(subset=["date", "adjclose"]).reset_index(drop=True)
        if len(b) < 31:
            continue
        f = (b.adjclose / b.close).replace([np.inf, -np.inf], np.nan).fillna(1.0)
        O = (b.open * f).values
        H = (b.high * f).values
        L = (b.low * f).values
        C = b.adjclose.values
        dts = b.date.astype(str).tolist()
        pos = {d: i for i, d in enumerate(dts)}
        n = len(C)
        for r in g.itertuples():
            i = pos.get(str(r.entryDate))
            if i is None or i + 29 >= n:
                continue
            entry = O[i]
            if not np.isfinite(entry) or entry <= 0:
                continue
            ret30 = (C[i + 29] / entry - 1) * 100
            # 规则模拟（+8/-15/30 或该信号自带参数）
            tp = entry * (1 + float(r.takeProfitPct) / 100)
            sl = entry * (1 + float(r.stopLossPct) / 100)
            way = "EXPIRED"
            exit_i = i + 29
            for m in range(i, i + 30):
                if L[m] <= sl:
                    way = "STOP_LOSS"
                    exit_i = m
                    break
                if H[m] >= tp:
                    way = "TAKE_PROFIT"
                    exit_i = m
                    break
            r_sim = (C[exit_i] / entry - 1) * 100
            out.append((tick, r.signalDate, r.entryDate, r.strategyCode, r.source, r.returnPct,
                        r.exitReason, ret30, r_sim, way, int(r.holdingDays)))
    res = pd.DataFrame(out, columns=["tick", "signalDate", "entryDate", "strategyCode", "source",
                                     "api_ret", "api_exit", "ret30", "sim_ret", "sim_way", "hd"])
    print("done", len(res), f"{time.time()-t0:.0f}s", flush=True)
    res.to_csv("output/ainvest_hold30_check.csv", index=False, encoding="utf-8-sig")

    res["year"] = res.signalDate.str[:4]
    print("\n=== 固定持有30个交易日(entry开盘买,第30日收盘卖) ===")
    print(f"n={len(res)} win(ret30>0)={(res.ret30 > 0).mean()*100:.2f}% mean={res.ret30.mean():.2f}% med={res.ret30.median():.2f}%")
    print("\n按年:")
    for y, g in res.groupby("year"):
        print(f"  {y} n={len(g):5d} win={(g.ret30>0).mean()*100:5.1f}% mean={g.ret30.mean():6.2f}%")
    print("\n按策略:")
    for k, g in res.groupby("strategyCode"):
        print(f"  {k:20s} n={len(g):5d} win={(g.ret30>0).mean()*100:5.1f}% mean={g.ret30.mean():6.2f}%")
    print("\n口径交叉: 规则到期(EXPIRED)的信号, 固定30日收益:")
    e = res[res.api_exit == "EXPIRED"]
    print(f"  EXPIRED n={len(e)} 固定30日win={(e.ret30>0).mean()*100:.1f}% | API win={(e.api_ret>0).mean()*100:.1f}%")
    print("  全部API口径win:", round((res.api_ret > 0).mean() * 100, 2), " 规则模拟win:", round((res.sim_ret > 0).mean() * 100, 2))
    # 一致性
    same = (np.sign(res.api_ret.round(2)) == np.sign(res.sim_ret.round(2))).mean() * 100
    wsame = ((res.api_ret > 0) == (res.sim_ret > 0)).mean() * 100
    print(f"  方向一致 {same:.1f}%  胜负一致 {wsame:.1f}%  corr={res[['api_ret','sim_ret']].corr().iloc[0,1]:.3f}")
    print("  sim_way vs api_exit crosstab:")
    print(pd.crosstab(res.api_exit.fillna("NA"), res.sim_way))


if __name__ == "__main__":
    main()
