# -*- coding: utf-8 -*-
"""高胜率组合的两个「取数方式」对照：

  PRIO  生产版（2026-12-05 起）：D2 ＝ D1 → K6 → V3 → K7 → DAILY → REBOUND，
        同档内 score 降序、同分按价格降序，每天最多 3 只
  SCORE 变形版：不分策略，当天所有信号**按 score 从高到低**取前 3
  SCORE1 变形版·只取最高分那 1 只
  PCT   变形版·同策略内先折算成百分位再排序（避免各策略分数刻度不同）

出场规则一律沿用来源策略自己的档位，组合不改任何止盈止损。

用法：python scripts\\build_combo_score.py
输出：控制台对照表 + dashboard/data/signals_combo_score.js（SCORE 版，供看板切换）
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
FEE = 0.3          # 净口径双边成本（百分数）
TOP_N = 3
# 与生产脚本 build_combo_dashboard.py 保持同一套档位（D2 与 D1 同级）
TIER = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}
PRIO = ["D2", "D1", "K6", "V3", "K7", "DAILY", "REBOUND"]


def read_js(name):
    p = os.path.join(DATA, name + ".js")
    with io.open(p, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_pools():
    pools = defaultdict(list)
    d2_paths = {}
    if os.path.exists(os.path.join(DATA, "signals_d2.js")):
        for r in read_js("signals_d2"):
            d2_paths[(str(r.get("c")), str(r.get("d")))] = {
                "r%d" % h: r["r%d" % h] for h in range(31) if r.get("r%d" % h) is not None}

    with io.open(os.path.join(OUT, "D2_MA60缠绕_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            row = {"c": r["code"], "d": r["date"], "e": r["entry_date"],
                   "en": round(float(r["entry"]), 3), "ex": round(float(r["exit_ret"]), 2),
                   "exd": int(float(r["exit_day"])) if r.get("exit_day") else None,
                   "exw": r.get("exit_way", ""), "s": float(r["score"] or 0),
                   "p": "D2缠绕", "src": "D2"}
            row.update(d2_paths.get((r["code"], r["date"]), {}))
            pools["D2"].append(row)

    for r in read_js("signals"):
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        r = dict(r); r["src"] = st
        pools[st].append(r)
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        for r in read_js(f):
            r = dict(r); r["src"] = st
            pools[st].append(r)
    return pools


def build(pools, cal):
    byday = defaultdict(list)
    for st in PRIO:
        for r in pools[st]:
            if r.get("d") in cal and r.get("ex") is not None:
                byday[r["d"]].append((st, r))

    # 同策略内百分位（0~1，越大越靠前）
    pct = {}
    for st in PRIO:
        rs = sorted(pools[st], key=lambda x: float(x.get("s") or 0))
        n = max(1, len(rs) - 1)
        for i, r in enumerate(rs):
            pct[(st, r.get("c"), r.get("d"))] = i / n

    def pick(mode):
        out = []
        for d in sorted(byday):
            items = byday[d]
            if mode == "PRIO":
                key = lambda x: (TIER[x[0]], -float(x[1].get("s") or 0),
                                 -float(x[1].get("en") or 0))
            elif mode in ("SCORE", "SCORE1"):
                key = lambda x: -float(x[1].get("s") or 0)
            else:  # PCT
                key = lambda x: -pct[(x[0], x[1].get("c"), x[1].get("d"))]
            n = 1 if mode == "SCORE1" else TOP_N
            for st, r in sorted(items, key=key)[:n]:
                out.append((st, r))
        return out

    return byday, pick


def stats(sel, label):
    net = [r["ex"] - FEE for _, r in sel]
    win = sum(1 for v in net if v > 0)
    hold = [r["exd"] for _, r in sel if r.get("exd")]
    return {"label": label, "n": len(sel), "days": len({r["d"] for _, r in sel}),
            "win": win / len(net) * 100, "avg": sum(net) / len(net),
            "med": sorted(net)[len(net) // 2],
            "hold": sum(hold) / len(hold), "sel": sel}


def sim(sel, cal, fee=0.003, init=100000.0):
    """直接调用生产引擎 capital_sim.simulate2，保证与「资金模拟」面板同口径可对账。"""
    import importlib.util
    import sys
    sys.path.insert(0, os.path.join(BASE, "scripts"))
    spec = importlib.util.spec_from_file_location("cs", os.path.join(BASE, "scripts", "capital_sim.py"))
    cs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cs)

    rows = []
    for st, r in sel:
        if r.get("en") is None or r.get("ex") is None or r.get("exd") is None:
            continue
        rec = {"code": r["c"], "date": r["d"], "entry_date": r["e"],
               "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
        for k in range(1, 31):
            rec[f"d{k}"] = r.get("r%d" % k)
        rows.append(rec)
    df = pd.DataFrame(rows).sort_values(["entry_date", "code"]).reset_index(drop=True)
    months = len(cal) / 21.0
    conc = max(1.0, (len(df) / months) * float(df["exit_day"].mean()) / 21.0)
    slots = round(max(3.0, min(conc, 40.0)), 2)
    m, eq, _ = cs.simulate2(df, cal, init, 0.0, 1.0 / slots, fee)
    return {"final": m["期末权益"], "total": m["总收益率%"], "cagr": m["年化%"],
            "dd": m["最大回撤%"], "slots": slots, "taken": m["笔数"], "skip": m["跳过"]}, eq


def main():
    cal = set()
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("date"):
                cal.add(r["date"])
    cal = sorted(cal)

    pools = load_pools()
    byday, pick = build(pools, set(cal))   # 注意：日历必须用 benchmark 全量交易日，不能压缩成「有信号的日子」

    modes = [("PRIO", "生产版·策略优先"), ("SCORE", "变形·全池最高分取前3"),
             ("SCORE1", "变形·只取最高分 1 只"), ("PCT", "变形·同池百分位取前3")]
    res = {}
    print(f"{'口径':<22}{'条数':>7}{'净胜率':>9}{'净均值':>9}{'中位':>8}{'平均持有':>9}"
          f"{'期末权益':>12}{'总收益':>9}{'年化':>8}{'回撤':>8}{'槽位':>6}")
    for m, lab in modes:
        sel = pick(m)
        s = stats(sel, lab)
        sm, _ = sim(sel, cal)
        res[m] = (s, sm)
        print(f"{lab:<22}{s['n']:>7}{s['win']:>8.2f}%{s['avg']:>+8.3f}%{s['med']:>+7.2f}%"
              f"{s['hold']:>8.1f}日{sm['final']:>12,.0f}{sm['total']:>+8.1f}%"
              f"{sm['cagr']:>7.2f}%{sm['dd']:>7.1f}%{sm['slots']:>6}")

    # 分年（生产版 vs 最高分版）
    print("\n分年净胜率：")
    yr = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for m in ("PRIO", "SCORE"):
        for st, r in pick(m):
            y = r["d"][:4]
            yr[y][m][0] += 1
            yr[y][m][1] += 1 if r["ex"] - FEE > 0 else 0
    print(f"{'年':<6}{'PRIO笔':>8}{'PRIO胜率':>10}{'SCORE笔':>9}{'SCORE胜率':>11}")
    for y in sorted(yr):
        a, b = yr[y]["PRIO"], yr[y]["SCORE"]
        print(f"{y:<6}{a[0]:>8}{a[1]/max(1,a[0])*100:>9.1f}%{b[0]:>9}{b[1]/max(1,b[0])*100:>10.1f}%")

    # 来源构成
    print("\n最高分版的来源构成：")
    cnt = defaultdict(int)
    for st, r in pick("SCORE"):
        cnt[st] += 1
    for k, v in sorted(cnt.items(), key=lambda x: -x[1]):
        print(f"  {k:<8}{v:>6} 条 ({v/sum(cnt.values())*100:.1f}%)")

    # 写看板数据（SCORE 版）
    rows = []
    for st, r in pick("SCORE"):
        d = {"c": r.get("c"), "n": r.get("n", ""), "b": r.get("b", ""), "d": r.get("d"),
             "e": r.get("e"), "cl": r.get("cl"), "en": r.get("en"), "ex": r.get("ex"),
             "exd": r.get("exd"), "exw": r.get("exw"), "exdt": r.get("exdt"),
             "tpp": r.get("tpp"), "slp": r.get("slp"), "tpx": r.get("tpx"), "slx": r.get("slx"),
             "rn": r.get("rn"), "hd": r.get("hd"), "s": float(r.get("s") or 0),
             "p": r.get("p", ""), "pa": r.get("pa", ""), "pc": r.get("pc"),
             "vr": r.get("vr"), "at": r.get("at"), "ad": r.get("ad"), "dm": r.get("dm"),
             "g6": r.get("g6"), "tp": r.get("tp", ""), "stg": st, "src": st}
        for h in range(31):
            if r.get("r%d" % h) is not None:
                d["r%d" % h] = r["r%d" % h]
        rows.append(d)
    p = os.path.join(DATA, "signals_combo_score.js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_COMBO_SCORE=")
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"\n已写入 {p}（{len(rows)} 条）")


if __name__ == "__main__":
    main()
