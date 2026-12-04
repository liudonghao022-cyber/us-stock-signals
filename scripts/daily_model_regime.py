# -*- coding: utf-8 -*-
"""模型版每日精选：加市场分档（强市 3 / 弱市 1 / 弱市 0），比较年化与回撤。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib.paths import mdirs  # noqa: E402

PCT, COST, INIT = float(os.environ.get("SIZE", "0.03")), 0.0005, 100_000.0


def sim(tr, cal):
    pos = {x: i for i, x in enumerate(cal)}
    by = {}
    for t in tr.itertuples():
        i = pos.get(t.entry_date)
        if i is not None:
            by.setdefault(i, []).append(t)
    cash, opens, last = INIT, [], INIT
    eq = np.zeros(len(cal)); used = np.zeros(len(cal))
    for day in range(len(cal)):
        keep = []
        for o in opens:
            if o["xi"] <= day:
                cash += o["value"] * (1 + o["r"] / 100) * (1 - COST)
            else:
                keep.append(o)
        opens = keep
        for t in by.get(day, []):
            b = last * PCT
            if cash < b:
                continue
            cash -= b * (1 + COST)
            opens.append({"xi": min(day + int(t.exit_day), len(cal) - 1), "value": b,
                          "r": t.exit_ret, "path": t.path, "t0": day})
        val = 0.0
        for o in opens:
            k = min(day - o["t0"] - 1, len(o["path"]) - 1)
            val += o["value"] * (1 + (o["path"][k] if k >= 0 else 0) / 100)
        eq[day] = cash + val
        used[day] = sum(o["value"] for o in opens)
        last = eq[day]
    dd = (eq / np.maximum.accumulate(eq) - 1).min() * 100
    yrs = len(cal) / 252
    return ((eq[-1] / INIT) ** (1 / yrs) - 1) * 100, dd, (used / eq).mean() * 100


def main():
    d = mdirs("美股", create=True)
    p = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
    p["date"] = p["date"].astype(str); p["entry_date"] = p["entry_date"].astype(str)
    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    ew = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    ok = dict(zip(ew["date"], ew["ok"].astype(bool)))
    p["weak"] = ~p["date"].map(lambda x: ok.get(x, False))

    # 路径用于逐日盯市
    paths = pd.read_csv(os.path.join(d.output, "每日精选_持仓路径.csv"), dtype={"code": str})
    paths["date"] = paths["date"].astype(str)
    p = p.merge(paths[["code", "date"] + [f"d{i}" for i in range(1, 31)]], on=["code", "date"], how="left")
    p["path"] = p[[f"d{i}" for i in range(1, 31)]].apply(lambda r: [x for x in r if pd.notna(x)], axis=1)

    rows = []
    for name, n_weak, n_strong in (("强3/弱3", 3, 3), ("强3/弱1", 1, 3), ("强3/弱0", 0, 3)):
        sel = []
        for dt, g in p.groupby("date"):
            n = n_weak if bool(g["weak"].iloc[0]) else n_strong
            sel.append(g.sort_values("score", ascending=False).head(n))
        tr = pd.concat(sel)
        cagr, dd, expo = sim(tr, cal)
        v = tr["exit_ret"]
        rows.append({"档位": name, "笔数": len(tr), "覆盖%": round(tr["date"].nunique() / p["date"].nunique() * 100, 1),
                     "日均": round(len(tr) / p["date"].nunique(), 2),
                     "胜率%": round((v > 0).mean() * 100, 1), "均值%": round(v.mean(), 3),
                     "年化%": round(cagr, 2), "回撤%": round(dd, 1), "平均敞口%": round(expo, 1)})
    tab = pd.DataFrame(rows)
    tab.to_csv(os.path.join(d.output, "每日精选_模型_分档.csv"), index=False, encoding="utf-8-sig")
    print(tab.to_string(index=False))


if __name__ == "__main__":
    main()
