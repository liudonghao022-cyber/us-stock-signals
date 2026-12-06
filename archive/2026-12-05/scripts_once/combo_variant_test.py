# -*- coding: utf-8 -*-
"""高胜率组合 · 用户自定义优先级试验台

优先级（D2 与 D1 同级）：
    D2 = D1  →  K6  →  V3  →  K7  →  每日精选  →  弱市反弹
同优先级内：score 降序（总分越高越先），分数相同按价格降序（en 越大越先）。
每天取前 N 只，N = 3 / 5 / 8 / 10 各跑一遍，和现有生产版（D2→K6→V3→K7→D1→DAILY→REBOUND，3 只）对照。

出场规则一律沿用来源策略自己的档位，组合不改任何止盈止损。
资金模拟直接调 capital_sim.simulate2，与「资金模拟」面板同口径。

用法：python scripts\\combo_variant_test.py
"""
import csv
import io
import json
import os
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "output")
FEE = 0.3                                  # 双边成本（百分点），净口径
sys.path.insert(0, os.path.join(BASE, "scripts"))

import build_combo_score as bcs             # 复用 load_pools / stats / sim
import capital_sim as cs

# 用户指定优先级：键 = 策略，值 = 档位（相同值代表同级，混在一起按分数排）
TIER = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}
ORDER = ["D2", "D1", "K6", "V3", "K7", "DAILY", "REBOUND"]
OLD_PRIO = ["D2", "K6", "V3", "K7", "D1", "DAILY", "REBOUND"]


def calendar():
    cal = set()
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("date"):
                cal.add(r["date"])
    return sorted(cal)


def pick_new(pools, cal, topn):
    """用户口径：档位 → 分数降序 → 价格降序，每天取 topn。"""
    byday = defaultdict(list)
    for st in ORDER:
        for r in pools[st]:
            if r.get("d") in cal and r.get("ex") is not None:
                byday[r["d"]].append((st, r))

    def key(x):
        st, r = x
        s = float(r.get("s") or 0)
        pr = float(r.get("en") or 0)
        return (TIER[st], -s, -pr)

    out = []
    for d in sorted(byday):
        for st, r in sorted(byday[d], key=key)[:topn]:
            out.append((st, r))
    return out


def pick_old(pools, cal, topn=3):
    byday = defaultdict(list)
    for st in OLD_PRIO:
        for r in pools[st]:
            if r.get("d") in cal and r.get("ex") is not None:
                byday[r["d"]].append((st, r))
    out = []
    for d in sorted(byday):
        items = sorted(byday[d], key=lambda x: (OLD_PRIO.index(x[0]), -float(x[1].get("s") or 0)))
        out.extend(items[:topn])
    return out


def report(label, sel, cal, detail=False):
    net = [r["ex"] - FEE for _, r in sel]
    win = sum(1 for v in net if v > 0)
    hold = [r["exd"] for _, r in sel if r.get("exd")]
    sm, eq = bcs.sim(sel, cal)
    r = {"label": label, "n": len(sel), "win": win / len(net) * 100,
         "avg": sum(net) / len(net), "med": sorted(net)[len(net) // 2],
         "hold": sum(hold) / len(hold), **sm}
    print(f"{label:<26}{r['n']:>7}{r['win']:>8.2f}%{r['avg']:>+9.3f}%{r['med']:>+8.2f}%"
          f"{r['hold']:>8.1f}日{r['total']:>+9.1f}%{r['cagr']:>8.2f}%{r['dd']:>8.1f}%"
          f"{r['slots']:>7}{r['skip']:>7}")
    if detail:
        cnt = defaultdict(int)
        ssum = defaultdict(lambda: [0, 0, 0.0])
        for st, x in sel:
            cnt[st] += 1
            ssum[st][0] += 1
            ssum[st][1] += 1 if x["ex"] - FEE > 0 else 0
            ssum[st][2] += x["ex"] - FEE
        print("   来源构成：")
        for k in sorted(cnt, key=lambda x: -cnt[x]):
            n, w, s = ssum[k]
            print(f"     {k:<8}{n:>6} 条 ({n/len(sel)*100:5.1f}%)  净胜率 {w/n*100:5.1f}%  "
                  f"净均值 {s/n:+.3f}%")
    return r, sel


def main():
    cal = calendar()
    pools = bcs.load_pools()

    print(f"日历 {len(cal)} 个交易日 · 各池条数：" +
          " ".join(f"{k}={len(v)}" for k, v in pools.items()))
    print()
    print(f"{'口径':<26}{'条数':>7}{'净胜率':>9}{'净均值':>10}{'中位':>9}{'平均持有':>9}"
          f"{'总收益':>9}{'年化':>8}{'回撤':>8}{'槽位':>7}{'跳过':>7}")

    base, _ = report("现有生产版 3 只", pick_old(pools, set(cal)), cal)
    res = {}
    for n in (3, 5, 8, 10):
        r, sel = report(f"新优先级 {n} 只", pick_new(pools, set(cal), n), cal, detail=(n == 3))
        res[n] = (r, sel)

    # 分年净胜率：生产版 vs 新优先级 3 只
    print("\n分年净胜率（生产版 vs 新优先级3只）：")
    yr = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for tag, sel in (("OLD", pick_old(pools, set(cal))), ("NEW3", res[3][1])):
        for st, r in sel:
            y = r["d"][:4]
            yr[y][tag][0] += 1
            yr[y][tag][1] += 1 if r["ex"] - FEE > 0 else 0
    print(f"{'年':<6}{'旧笔':>7}{'旧胜率':>9}{'新笔':>7}{'新胜率':>9}{'差':>8}")
    for y in sorted(yr):
        a, b = yr[y]["OLD"], yr[y]["NEW3"]
        print(f"{y:<6}{a[0]:>7}{a[1]/max(1,a[0])*100:>8.1f}%{b[0]:>7}"
              f"{b[1]/max(1,b[0])*100:>8.1f}%{(b[1]/max(1,b[0])-a[1]/max(1,a[0]))*100:>+7.1f}pp")

if __name__ == "__main__":
    main()
