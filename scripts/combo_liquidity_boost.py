# -*- coding: utf-8 -*-
"""Combo 流动性增强实验：强市把 SMC 扫荡(单笔+0.840%)插进组合优先级。

发现：扫荡信号强市(SPY>MA200)净均值 +0.840%/笔、胜率 62.14%，是全系统单笔最强源；
弱市 −0.129% 是拖累。现有 combo 主力 D1/D2 是趋势策略(强市好)，
故设想：强市日把扫荡作为最高优先级源插入，每天仍取 TOP_N 只，弱市维持原 combo 不变。

对比档：
  C0 原 combo（D2=D1→K6→V3→K7→DAILY→REBOUND，每天3只）
  C1 扫荡插队最强(强市)：强市日 扫荡→D2→D1→...，每天3只；弱市同 C0
  C2 扫荡插队+每天5只(强市)：强市日扫荡优先、top5；弱市同 C0
  C3 只用扫荡替换 D2 每天3只(强市)：强市日 扫荡→K6→V3→...（去掉D2/D1）；弱市同 C0

出场一律沿用各来源原档（combo 不改止盈止损）。净口径扣 0.3%。
用法: python scripts/combo_liquidity_boost.py
输出: output/combo流动性增强_对比.csv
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
    v3 = read_js("signals")
    for r in v3:
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        pools[st].append(r)
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        pools[st].extend(read_js(f))
    # D2 从 CSV
    d2_names = {}
    for _r in read_js("signals_d2"):
        d2_names[str(_r.get("c"))] = (_r.get("n") or "")
    with io.open(os.path.join(OUT, "D2_MA60缠绕_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["D2"].append(dict(
                c=r["code"], n=d2_names.get(r["code"], ""), d=r["date"],
                en=float(r["entry"]), ex=float(r["exit_ret"]),
                s=float(r.get("score") or 0)))
    # 扫荡从 CSV
    with io.open(os.path.join(OUT, "流动性扫荡_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["SWEEP"].append(dict(
                c=r["code"], n=r.get("name", ""), d=r["date"],
                en=float(r["entry"]), ex=float(r["exit_ret"]),
                s=float(r.get("score") or 0)))
    return pools


def run(cfg, pools, by_src_date, cal, mkt_ok):
    prio, topn, sweep_tier = cfg["prio"], cfg["top"], cfg["sweep_tier"]
    byday = defaultdict(list)
    for d in cal:
        strong = mkt_ok.get(d, False)
        tiers = dict(prio["strong"] if strong else prio["weak"])
        # 扫荡只在强市档出现（弱市 tiers 里没有 SWEEP 就自动关闭）
        for st, tiers_rows in by_src_date.items():
            tier = tiers.get(st)
            if tier is None:
                continue
            for r in tiers_rows.get(d, ()):
                byday[d].append((tier, -(float(r.get("s") or 0)),
                                 -(float(r.get("en") or 0)), st, r))
    picks = []
    for d in sorted(byday):
        for _, _, _, st, r in sorted(byday[d], key=lambda x: (x[0], x[1], x[2]))[:topn]:
            picks.append((st, r["ex"] - FEE))
    if not picks:
        return None
    net = [x[1] for x in picks]
    src = defaultdict(list)
    for st, v in picks:
        src[st].append(v)
    return dict(档=cfg["key"], 方案=cfg["desc"], 信号=len(picks),
                净胜率=round(sum(1 for v in net if v > 0) / len(net) * 100, 2),
                净均值=round(sum(net) / len(net), 3),
                扫荡占比=round(len(src["SWEEP"]) / len(picks) * 100, 1),
                扫荡均值=round(sum(src["SWEEP"]) / len(src["SWEEP"]), 3) if src["SWEEP"] else None)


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
    base_prio = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3,
                 "DAILY": 4, "REBOUND": 5}

    configs = [
        dict(key="C0", top=3, desc="原combo(每天3只)", sweep_tier=None,
             prio=dict(strong=base_prio, weak=base_prio)),
        dict(key="C1", top=3, desc="强市扫荡插队最强(3只)", sweep_tier=0,
             prio=dict(strong={**base_prio, "SWEEP": -1, "D2": 1, "D1": 1, "K6": 2,
                               "V3": 3, "K7": 4, "DAILY": 5, "REBOUND": 6}, weak=base_prio)),
        dict(key="C2", top=5, desc="强市扫荡插队+每天5只", sweep_tier=0,
             prio=dict(strong={**base_prio, "SWEEP": -1, "D2": 1, "D1": 1, "K6": 2,
                               "V3": 3, "K7": 4, "DAILY": 5, "REBOUND": 6}, weak=base_prio)),
        dict(key="C3", top=3, desc="强市扫荡替换D2/D1(3只)", sweep_tier=0,
             prio=dict(strong={"SWEEP": 0, "K6": 1, "V3": 2, "K7": 3,
                               "DAILY": 4, "REBOUND": 5}, weak=base_prio)),
    ]
    res = [run(c, pools, by_src_date, cal, mkt_ok) for c in configs]
    out = pd.DataFrame([r for r in res if r])
    out.to_csv(os.path.join(OUT, "combo流动性增强_对比.csv"),
               index=False, encoding="utf-8-sig")
    print("=== Combo 流动性增强对比（净口径扣0.3%）===")
    print(out.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
