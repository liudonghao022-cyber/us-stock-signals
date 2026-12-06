# -*- coding: utf-8 -*-
"""高胜率组合「轮转取法」对照（2026-12-05 用户指定）。

规则：
  1. 每个交易日把 7 条策略当天出的信号全收集；
  2. 优先级 D1 → D2 → K6 → V3 → K7 → 每日精选 → 弱市反弹；
  3. 同一策略内按总分（score）降序，分数相同按价格（建仓价 en）降序；
  4. **每一级先每天取 1 只，取完就到下一级**；转完一圈还不到 N 只，就回到 D1 接着取，
     直到取满 N 只（3 / 5 / 8 / 10）或当天的池子被取空。

这就是 round-robin（轮转），不是「按优先级一次取满 N 只」。

D1 没有任何评分（`run_d1_ma60.py` 是 9 条硬条件的 AND 筛选，`s` 恒为 0），
所以默认版里 D1 内部全部同分 → 全部按价格降序。
另给一个「D1 加评分」的对照版（`--d1score`），评分只用 D1 自己的原生因子，不引入新信息、
不改任何出场档位。

用法：
  python scripts/combo_rotate_test.py                 # 默认：N = 3/5/8/10
  python scripts/combo_rotate_test.py --d1score       # D1 加 0~100 评分后再轮转
  python scripts/combo_rotate_test.py --top 3 5       # 只跑指定 N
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
SLOT_CAP = 40.0

ORDER = ["D1", "D2", "K6", "V3", "K7", "DAILY", "REBOUND"]
NAME = {"D1": "D1 MA60回踩", "D2": "D2 MA60缠绕", "K6": "早晨之星 K6", "V3": "V3 多头",
        "K7": "突破回踩 K7", "DAILY": "每日精选", "REBOUND": "弱市反弹"}


def read_js(name):
    with io.open(os.path.join(DATA, name + ".js"), encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_pools():
    pools = defaultdict(list)
    d2_paths = {}
    for r in read_js("signals_d2"):
        d2_paths[(str(r.get("c")), str(r.get("d")))] = r

    with io.open(os.path.join(OUT, "D2_MA60缠绕_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            p = d2_paths.get((r["code"], r["date"]), {})
            row = {"c": r["code"], "d": r["date"], "e": r["entry_date"],
                   "en": round(float(r["entry"]), 3), "ex": round(float(r["exit_ret"]), 2),
                   "exd": int(float(r["exit_day"])) if r.get("exit_day") else None,
                   "exw": r.get("exit_way", ""), "s": float(r["score"] or 0), "src": "D2"}
            for k in range(1, 31):
                row["r%d" % k] = p.get("r%d" % k)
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


# ---------------------------------------------------------------- D1 评分
def d1_score(r):
    """D1 的 0~100 评分，只用 D1 已经产出的原生因子（不引入新条件）：

      · 缩量越干净越好   vr  ∈ [0.5, 1.5]，中位 0.69 → 越低越好          权重 35
      · 位置越贴 MA60    cl/en 越接近 1（回踩到位、不追高）              权重 20
      · 60 日涨幅越小    g6 本来就是 ≤40 的准入项，小＝上冲空间大          权重 25
      · 波动适中        at（ATR%）在 1.5%~4% 最舒服，太小没肉、太大易破位  权重 20

    用户如果要「加评分」，直接用这一版即可；它不改 D1 的选股条件、不改出场档位，
    只影响组合里的排队顺序。
    """
    vr = float(r.get("vr") or 1.0)
    g6 = float(r.get("g6") or 0.0)
    at = float(r.get("at") or 0.0)
    try:
        cl = float(r.get("cl")); en = float(r.get("en"))
        pos = cl / en if en else 1.0            # 信号日收盘 / 次日开盘 - 1，接近 1 = 没跳空
    except Exception:                            # noqa: BLE001
        pos = 1.0
    s_vr = max(0.0, min(1.0, (1.2 - vr) / 0.7))          # 0.5 → 1.0；1.2 → 0
    s_g6 = max(0.0, min(1.0, (25.0 - g6) / 40.0))        # -15 → 1.0；25 → 0
    s_at = max(0.0, 1.0 - abs(at - 2.6) / 2.6)           # 2.6% 满分，两侧线性衰减
    s_pos = max(0.0, min(1.0, 1.0 - abs(pos - 1.0) / 0.04))
    return round(100 * (0.35 * s_vr + 0.25 * s_g6 + 0.20 * s_at + 0.20 * s_pos), 2)


# ---------------------------------------------------------------- 轮转取法
def pick_rotate(byday, day, n, pools_sorted):
    """当天按 D1→D2→K6→V3→K7→DAILY→REBOUND 轮转，每级 1 只，转圈直到取满 n。"""
    out = []
    used = {st: 0 for st in ORDER}
    while len(out) < n:
        progressed = False
        for st in ORDER:
            if len(out) >= n:
                break
            q = pools_sorted.get((day, st), [])
            if used[st] < len(q):
                out.append((st, q[used[st]]))
                used[st] += 1
                progressed = True
        if not progressed:
            break
    return out


def build(byday, cal, n, d1score=False):
    # 每级每天先排好序：score 降序 → 价格降序
    pools_sorted = {}
    for day, items in byday.items():
        per = defaultdict(list)
        for st, r in items:
            per[st].append(r)
        for st, lst in per.items():
            key = (lambda r: (-float(r.get("s") or 0), -float(r.get("en") or 0)))
            if st == "D1" and d1score:
                key = (lambda r: (-d1_score(r), -float(r.get("en") or 0)))
            pools_sorted[(day, st)] = sorted(lst, key=key)

    rows = []
    for day in sorted(byday):
        for st, r in pick_rotate(byday, day, n, pools_sorted):
            if r.get("en") is None or r.get("ex") is None or r.get("exd") is None:
                continue
            rec = {"src": st, "code": r["c"], "date": r["d"], "entry_date": r["e"],
                   "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
            for k in range(1, 31):
                rec["d%d" % k] = r.get("r%d" % k)
            rows.append(rec)
    return rows


def stats(rows):
    net = [r["exit_ret"] - FEE for r in rows]
    n = len(net)
    win = sum(1 for v in net if v > 0) / n * 100
    med = sorted(net)[n // 2]
    hold = sum(r["exit_day"] for r in rows) / n
    return {"n": n, "win": win, "mean": sum(net) / n, "med": med, "hold": hold}


def sim(rows, cal):
    import importlib.util
    spec = importlib.util.spec_from_file_location("cs", os.path.join(BASE, "scripts", "capital_sim.py"))
    cs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cs)
    df = pd.DataFrame(rows).rename(columns={"entry_date": "entry_date"})
    months = len(cal) / 21.0
    conc = max(1.0, (len(df) / months) * float(df["exit_day"].mean()) / 21.0)
    slots = round(max(3.0, min(conc, SLOT_CAP)), 2)
    m, eq, _ = cs.simulate2(df, cal, 100000.0, 0.0, 1.0 / slots, FEE / 100)
    return {"total": m["总收益率%"], "cagr": m["年化%"], "dd": m["最大回撤%"],
            "slots": slots, "taken": m["笔数"], "skip": m["跳过"]}


def main():
    argv = sys.argv[1:]
    d1score = "--d1score" in argv
    ns = [3, 5, 8, 10]
    if "--top" in argv:
        ns = [int(x) for x in argv[argv.index("--top") + 1:] if x.isdigit()]

    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = sorted({r["date"] for r in csv.DictReader(f) if r.get("date")})

    pools = load_pools()
    byday = defaultdict(list)
    for st in ORDER:
        for r in pools[st]:
            if r.get("d") in set(cal) and r.get("ex") is not None:
                byday[r["d"]].append((st, r))

    tag = "D1 加评分" if d1score else "D1 无评分（全同分→按价格降序）"
    print(f"轮转取法 · {tag} · 优先级 {' → '.join(ORDER)}")
    print(f"{'N':>3}{'条数':>8}{'净胜率':>9}{'净均值':>9}{'中位':>8}{'持有':>7}"
          f"{'资金总':>10}{'年化':>8}{'回撤':>8}{'槽位':>7}{'跳过':>7}  来源Top4")
    for n in ns:
        rows = build(byday, cal, n, d1score)
        s = stats(rows)
        f = sim(rows, cal)
        cnt = defaultdict(int)
        for r in rows:
            cnt[r["src"]] += 1
        top = " ".join(f"{k}{v/len(rows)*100:.0f}%" for k, v in
                       sorted(cnt.items(), key=lambda x: -x[1])[:4])
        print(f"{n:>3}{s['n']:>8,}{s['win']:>8.2f}%{s['mean']:>+8.3f}%{s['med']:>+7.2f}%"
              f"{s['hold']:>6.1f}日{f['total']:>+9.1f}%{f['cagr']:>7.2f}%{f['dd']:>7.1f}%"
              f"{f['slots']:>7.1f}{f['skip']:>7,}  {top}")

    if not d1score:
        print("\n各策略在轮转里的实际占比（N=3 / 10）：")
        for n in (3, 10):
            rows = build(byday, cal, n, False)
            cnt = defaultdict(int)
            for r in rows:
                cnt[r["src"]] += 1
            print(f"  N={n:<3}" + "  ".join(f"{k} {cnt[k]/len(rows)*100:.1f}%" for k in ORDER))


if __name__ == "__main__":
    main()
