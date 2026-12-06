# -*- coding: utf-8 -*-
"""D1 该不该加评分？ + 取法/N 的完整矩阵（2026-12-05）。

两件事：
A. D1 评分的「信息量」体检
   · D1 单策略内部按 d1_score 分五档，看净胜率/净均值是否单调；
   · 再按三个时间段（2006-2013 / 2014-2019 / 2020-2026）分别看，
     若只有某一段有效 → 过拟合，不要上线。
B. 取法 × D1评分 × N 的矩阵
   · 线性优先：按档位一次取满 N 只（线上现在的做法）
   · 轮转：每级先取 1 只，转圈到 N 只（用户提的变形）
   · 各跑 N=3/5/8/10，D1 评分开/关

用法：python scripts/d1_score_check.py
"""
import io
import json
import os
import sys
import importlib.util
from collections import defaultdict

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))

import combo_rotate_test as RT  # noqa: E402

DATA = RT.DATA
OUT = RT.OUT
FEE = RT.FEE
ORDER = RT.ORDER
NAME = RT.NAME
d1_score = RT.d1_score


def read_js(name):
    with io.open(os.path.join(DATA, name + ".js"), encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


# ------------------------------------------------------------------ A. 评分体检
def audit_score():
    d1 = [r for r in read_js("signals_d1") if r.get("ex") is not None]
    print(f"D1 全样本 {len(d1):,} 条   {min(r['d'] for r in d1)} ~ {max(r['d'] for r in d1)}")
    for r in d1:
        r["_sc"] = d1_score(r)
        r["_net"] = float(r["ex"]) - FEE

    def bucket(rows, label):
        rows = sorted(rows, key=lambda r: r["_sc"])
        k = len(rows) // 5
        print(f"  {label:<14}" + "".join(f"{'Q%d' % (i + 1):>16}" for i in range(5)))
        line_w, line_m = "    净胜率      ", "    净均值      "
        for i in range(5):
            part = rows[i * k:(i + 1) * k] if i < 4 else rows[4 * k:]
            w = sum(1 for r in part if r["_net"] > 0) / len(part) * 100
            m = sum(r["_net"] for r in part) / len(part)
            line_w += f"{w:>15.2f}%"
            line_m += f"{m:>+15.3f}%"
        print(line_w)
        print(line_m)

    print("\n[A1] 全样本按 D1 评分五等分（Q1 低分 → Q5 高分）：")
    bucket(d1, "全样本")

    print("\n[A2] 分段检验（同一评分口径，各段独立五等分）：")
    segs = [("2006-2013", "2006", "2014"), ("2014-2019", "2014", "2020"), ("2020-2026", "2020", "2027")]
    for lab, a, b in segs:
        part = [r for r in d1 if a <= r["d"][:4] < b]
        if len(part) < 500:
            continue
        print(f" [{lab}] {len(part):,} 条")
        bucket(part, lab)

    print("\n[A3] 只看头尾差（Q5 − Q1，净均值）：正＝评分有效，负＝反向")
    for lab, a, b in [("全样本", "0", "9")] + [(s[0], s[1], s[2]) for s in segs]:
        part = [r for r in d1 if a <= r["d"][:4] < b] if lab != "全样本" else d1
        rows = sorted(part, key=lambda r: r["_sc"])
        k = len(rows) // 5
        q1 = rows[:k]
        q5 = rows[-k:]
        m1 = sum(r["_net"] for r in q1) / len(q1)
        m5 = sum(r["_net"] for r in q5) / len(q5)
        w1 = sum(1 for r in q1 if r["_net"] > 0) / len(q1) * 100
        w5 = sum(1 for r in q5 if r["_net"] > 0) / len(q5) * 100
        print(f"  {lab:<12}Q1 {w1:5.2f}%/{m1:+.3f}%   Q5 {w5:5.2f}%/{m5:+.3f}%   "
              f"差 {m5 - m1:+.3f}pp")


# ------------------------------------------------------------------ B. 取法矩阵
TIER = {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5}


def load_byday():
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = sorted({r["date"] for r in csv_reader(f)})
    pools = RT.load_pools()
    byday = defaultdict(list)
    for st in ORDER:
        for r in pools[st]:
            if r.get("d") in set(cal) and r.get("ex") is not None:
                byday[r["d"]].append((st, r))
    return byday, cal


def csv_reader(f):
    import csv
    for r in csv.DictReader(f):
        if r.get("date"):
            yield r


def sort_pools(byday, d1score):
    pools = {}
    for day, items in byday.items():
        per = defaultdict(list)
        for st, r in items:
            per[st].append(r)
        for st, lst in per.items():
            if st == "D1" and d1score:
                key = lambda r: (-d1_score(r), -float(r.get("en") or 0))  # noqa: E731
            else:
                key = lambda r: (-float(r.get("s") or 0), -float(r.get("en") or 0))  # noqa: E731
            pools[(day, st)] = sorted(lst, key=key)
    return pools


_D1S = False


def pick_linear(day, n, pools):
    """线性优先：全池按 (档位, 分数降序, 价格降序) 一次排序取前 N。
    D1/D2 同档 0 → 实际是 D2 的分数（23~88）永远压过 D1 的 0，等于 D2 严格优先。"""
    bag = []
    for st in ORDER:
        for r in pools.get((day, st), []):
            sc = d1_score(r) if (st == "D1" and _D1S) else float(r.get("s") or 0)
            bag.append((TIER[st], -sc, -float(r.get("en") or 0), st, r))
    bag.sort(key=lambda x: x[:4])
    return [(st, r) for _, _, _, st, r in bag[:n]]


def rows_of(byday, cal, n, d1score, mode):
    global _D1S
    _D1S = d1score
    pools = sort_pools(byday, d1score)
    rows = []
    for day in sorted(byday):
        picked = RT.pick_rotate(byday, day, n, pools) if mode == "rotate" else pick_linear(day, n, pools)
        for st, r in picked:
            if r.get("en") is None or r.get("ex") is None or r.get("exd") is None:
                continue
            rec = {"src": st, "code": r["c"], "date": r["d"], "entry_date": r["e"],
                   "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
            for k in range(1, 31):
                rec["d%d" % k] = r.get("r%d" % k)
            rows.append(rec)
    return rows


def era_split(rows):
    segs = [("2006-2013", "2006", "2014"), ("2014-2019", "2014", "2020"), ("2020-2026", "2020", "2027")]
    out = []
    for lab, a, b in segs:
        part = [r for r in rows if a <= r["date"][:4] < b]
        if not part:
            out.append((lab, 0, 0.0, 0.0))
            continue
        net = [r["exit_ret"] - FEE for r in part]
        out.append((lab, len(part), sum(1 for v in net if v > 0) / len(net) * 100,
                    sum(net) / len(net)))
    return out


def main():
    audit_score()

    byday, cal = load_byday()
    print("\n" + "=" * 100)
    print("[B] 取法 × D1评分 × N（净胜率已扣 0.3% 双边）")
    print(f"{'取法':<6}{'D1评分':<8}{'N':>3}{'条数':>8}{'净胜率':>9}{'净均值':>9}"
          f"{'资金总':>10}{'年化':>8}{'回撤':>8}{'D1占比':>8}{'D2占比':>8}")
    cache = {}
    for mode, mlab in [("linear", "线性"), ("rotate", "轮转")]:
        for d1s in (False, True):
            for n in (3, 5, 8, 10):
                rows = rows_of(byday, cal, n, d1s, mode)
                cache[(mode, d1s, n)] = rows
                s = RT.stats(rows)
                f = RT.sim(rows, cal)
                d1p = sum(1 for r in rows if r["src"] == "D1") / len(rows) * 100
                d2p = sum(1 for r in rows if r["src"] == "D2") / len(rows) * 100
                print(f"{mlab:<6}{'有' if d1s else '无':<8}{n:>3}{s['n']:>8,}{s['win']:>8.2f}%"
                      f"{s['mean']:>+8.3f}%{f['total']:>+9.1f}%{f['cagr']:>7.2f}%"
                      f"{f['dd']:>7.1f}%{d1p:>7.1f}%{d2p:>7.1f}%")

    print("\n[C] 分时代稳健性（N=3）：评分带来的增益是不是只在某一段？")
    print(f"{'配置':<26}{'段':<12}{'条数':>8}{'净胜率':>9}{'净均值':>9}")
    for lab, key in [("轮转 无评分", ("rotate", False, 3)),
                     ("轮转 有评分", ("rotate", True, 3)),
                     ("线性 无评分", ("linear", False, 3)),
                     ("线性 有评分", ("linear", True, 3))]:
        for era, n, w, m in era_split(cache[key]):
            print(f"{lab:<26}{era:<12}{n:>8,}{w:>8.2f}%{m:>+8.3f}%")
        print()


if __name__ == "__main__":
    main()
