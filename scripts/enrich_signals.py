# -*- coding: utf-8 -*-
"""补全看板行的「当日涨幅、ATR20、距MA60、60日涨幅、触发形态」与 r0~r30 持有期收益。

2026-12-04：FILES 补上 signals_combo.js。此前高胜率组合里 D2 来源的
14,116 条没有任何持仓路径（源 CSV 只有 exit_ret），表格 0日%~30日% 全空。
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HS = list(range(31))
FILES = [("signals.js", "window.__SIGNALS="), ("signals_k6.js", "window.__SIGNALS_K6="),
         ("signals_d1.js", "window.__SIGNALS_D1="),
         ("signals_combo.js", "window.__SIGNALS_COMBO=")]


def main():
    d = mdirs("美股", create=True)
    DD = os.path.join(d.base, "dashboard", "data")
    for fn, key in FILES:
        p = os.path.join(DD, fn)
        if not os.path.exists(p):
            continue
        arr = json.loads(io.open(p, encoding="utf-8").read()[len(key):].rstrip(";"))
        cache = {}
        miss = 0
        for r in arr:
            code = r["c"]
            if code not in cache:
                b = engine.load_bars(d.bars, code)
                if b is None:
                    cache[code] = None
                else:
                    ratio = (b["adjclose"] / b["close"]).to_numpy(float)
                    C = b["adjclose"].to_numpy(float)
                    O = b["open"].to_numpy(float) * ratio
                    H = b["high"].to_numpy(float) * ratio
                    L = b["low"].to_numpy(float) * ratio
                    ma60 = pd.Series(C).rolling(60).mean().to_numpy()
                    tr = np.maximum(H - L, np.maximum(np.abs(H - np.roll(C, 1)),
                                                      np.abs(L - np.roll(C, 1))))
                    atr20 = pd.Series(tr).rolling(20).mean().to_numpy()
                    cache[code] = {"ratio": ratio, "C": C, "O": O, "ma60": ma60, "atr20": atr20,
                                   "idx": {dt: i for i, dt in enumerate(b["date"].astype(str))}}
            st = cache[code]
            if st is None:
                miss += 1
                continue
            i = st["idx"].get(r["d"])
            if i is None:
                miss += 1
                continue
            C = st["C"]
            if i > 0:
                r["pc"] = round(float(C[i] / C[i - 1] - 1) * 100, 2)
            if np.isfinite(st["atr20"][i]) and C[i] > 0:
                r["at"] = round(float(st["atr20"][i] / C[i] * 100), 2)
            if np.isfinite(st["ma60"][i]) and st["ma60"][i] > 0:
                r["dm"] = round(float(C[i] / st["ma60"][i] - 1) * 100, 2)
            if i >= 60:
                r["g6"] = round(float(C[i] / C[i - 60] - 1) * 100, 2)
            if not r.get("tp"):
                r["tp"] = r.get("pa") or r.get("p") or ""
            # 建仓日优先用行里的 e（停牌时可能不是 i+1）
            j = st["idx"].get(str(r.get("e") or ""), i + 1)
            n = len(C)
            if j >= n:
                continue
            # 建仓价统一用「复权开盘价」：行里的 en 有的存原始价（V3/K6），
            # 有的已存复权价（D1），再乘一次复权比会把 CLM 这类拆过股的收益放大几十倍。
            entry = float(st["O"][j])
            if not (entry > 0):
                continue
            for h in HS:
                r[f"r{h}"] = round(float(C[j + h] / entry - 1) * 100, 2) if h <= n - 1 - j else None
        io.open(p, "w", encoding="utf-8").write(key + json.dumps(arr, ensure_ascii=False,
                                                                separators=(",", ":")) + ";")
        print(f"{fn}: {len(arr)} 条，未找到 {miss}")


if __name__ == "__main__":
    main()
