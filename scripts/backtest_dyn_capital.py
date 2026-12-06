# -*- coding: utf-8 -*-
"""动态止盈止损的资金曲线回测：七策略 base vs fibcap，同一资金规则。

本金 10 万、每笔 = 上一日净值 ×2.5%、双边成本 0.3%、40 槽位、按信号日撮合。
用 30 日收益路径逐日盯市；出场日由规则决定（base 用信号 exd，fibcap 用回测 exd）。
"""
import csv
import gzip
import io
import json
import math
import os
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
BARS = os.path.join(BASE, "data", "bars")
OUT = os.path.join(BASE, "output")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import backtest_dynamic_exits as B
from dynamic_exit_rules import dyn_levels, FEE

FEE_SIDE = FEE / 200.0   # 每边 0.15%


def equity_curve(trades, cal, init=100000.0, pct=0.025, slots=40):
    """trades: [(entry_date, exit_date, ret_pct)]；cal: 升序交易日列表。"""
    date_idx = {d: i for i, d in enumerate(cal)}
    by_entry = defaultdict(list)
    for ed, xd, ret in trades:
        if ed in date_idx and xd in date_idx:
            by_entry[ed].append((xd, ret))

    cash = init
    equity = init
    open_pos = []   # [(exit_date, notional, ret)]
    curve = []
    peak = init
    mdd = 0.0
    for d in cal:
        # 先结算今天到期的持仓
        still = []
        for xd, notional, ret in open_pos:
            if xd <= d:
                proceeds = notional * (1 + ret / 100.0) * (1 - FEE_SIDE)
                cash += proceeds
                cost = notional * FEE_SIDE
                equity += proceeds - notional - cost
            else:
                still.append((xd, notional, ret))
        open_pos = still
        # 再开新仓
        for xd, ret in by_entry.get(d, []):
            if len(open_pos) >= slots:
                continue
            notional = min(equity * pct, cash)
            if notional <= 0:
                continue
            cash -= notional
            open_pos.append((xd, notional, ret))
        equity = cash + sum(n for _, n, _ in open_pos)
        peak = max(peak, equity)
        mdd = min(mdd, equity / peak - 1.0)
        curve.append((d, equity))
    years = (date_idx[cal[-1]] - date_idx[cal[0]]) / 252.0 if cal else 1
    ann = (equity / init) ** (1 / years) - 1 if equity > 0 and years > 0 else 0
    return {
        "期末权益": round(equity, 0), "总收益%": round((equity / init - 1) * 100, 1),
        "年化%": round(ann * 100, 2), "最大回撤%": round(mdd * 100, 1),
        "成交笔数": len(trades), "curve": curve,
    }


def main():
    # 交易日日历
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = sorted({r["date"] for r in csv.DictReader(f)
                      if r.get("horizon") == "1" and r.get("date")})
    groups = B.collect_signals()
    cache, _ = B.need_bars([r for v in groups.values() for r in v])

    results = {}
    for stg, sigs in groups.items():
        trades = {"base": [], "fibcap": []}
        for r in sigs:
            b = cache.get(r["c"])
            if not b:
                continue
            ic = B.indicators(b, r["d"], r["e"])
            if not ic:
                continue
            ctx, si, ei = ic
            if stg in ("k7", "k6"):
                ctx["stop_struct"] = min(x[3] for x in b[max(0, si - 19):si + 1])
            c0 = B.base_ctx(ctx, stg)
            # base
            if r.get("ex") is not None and r.get("exw") != "持有中":
                xd = r.get("exdt")
                if not xd:
                    # 用 exd 推日期
                    dates = [x[0] for x in b]
                    xd = dates[min(ei + int(r.get("exd") or 30) - 1, len(dates) - 1)]
                trades["base"].append((r["e"], xd, float(r["ex"])))
            # fibcap
            sl, tp, hold, _ = dyn_levels(c0, "fibcap")
            out = B.simulate(b, ei, sl, tp, hold)
            if out:
                gross, days, way, _, _ = out
                dates = [x[0] for x in b]
                xd = dates[min(ei + days - 1, len(dates) - 1)]
                trades["fibcap"].append((r["e"], xd, gross))

        for rule in ("base", "fibcap"):
            res = equity_curve(trades[rule], cal)
            results[(stg, rule)] = res
            print("%-8s %-7s 期末=%8.0f 年化=%5.2f%% 回撤=%6.1f%% 笔数=%d"
                  % (stg.upper(), rule, res["期末权益"], res["年化%"], res["最大回撤%"], res["成交笔数"]))

    # 写数据
    js = {}
    for (stg, rule), res in results.items():
        key = stg + "_" + rule
        js[key] = {k: v for k, v in res.items() if k != "curve"}
        # 曲线每 9 日取 1 点
        js[key]["curve"] = [[d, round(v, 0)] for d, v in res["curve"][::9]]
    with io.open(os.path.join(DATA, "dyn_capital.js"), "w", encoding="utf-8") as f:
        f.write("window.__DYNCAP=" + json.dumps(js, ensure_ascii=False, separators=(",", ":")) + ";")

    with io.open(os.path.join(OUT, "动态止盈止损_资金曲线对比.csv"), "w",
                 encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["策略", "规则", "期末权益", "总收益%", "年化%", "最大回撤%", "成交笔数"])
        for (stg, rule), res in results.items():
            w.writerow([stg.upper(), rule, res["期末权益"], res["总收益%"],
                        res["年化%"], res["最大回撤%"], res["成交笔数"]])


if __name__ == "__main__":
    main()
