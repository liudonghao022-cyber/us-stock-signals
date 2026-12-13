# -*- coding: utf-8 -*-
"""市场状态 × 各信号源 净均值矩阵——找出每种市场状态下单笔最强的源。

目的：回答"怎么把这些东西用出最牛"——不是叠加，而是按 SPY>MA200 市场状态
路由到该状态下单笔期望最高的源。数据源：各源 dashboard js + 扫荡 CSV + 市场状态。
净口径扣 0.3%。输出 output/市场状态_源矩阵.csv
"""
import csv
import io
import json
import os
from collections import defaultdict

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "output")
FEE = 0.3


def read_js(name):
    p = os.path.join(DATA, name + ".js")
    with io.open(p, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def main():
    spy = pd.read_csv(os.path.join(OUT, "市场状态_spy.csv"), dtype={"date": str})
    mkt = dict(zip(spy["date"], spy["ok"].astype(bool)))

    src_rows = defaultdict(list)
    v3 = read_js("signals")
    for r in v3:
        if r.get("ex") is None:
            continue
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        src_rows[st].append((r["d"], float(r["ex"])))
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        for r in read_js(f):
            if r.get("ex") is not None:
                src_rows[st].append((r["d"], float(r["ex"])))
    with io.open(os.path.join(OUT, "D2_MA60缠绕_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("exit_ret"):
                src_rows["D2"].append((r["date"], float(r["exit_ret"])))
    with io.open(os.path.join(OUT, "流动性扫荡_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("exit_ret"):
                src_rows["SWEEP"].append((r["date"], float(r["exit_ret"])))

    rows = []
    for st, items in src_rows.items():
        for state in (True, False):
            net = [ex - FEE for d, ex in items if mkt.get(d) is bool(state)]
            if not net:
                continue
            rows.append(dict(源=st, 市场="强市(SPY>MA200)" if state else "弱市(SPY<MA200)",
                             信号=len(net),
                             净胜率=round(sum(1 for v in net if v > 0) / len(net) * 100, 2),
                             净均值=round(sum(net) / len(net), 3)))
    out = pd.DataFrame(rows).sort_values(["市场", "净均值"], ascending=[True, False])
    out.to_csv(os.path.join(OUT, "市场状态_源矩阵.csv"), index=False, encoding="utf-8-sig")
    print("=== 市场状态 × 各源 净均值（扣0.3%）===")
    print(out.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
