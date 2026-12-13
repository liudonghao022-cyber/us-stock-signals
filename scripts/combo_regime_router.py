# -*- coding: utf-8 -*-
"""市场状态路由 combo：强市/弱市用不同优先级，同一批信号公平对比。

关键区别（不是闸门）：弱市**照常开仓**，只是把该状态下净均值最高的源提到前面；
闸门是"弱市不出信号"（已废弃），本脚本不做任何停手，只换优先级。

矩阵依据（output/市场状态_源矩阵.csv，扣0.3%）：
  强市: K6 +0.835 / SWEEP +0.830 / D2 +0.731  ← 强
  弱市: REBOUND +1.400 / DAILY +0.684 / K6 +0.363 / V3 +0.359 / D1 +0.264 / D2 +0.245
        SWEEP -0.157（弱市须屏蔽） / K7 -1.279（弱市须屏蔽）

档位（全部每天取3只、扣0.3%、沿用各源自有止盈止损）：
  R0 现有 combo（强弱同优先级，基线）
  R1 仅弱市把 REBOUND 提到第1（其余不变）
  R2 R1 + 强市把 SWEEP 插到 D2 之后（第2梯队，不挤掉D2首位）
  R3 R2 + 弱市同时把 DAILY 提到第2
  R4 R1 + 弱市 REBOUND 独占（弱市只走 REBOUND，其余档照旧）

用法: python scripts/combo_regime_router.py
输出: output/combo状态路由_对比.csv + output/combo状态路由_分年.csv
"""
import csv
import io
import json
import os
import sys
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


def load_pools():
    pools = defaultdict(list)
    for r in read_js("signals"):
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        pools[st].append(r)
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        pools[st].extend(read_js(f))
    d2_names = {str(_r.get("c")): (_r.get("n") or "") for _r in read_js("signals_d2")}
    with io.open(os.path.join(OUT, "D2_MA60缠绕_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["D2"].append(dict(
                c=r["code"], n=d2_names.get(r["code"], ""), d=r["date"],
                en=float(r["entry"]), ex=float(r["exit_ret"]),
                s=float(r.get("score") or 0)))
    with io.open(os.path.join(OUT, "流动性扫荡_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["SWEEP"].append(dict(
                c=r["code"], n=r.get("name", ""), d=r["date"],
                en=float(r["entry"]), ex=float(r["exit_ret"]),
                s=float(r.get("score") or 0)))
    return pools


def run(cfg, by_src_date, cal, mkt_ok):
    prio, topn = cfg["prio"], cfg["top"]
    picks = []
    for d in cal:
        tiers = dict(prio["strong"] if mkt_ok.get(d, False) else prio["weak"])
        cand = []
        for st, rows in by_src_date.items():
            tier = tiers.get(st)
            if tier is None:
                continue
            for r in rows.get(d, ()):
                cand.append((tier, -(float(r.get("s") or 0)),
                             -(float(r.get("en") or 0)), st, r))
        cand.sort(key=lambda x: (x[0], x[1], x[2]))
        for _, _, _, st, r in cand[:topn]:
            picks.append((d, st, r["ex"] - FEE))
    if not picks:
        return None
    net = [v for _, _, v in picks]
    src = defaultdict(list)
    for d, st, v in picks:
        src[st].append(v)
    peryear = defaultdict(list)
    for d, _, v in picks:
        peryear[d[:4]].append(v)
    return dict(key=cfg["key"], desc=cfg["desc"], picks=picks,
                stat=dict(档=cfg["key"], 方案=cfg["desc"], 信号=len(picks),
                          净胜率=round(sum(1 for v in net if v > 0) / len(net) * 100, 2),
                          净均值=round(sum(net) / len(net), 3),
                          反弹占比=round(len(src["REBOUND"]) / len(picks) * 100, 1),
                          扫荡占比=round(len(src["SWEEP"]) / len(picks) * 100, 1)),
                peryear={y: (len(v), round(sum(v) / len(v), 3),
                             round(sum(1 for x in v if x > 0) / len(v) * 100, 1))
                         for y, v in peryear.items()})


def main():
    pools = load_pools()
    by_src_date = defaultdict(lambda: defaultdict(list))
    for st, rows in pools.items():
        for r in rows:
            if r.get("ex") is not None:
                by_src_date[st][r["d"]].append(r)
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = {r["date"] for r in csv.DictReader(f) if r.get("date")}
    spy = pd.read_csv(os.path.join(OUT, "市场状态_spy.csv"), dtype={"date": str})
    mkt_ok = dict(zip(spy["date"], spy["ok"].astype(bool)))

    base = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}
    weak_r1 = {"REBOUND": 0, "D2": 1, "D1": 1, "K6": 2, "V3": 3, "K7": 4, "DAILY": 5}
    strong_r2 = {"D2": 0, "SWEEP": 1, "D1": 1, "K6": 2, "V3": 3, "K7": 4, "DAILY": 5, "REBOUND": 6}
    weak_r3 = {"REBOUND": 0, "DAILY": 1, "D2": 2, "D1": 2, "K6": 3, "V3": 4, "K7": 5}
    weak_r4 = {"REBOUND": 0}
    # 完全按矩阵净均值排序
    strong_r5 = {"K6": 0, "SWEEP": 1, "D2": 2, "D1": 2, "V3": 3, "K7": 4,
                 "REBOUND": 5, "DAILY": 6}
    weak_r5 = {"REBOUND": 0, "DAILY": 1, "K6": 2, "V3": 3, "D1": 4, "D2": 5}
    strong_r6 = {"SWEEP": 0, "K6": 1, "D2": 2, "D1": 2, "V3": 3, "K7": 4}

    configs = [
        dict(key="R0", top=3, desc="现有combo(基线)",
             prio=dict(strong=base, weak=base)),
        dict(key="R1", top=3, desc="弱市REBOUND提到第1",
             prio=dict(strong=base, weak=weak_r1)),
        dict(key="R2", top=3, desc="R1+强市SWEEP插D2后",
             prio=dict(strong=strong_r2, weak=weak_r1)),
        dict(key="R3", top=3, desc="R2+弱市DAILY提到第2",
             prio=dict(strong=strong_r2, weak=weak_r3)),
        dict(key="R4", top=3, desc="弱市只走REBOUND+强市原样",
             prio=dict(strong=base, weak=weak_r4)),
        dict(key="R5", top=3, desc="完全按矩阵排序(屏蔽弱市SWEEP/K7)",
             prio=dict(strong=strong_r5, weak=weak_r5)),
        dict(key="R6", top=3, desc="强市SWEEP第1+弱市REBOUND第1",
             prio=dict(strong=strong_r6, weak=weak_r1)),
        dict(key="R7", top=5, desc="R2+每天5只",
             prio=dict(strong=strong_r2, weak=weak_r1)),
        dict(key="R8", top=3, desc="去掉D1:弱市REBOUND第1+强市SWEEP插D2后",
             prio=dict(strong={"D2": 0, "SWEEP": 1, "K6": 2, "V3": 3, "K7": 4, "DAILY": 5},
                       weak={"REBOUND": 0, "D2": 1, "K6": 2, "V3": 3, "DAILY": 4})),
        dict(key="R9", top=3, desc="R8+强市屏蔽DAILY/REBOUND(边角全砍弱源)",
             prio=dict(strong={"D2": 0, "SWEEP": 1, "K6": 2, "V3": 3, "K7": 4},
                       weak={"REBOUND": 0, "D2": 1, "K6": 2, "V3": 3, "DAILY": 4})),
    ]
    res = [run(c, by_src_date, cal, mkt_ok) for c in configs]
    out = pd.DataFrame([r["stat"] for r in res if r])
    out.to_csv(os.path.join(OUT, "combo状态路由_对比.csv"),
               index=False, encoding="utf-8-sig")
    yrs = sorted({y for r in res if r for y in r["peryear"]})
    rows = []
    for r in res:
        if not r:
            continue
        for y in yrs:
            if y in r["peryear"]:
                n, m, w = r["peryear"][y]
                rows.append(dict(档=r["key"], 年=y, 信号=n, 净均值=m, 净胜率=w))
    pd.DataFrame(rows).to_csv(os.path.join(OUT, "combo状态路由_分年.csv"),
                              index=False, encoding="utf-8-sig")
    print("=== 市场状态路由 combo 对比（每天3只，扣0.3%）===")
    print(out.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
