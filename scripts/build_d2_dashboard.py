# -*- coding: utf-8 -*-
"""把 D2（MA60 缠绕）信号表转成看板数据：dashboard/data/signals_d2.js

D2 的 build_d2_ma60_hug.py 只算信号和出场结果，没有「入场后每日收益路径」，
看板要画 K 线覆盖框、要高亮「第几日出场的那个格子」，必须有 r0~r30。

本脚本按 signals_daily.js 的同一套字段口径补齐：
  r0   = 入场日收盘相对入场价（开盘价）的收益
  r1~  = 入场后第 N 个交易日收盘相对入场价
  hd   = 从入场日到数据最新的交易日数
  exd  = 第几个交易日出场（前端用 exd-1 定位高亮格）

用法: python scripts/build_d2_dashboard.py [CSV文件名]
默认读 output/D2_MA60缠绕_信号.csv
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import engine, profiles  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HS = list(range(31))          # r0 ~ r30


def main():
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    src = sys.argv[1] if len(sys.argv) > 1 else "D2_MA60缠绕_信号.csv"
    src_path = src if os.path.isabs(src) else os.path.join(d.output, src)
    sig = pd.read_csv(src_path, dtype={"code": str})
    print(f"读入 {len(sig):,} 条信号 / {sig['code'].nunique():,} 只股票  ({os.path.basename(src_path)})",
          flush=True)

    # 股票名称
    names = {}
    try:
        univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
        for r in univ.itertuples():
            nm = getattr(r, "name", None) or getattr(r, "company", None)
            if nm and str(nm) != "nan":
                names[str(r.symbol)] = str(nm)
    except Exception as e:  # noqa: BLE001
        print("  universe 名称读取失败，用代码代替:", e)

    out = []
    miss = 0
    t0 = time.time()
    for k, (code, g) in enumerate(sig.groupby("code", sort=False), 1):
        df = engine.load_bars(d.bars, code)
        if df is None:
            miss += len(g)
            continue
        try:
            dd = build(df, p)
        except Exception:  # noqa: BLE001
            miss += len(g)
            continue
        if len(dd) < 2:
            miss += len(g)
            continue
        C = dd["C"].to_numpy(float)
        O = dd["O"].to_numpy(float)
        H = dd["H"].to_numpy(float)
        L = dd["L"].to_numpy(float)
        V = dd["V"].to_numpy(float)
        dates = dd["date"].astype(str).to_numpy()
        n = len(C)
        idx = {dt: i for i, dt in enumerate(dates)}
        vma5 = pd.Series(V).rolling(5).mean().to_numpy()
        ma60 = pd.Series(C).rolling(60).mean().to_numpy()
        tr = np.maximum(H - L, np.maximum(np.abs(H - np.roll(C, 1)), np.abs(L - np.roll(C, 1))))
        atr20 = pd.Series(tr).rolling(20).mean().to_numpy()
        adv20 = getattr(dd, "adv20", None)
        adv20 = adv20.to_numpy(float) if adv20 is not None else np.full(n, np.nan)

        for r in g.itertuples():
            j = idx.get(str(r.entry_date))
            if j is None or j >= n:
                miss += 1
                continue
            entry = float(r.entry)
            if not np.isfinite(entry) or entry <= 0:
                miss += 1
                continue
            avail = n - 1 - j
            rec = {
                "c": code, "n": names.get(code, code), "b": "",
                "d": str(r.date), "e": str(r.entry_date),
                "cl": round(float(r.close), 2), "en": round(entry, 3),
                "rn": round(float(C[-1] / entry - 1) * 100, 2),
                "hd": int(avail + 1),
                "ex": None if pd.isna(r.exit_ret) else round(float(r.exit_ret), 2),
                "exd": None if pd.isna(r.exit_day) else int(r.exit_day),
                "exw": str(r.exit_way),
                "exdt": "" if pd.isna(r.exit_date) else str(r.exit_date),
                "tpp": round(float(r.tp_pct), 2),
                "slp": round(float(r.sl_pct), 2),
                "tpx": round(float(r.tp), 3), "slx": round(float(r.sl), 3),
                "stg": "d2", "s": round(float(r.score), 1),
                "p": "D2缠绕", "pa": "D2缠绕",
                "pc": round(float(C[j] / C[j - 1] - 1) * 100, 2) if j > 0 else 0.0,
                "vr": round(float(r.vr), 2) if pd.notna(r.vr) else 0.0,
                "at": round(float(atr20[j] / C[j] * 100), 2)
                      if np.isfinite(atr20[j]) and C[j] > 0 else 0.0,
                "ad": round(float(adv20[j] / 1e6), 1) if np.isfinite(adv20[j]) else 0.0,
                "dm": round(float(r.dev), 2), "g6": round(float(r.r60), 2),
                "tp": "D2缠绕",
            }
            for h in HS:
                rec[f"r{h}"] = (round(float(C[j + h] / entry - 1) * 100, 2)
                                if h <= avail else None)
            out.append(rec)
        if k % 300 == 0:
            print(f"  {k}/{sig['code'].nunique()} 只  已生成 {len(out):,} 条  "
                  f"{time.time() - t0:.0f}s", flush=True)

    if not out:
        print("没有可输出记录")
        return

    js = os.path.join(d.base, "dashboard", "data", "signals_d2.js")
    with open(js, "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_D2=")
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    done = [x for x in out if x["ex"] is not None and x["exw"] != "持有中"]
    win = sum(1 for x in done if x["ex"] > 0)
    print(f"\n输出 {js}")
    print(f"  {len(out):,} 条 · {len({x['c'] for x in out}):,} 只 · "
          f"{len({x['d'] for x in out}):,} 天 · 跳过 {miss} 条")
    print(f"  胜率 {win / max(len(done), 1) * 100:.1f}%  均值 "
          f"{np.mean([x['ex'] for x in done]):+.2f}%  文件 "
          f"{os.path.getsize(js) / 1e6:.1f} MB  耗时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
