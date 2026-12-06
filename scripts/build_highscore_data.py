# -*- coding: utf-8 -*-
"""生成看板「高分策略」板块数据 dashboard/data/highscore.js。

四块内容：
  1) N=3/5/8/10 对照（线上逻辑：不加 D1 评分、线性取法）
  2) D1 评分五分位体检（全样本 + 三段分时代）
  3) 取法对照：线性 vs 轮转，D1 评分开/关
  4) 分年净胜率

口径与看板其他面板一致：
  净胜率 = 扣 0.3% 双边后 > 0 的占比
  账户资金 = 10 万本金 / 40 槽 / 每笔 = 净值 × 1/40 / 逐日盯市 / 扣 0.3%
  备本金  = 备足峰值占用 / 每笔固定 $10,000 / 不扣成本

用法：python scripts/build_highscore_data.py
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

import combo_rotate_test as RT          # noqa: E402
import combo_n_compare as CN            # noqa: E402
import d1_score_check as DS             # noqa: E402

DD = os.path.join(BASE, "dashboard", "data")


def pct(rows, fee=0.3):
    net = [r["exit_ret"] - fee for r in rows]
    gross = [r["exit_ret"] for r in rows]
    return {
        "trades": len(rows),
        "gwin": round(sum(1 for v in gross if v > 0) / len(gross) * 100, 2),
        "win": round(sum(1 for v in net if v > 0) / len(net) * 100, 2),
        "mean": round(sum(net) / len(net), 3),
        "med": round(sorted(net)[len(net) // 2], 2),
        "hold": round(sum(r["exit_day"] for r in rows) / len(rows), 1),
    }


def shares(rows):
    cnt = defaultdict(int)
    for r in rows:
        cnt[r["src"]] += 1
    return {k: round(cnt[k] / len(rows) * 100, 1) for k in RT.ORDER}


def main():
    byday, cal = CN.load_byday()
    d1_all = [r for r in RT.read_js("signals_d1") if r.get("ex") is not None]

    # ---------------------------------------------------------- 1) N 对照
    nrows = []
    cache = {}
    for n in (3, 5, 8, 10):
        rows = CN.rows_online(byday, n)
        cache[n] = rows
        s = pct(rows)
        df = pd.DataFrame(rows)
        a = CN.cap_account(df, cal)
        b, need = CN.cap_reserve(df, cal)
        sh = shares(rows)
        nrows.append({
            "n": n, **s,
            "d2": sh["D2"], "d1": sh["D1"], "v3": sh["V3"],
            "k7": sh["K7"], "daily": sh["DAILY"], "rebound": sh["REBOUND"],
            "total": round(a["总收益率%"], 1), "cagr": round(a["年化%"], 2),
            "dd": round(a["最大回撤%"], 1),
            "skip": round(a["跳过"] / max(1, a["跳过"] + a["笔数"]) * 100, 1),
            "need": round(need, 0), "rcagr": round(b["年化%"], 2), "rdd": round(b["最大回撤%"], 1),
        })
        print(f"N={n}: {s['trades']:,} 笔 净胜率 {s['win']}% 资金 {a['总收益率%']:+.1f}% 跳过 {a['跳过']}")

    # ---------------------------------------------------------- 2) D1 五分位
    for r in d1_all:
        r["_sc"] = DS.d1_score(r)
        r["_net"] = float(r["ex"]) - 0.3

    def quint(rows):
        rows = sorted(rows, key=lambda r: r["_sc"])
        k = len(rows) // 5
        out = []
        for i in range(5):
            part = rows[i * k:(i + 1) * k] if i < 4 else rows[4 * k:]
            net = [r["_net"] for r in part]
            out.append({"q": f"Q{i + 1}", "n": len(part),
                        "win": round(sum(1 for v in net if v > 0) / len(net) * 100, 2),
                        "mean": round(sum(net) / len(net), 3),
                        "lo": round(min(r["_sc"] for r in part), 1),
                        "hi": round(max(r["_sc"] for r in part), 1)})
        return out

    d1q = quint(d1_all)
    eras = [("2006-2013", "2006", "2014"), ("2014-2019", "2014", "2020"), ("2020-2026", "2020", "2027")]
    d1q_era = []
    for lab, a, b in eras:
        part = [r for r in d1_all if a <= r["d"][:4] < b]
        d1q_era.append({"era": lab, "n": len(part), "q": quint(part)})
    print("D1 五分位:", [(x["q"], x["win"], x["mean"]) for x in d1q])

    # ---------------------------------------------------------- 3) 取法对照
    mode_rows = []

    def add_mode(lab, rows):
        s = pct(rows)
        df = pd.DataFrame(rows)
        a = CN.cap_account(df, cal)
        mode_rows.append({"mode": lab, **s, "total": round(a["总收益率%"], 1),
                          "cagr": round(a["年化%"], 2), "dd": round(a["最大回撤%"], 1),
                          "skip": round(a["跳过"] / max(1, a["跳过"] + a["笔数"]) * 100, 1),
                          "d1": shares(rows)["D1"]})

    add_mode("线性·线上", cache[3])
    add_mode("线性·D1评分(越级)", DS.rows_of(byday, cal, 3, True, "linear"))
    DS.TIER["D1"] = 0.5
    add_mode("线性·D1评分(不越级)", DS.rows_of(byday, cal, 3, True, "linear"))
    DS.TIER["D1"] = 0
    add_mode("轮转·无评分", RT.build(byday, cal, 3, False))
    add_mode("轮转·D1评分", RT.build(byday, cal, 3, True))
    for m in mode_rows:
        print(f"{m['mode']:<18} 净胜率 {m['win']}% 资金 {m['total']}%")

    # ---------------------------------------------------------- 4) 分年
    years = sorted({r["date"][:4] for rows in cache.values() for r in rows})
    yrows = []
    for y in years:
        rec = {"y": y}
        for n in (3, 5, 8, 10):
            sub = [r["exit_ret"] - 0.3 for r in cache[n] if r["date"][:4] == y]
            rec[f"n{n}"] = round(sum(1 for v in sub if v > 0) / len(sub) * 100, 1) if sub else None
        yrows.append(rec)

    payload = {
        "gen": "2026-12-05 14:05",
        "cal": {"start": cal[0], "end": cal[-1], "days": len(cal)},
        "fee": 0.3,
        "n": nrows,
        "d1q": d1q,
        "d1qEra": d1q_era,
        "mode": mode_rows,
        "year": yrows,
    }
    p = os.path.join(DD, "highscore.js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__HIGHSCORE=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"\n已写入 {p}  ({os.path.getsize(p) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
