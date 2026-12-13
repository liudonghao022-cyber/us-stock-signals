# -*- coding: utf-8 -*-
"""R0 现有combo vs R8 改后 —— 按项目真实资金口径逐日盯市对比。

口径（对齐 capital_sim.py）：初始本金10万，每笔固定金额，逐日盯市(用r0~r30路径)，
双边成本0.3%（R0/R8净口径已扣0.3%，故此处fee=0避免重复计费）。
两档都用同一批信号，唯一差别是每天按各自优先级取前3只。

输出: output/combo资金对比.csv
"""
import csv
import io
import json
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "output")


def read_js(name):
    p = os.path.join(DATA, name + ".js")
    with io.open(p, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_all():
    pools = defaultdict(list)
    for r in read_js("signals"):
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        pools[st].append(r)
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        pools[st].extend(read_js(f))
    # D2 用带 r0~r30 路径的 js（占88%仓位，盯市必须真实路径）
    for r in read_js("signals_d2"):
        if r.get("ex") is None:
            continue
        pools["D2"].append(dict(c=r["c"], d=r["d"], en=float(r["en"]),
                                ex=float(r["ex"]), s=float(r.get("s") or 0),
                                exd=int(r.get("exd") or 30),
                                path=[float(r.get(f"r{i}") or 0) for i in range(31)]))
    with io.open(os.path.join(OUT, "流动性扫荡_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["SWEEP"].append(dict(c=r["code"], d=r["date"],
                                       en=float(r["entry"]), ex=float(r["exit_ret"]),
                                       s=float(r.get("score") or 0),
                                       exd=int(float(r.get("exit_day") or 30)),
                                       path=[float(r.get(f"r{i}") or 0) for i in range(31)]))
    return pools


def pick_daily(pools, cal, mkt_ok, prio, topn=3):
    byday = defaultdict(list)
    for st, rows in pools.items():
        en_map = {}
        for r in rows:
            if r.get("ex") is None:
                continue
            byday[st] = byday.get(st, [])
            en_map[r["d"]] = en_map.get(r["d"], [])
            en_map[r["d"]].append(r)
        pools[st] = pools[st]  # noqa
    # 按源+日期建索引（避免O(天×信号)）
    idx = defaultdict(lambda: defaultdict(list))
    for st, rows in pools.items():
        for r in rows:
            if r.get("ex") is not None and r.get("en"):
                idx[st][r["d"]].append(r)
    picks = defaultdict(list)
    for d in cal:
        t = dict(prio["strong"] if mkt_ok.get(d, False) else prio["weak"])
        cand = []
        for st, dmap in idx.items():
            tier = t.get(st)
            if tier is None:
                continue
            for r in dmap.get(d, ()):
                cand.append((tier, -float(r.get("s") or 0), -float(r.get("en") or 0), st, r))
        cand.sort(key=lambda x: (x[0], x[1], x[2]))
        picks[d] = [(st, r) for _, _, _, st, r in cand[:topn]]
    return picks


def simulate(picks, cal, init=100000.0, per=2500.0):
    pos = {x: i for i, x in enumerate(cal)}
    n = len(cal)
    cash = init
    opens = []
    eq = np.zeros(n)
    peak = init
    maxdd = 0.0
    taken = 0
    for t in range(n):
        d = cal[t]
        keep = []
        for o in opens:
            if o["xi"] <= t:
                cash += o["shares"] * o["en"] * (1 + o["xret"] / 100.0)
            else:
                keep.append(o)
        opens = keep
        for st, r in picks.get(d, ()):
            if cash < per:
                continue
            shares = int(per // r["en"])
            if shares <= 0:
                continue
            cash -= shares * r["en"]
            xi = min(t + int(r.get("exd") or 30), n - 1)
            opens.append(dict(t0=t, xi=xi, shares=shares, en=r["en"],
                              xret=r["ex"], path=r.get("path") or [0] * 31))
            taken += 1
        val = 0.0
        for o in opens:
            k = min(t - o["t0"], 30)
            dv = o["path"][k] if k < len(o["path"]) else 0.0
            val += o["shares"] * o["en"] * (1 + float(dv) / 100.0)
        eq[t] = cash + val
        peak = max(peak, eq[t])
        maxdd = min(maxdd, (eq[t] / peak - 1) * 100)
    years = n / 252.0
    return dict(信号=taken, 期末权益=round(eq[-1]), 总收益=round((eq[-1] / init - 1) * 100, 1),
                年化=round(((eq[-1] / init) ** (1 / years) - 1) * 100, 2),
                最大回撤=round(maxdd, 1), eq=eq)


def main():
    pools = load_all()
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = sorted({r["date"] for r in csv.DictReader(f) if r.get("date")})
    spy = pd.read_csv(os.path.join(OUT, "市场状态_spy.csv"), dtype={"date": str})
    ok = dict(zip(spy["date"], spy["ok"].astype(bool)))
    base = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}
    strong8 = {"D2": 0, "SWEEP": 1, "K6": 2, "V3": 3, "K7": 4, "DAILY": 5}
    weak8 = {"REBOUND": 0, "D2": 1, "K6": 2, "V3": 3, "DAILY": 4}
    cfgs = [("R0现有", dict(strong=base, weak=base)),
            ("R8改后", dict(strong=strong8, weak=weak8))]
    rows = []
    for key, prio in cfgs:
        picks = pick_daily(pools, cal, ok, prio)
        res = simulate(picks, cal)
        rows.append(dict(档=key, **{k: v for k, v in res.items() if k != "eq"}))
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(OUT, "combo资金对比.csv"), index=False, encoding="utf-8-sig")
    print("=== R0 vs R8 真实资金曲线对比（每笔$2500，逐日盯市，含0.3%成本）===")
    print(out.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
