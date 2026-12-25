# -*- coding: utf-8 -*-
"""筹码分布研究（第 1 步）：给高胜率组合（combo）的每条信号算筹码指标，落盘 CSV。

输入：dashboard/data/signals_combo.js + data/bars/{code}.csv.gz
输出：output/筹码分布_combo_指标.csv

指标说明（lib/chip_dist.py）：
  chip_n_peaks      显著峰数量（1=单峰，2=双峰，3+=多峰）
  chip_main_share   主峰筹码占比
  chip_main_dist    现价相对主峰：现价/主峰价 - 1（正=现价在主峰上方）
  chip_width90/70   90% / 70% 筹码所在价格区间宽度 ÷ 现价（越小越密集）
  chip_below        获利盘比例（现价及以下的筹码占比）
  chip_hhi          筹码集中度 HHI（Σshare²，越大越集中）
  chip_up_near_dist 现价上方最近一个显著峰的距离（无则空）
  chip_up_near_share 该上方峰的筹码占比
  chip_nearest_gap  相邻两峰最近间距 ÷ 现价
  chip_cover90_up   现价 ÷ 90% 成本上沿 - 1（>0 表示站上 90% 筹码区间）
  chip_cover90_dn   现价 ÷ 90% 成本下沿 - 1
  chip_peak_prices  各峰价格（复权口径，JSON）
  chip_peak_shares  各峰占比（JSON）

用法：python scripts/chip_study.py
"""
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.chip_dist import calc_for_stock  # noqa: E402

SIG = os.path.join(BASE, "dashboard", "data", "signals_combo.js")
BARS = os.path.join(BASE, "data", "bars")
OUT = os.path.join(BASE, "output", "筹码分布_combo_指标.csv")


def read_js(path):
    s = io.open(path, encoding="utf-8").read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def main():
    sigs = read_js(SIG)
    by_code = {}
    for r in sigs:
        by_code.setdefault(str(r["c"]), []).append(r)

    rows = []
    missing = 0
    t0 = time.time()
    for n, (code, rs) in enumerate(sorted(by_code.items()), 1):
        p = os.path.join(BARS, code + ".csv.gz")
        if not os.path.exists(p):
            missing += len(rs)
            continue
        df = pd.read_csv(p, usecols=["date", "high", "low", "close", "volume", "adjclose"])
        dates = [str(r["d"]) for r in rs]
        res = calc_for_stock(df, dates)
        for r in rs:
            x = res.get(str(r["d"]))
            if x is None:
                missing += 1
                continue
            row = {
                "date": r["d"], "entry_date": r.get("e", ""), "code": code,
                "name": r.get("n", ""), "stg": r.get("stg", ""),
                "ex": r.get("ex"), "cl": r.get("cl"), "en": r.get("en"),
                "exd": r.get("exd"), "exw": r.get("exw", ""),
            }
            for k, v in x.items():
                if k in ("chip_peak_prices", "chip_peak_shares"):
                    row[k] = json.dumps(v, ensure_ascii=False)
                else:
                    row[k] = v
            rows.append(row)
        if n % 200 == 0:
            print(f"  {n}/{len(by_code)} 只  {len(rows)} 条  {time.time() - t0:.0f}s", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"完成：{len(out)} 条，缺失 {missing}，耗时 {time.time() - t0:.0f}s → {OUT}")


if __name__ == "__main__":
    main()
