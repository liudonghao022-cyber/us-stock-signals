# -*- coding: utf-8 -*-
"""线上逻辑（不加 D1 评分、线性取法）下 N=3/5/8/10 的胜率与资金对照。

口径与线上完全一致：
  · 优先级 D2 = D1 → K6 → V3 → K7 → 每日精选 → 弱市反弹
  · 同档/同策略内 score 降序，同分按价格降序（D1 score=0 → 全按价格降序）
  · 出场沿用各来源策略自己的档位，不改任何止盈止损
  · 净胜率 = 扣 0.3% 双边成本后 > 0 的占比

两种资金尺子都给：
  A 账户口径：10 万本金、槽位 40、每笔 = 净值 × 1/40、逐日盯市、扣 0.3% 成本
  B 备本金口径：备足历史峰值占用、每笔固定 $10,000、不扣成本（看板「资金占用」同款）

用法：python scripts/combo_n_compare.py
"""
import io
import json
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

import combo_rotate_test as RT  # noqa: E402

spec_src = os.path.join(BASE, "scripts", "capital_sim.py")
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("cs", spec_src)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

OUT = RT.OUT
FEE = 0.3
SLOTS = 40
UNIT = 10000.0


def load_byday():
    import csv
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = sorted({r["date"] for r in csv.DictReader(f) if r.get("date")})
    pools = RT.load_pools()
    byday = defaultdict(list)
    for st in RT.ORDER:
        for r in pools[st]:
            if r.get("d") in set(cal) and r.get("ex") is not None:
                byday[r["d"]].append((st, r))
    return byday, cal


def rows_online(byday, n):
    bag = []
    for day, items in byday.items():
        tmp = []
        for st, r in items:
            tier = 0 if st in ("D2", "D1") else {"K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}[st]
            tmp.append((tier, -float(r.get("s") or 0), -float(r.get("en") or 0), st, r, day))
        tmp.sort(key=lambda x: (x[0], x[1], x[2]))
        bag.extend(tmp[:n])
    out = []
    for _, _, _, st, r, day in bag:
        if r.get("en") is None or r.get("ex") is None or r.get("exd") is None:
            continue
        rec = {"src": st, "code": r["c"], "date": day, "entry_date": r["e"],
               "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
        for k in range(1, 31):
            rec["d%d" % k] = r.get("r%d" % k)
        out.append(rec)
    return sorted(out, key=lambda x: (x["entry_date"], x["code"]))


def cap_account(df, cal):
    known = np.array([x is not None and np.isfinite(x) for x in df["d1"]], dtype=bool)
    df = df[known].copy()
    for k in range(1, 31):
        df["d%d" % k] = pd.to_numeric(df["d%d" % k], errors="coerce")
    m, eq, used = cs.simulate2(df, cal, 100000.0, 0.0, 1.0 / SLOTS, FEE / 100)
    return m


def cap_reserve(df, cal):
    df = df.copy()
    for k in range(1, 31):
        df["d%d" % k] = pd.to_numeric(df["d%d" % k], errors="coerce")
    _, _, used0 = cs.simulate2(df, cal, 1e9, UNIT, 0.0, 0.0)
    need = max(float(np.max(used0)), UNIT)
    m, _, _ = cs.simulate2(df, cal, need, UNIT, 0.0, 0.0)
    return m, need


def main():
    byday, cal = load_byday()
    print(f"交易日 {len(cal)}　{cal[0]} ~ {cal[-1]}　净胜率口径扣 0.3% 双边\n")

    hdr = (f"{'N':>3}{'笔数':>8}{'毛胜率':>8}{'净胜率':>9}{'净均值':>9}{'中位':>8}{'持有':>7}"
           f"{'D2':>6}{'D1':>6}{'V3':>6}{'DAILY':>7}"
           f"{'账户总':>10}{'年化':>7}{'回撤':>8}{'跳过%':>7}"
           f"{'备本金':>10}{'年化':>7}{'回撤':>8}")
    print(hdr)
    print("-" * len(hdr))

    res = {}
    for n in (3, 5, 8, 10):
        rows = rows_online(byday, n)
        net = [r["exit_ret"] - FEE for r in rows]
        gross = [r["exit_ret"] for r in rows]
        win = sum(1 for v in net if v > 0) / len(net) * 100
        gwin = sum(1 for v in gross if v > 0) / len(gross) * 100
        mean = sum(net) / len(net)
        med = sorted(net)[len(net) // 2]
        hold = sum(r["exit_day"] for r in rows) / len(rows)
        df = pd.DataFrame(rows)
        a = cap_account(df, cal)
        b, need = cap_reserve(df, cal)
        cnt = defaultdict(int)
        for r in rows:
            cnt[r["src"]] += 1
        share = {k: cnt[k] / len(rows) * 100 for k in RT.ORDER}
        skip = a["跳过"] / max(1, a["跳过"] + a["笔数"]) * 100
        print(f"{n:>3}{len(rows):>8,}{gwin:>7.2f}%{win:>8.2f}%{mean:>+8.3f}%{med:>+7.2f}%"
              f"{hold:>6.1f}日"
              f"{share['D2']:>5.1f}%{share['D1']:>5.1f}%{share['V3']:>5.1f}%{share['DAILY']:>6.1f}%"
              f"{a['总收益率%']:>+9.1f}%{a['年化%']:>6.2f}%{a['最大回撤%']:>7.1f}%{skip:>6.1f}%"
              f"${need:>9,.0f}{b['年化%']:>6.2f}%{b['最大回撤%']:>7.1f}%")
        res[n] = rows

    print("\n分年净胜率（扣 0.3% 双边）：")
    years = sorted({r["date"][:4] for n in res for r in res[n]})
    print(f"{'年':<6}" + "".join(f"{'N=%d' % n:>10}" for n in res) + f"{'N=3笔数':>9}")
    for y in years:
        line = f"{y:<6}"
        for n in res:
            sub = [r["exit_ret"] - FEE for r in res[n] if r["date"][:4] == y]
            if not sub:
                line += f"{'-':>10}"
                continue
            line += f"{sum(1 for v in sub if v > 0) / len(sub) * 100:>9.1f}%"
        line += f"{sum(1 for r in res[3] if r['date'][:4] == y):>9,}"
        print(line)

    print("\n最近 12 个月净胜率：")
    for n in res:
        sub = [r for r in res[n] if r["date"] >= "2026-01-01"]
        if not sub:
            continue
        net = [r["exit_ret"] - FEE for r in sub]
        print(f"  N={n:<3}{len(sub):>6,} 条  净胜率 {sum(1 for v in net if v > 0) / len(net) * 100:.2f}%"
              f"  净均值 {sum(net) / len(net):+.3f}%")


if __name__ == "__main__":
    main()
