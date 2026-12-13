# -*- coding: utf-8 -*-
"""把视频「末端放量踩踏=见顶」认知做成智能离场，增强 SMC 扫荡（三方融合验证）。

解决的问题：SMC 扫荡原版出场 +8%/-15%/30日 中，到期单 34.6%、净均值 −1.89%（负期望）——
"扫完没立刻反转"的单子持有到 30 日是亏的。视频讲末端放量=空头爆仓踩踏=见顶，
映射成日线：持仓期间出现「放量长上影」(vr≥阈值 且 上影/振幅≥阈值) → 判定冲高见顶 → 提前离场。

对比档：
  E0 基准：原版 +8%/-15%/30日
  E1 温和：vr≥1.5 且 上影≥0.3 → 次日开盘提前离场
  E2 标准：vr≥2.0 且 上影≥0.4 → 次日开盘提前离场
  E3 严格：vr≥2.5 且 上影≥0.5 → 次日开盘提前离场
  E4 积极：vr≥2.0 且 上影≥0.4 → 当日收盘提前离场（不等次日，更及时但略激进）

口径：入场=次日开盘(高开≥1%放弃)，成本0.3%，逐日先看止损止盈再看提前离场，同日双触按止损。
用法: python scripts/liquidity_exit_enhance.py [--limit N]
输出: output/流动性出场增强_对比.csv / output/流动性出场增强_明细.csv
"""
import argparse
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

COST, MAX_GAP = 0.3, 0.01
TP_PCT, SL_PCT, HOLD = 8.0, 15.0, 30
LOOKBACK, MIN_LOWER_SHADOW, MIN_VR = 20, 0.4, 1.2

CONFIGS = [
    dict(key="E0", vr=None, sh=None, mode=None,  desc="基准(+8/-15/30日)"),
    dict(key="E1", vr=1.5, sh=0.3, mode="next",  desc="温和放量踩踏·次日离场"),
    dict(key="E2", vr=2.0, sh=0.4, mode="next",  desc="标准放量踩踏·次日离场"),
    dict(key="E3", vr=2.5, sh=0.5, mode="next",  desc="严格放量踩踏·次日离场"),
    dict(key="E4", vr=2.0, sh=0.4, mode="same",  desc="标准放量踩踏·当日收盘离场"),
]


def exit_enhanced(j, entry, vr_th, sh_th, mode, hold,
                  Oa, Ha, La, Ca, Vra, Sha, dta):
    """逐日出场：止损 > 止盈 > 放量踩踏提前离场 > 到期。"""
    n = len(Ca)
    sl, tp = entry * (1 - SL_PCT / 100), entry * (1 + TP_PCT / 100)
    for m in range(j, min(j + hold, n)):
        if La[m] <= sl:
            px = Oa[m] if Oa[m] <= sl else sl
            return dict(ret=(px / entry - 1) * 100, day=m - j + 1, way="止损", date=dta[m])
        if Ha[m] >= tp:
            px = Oa[m] if Oa[m] >= tp else tp
            return dict(ret=(px / entry - 1) * 100, day=m - j + 1, way="止盈", date=dta[m])
        if vr_th is not None and np.isfinite(Vra[m]) and np.isfinite(Sha[m]):
            if Vra[m] >= vr_th and Sha[m] >= sh_th:
                if mode == "same":
                    return dict(ret=(Ca[m] / entry - 1) * 100, day=m - j + 1,
                                way="踩踏离场", date=dta[m])
                if m + 1 < n:
                    return dict(ret=(Oa[m + 1] / entry - 1) * 100, day=m - j + 2,
                                way="踩踏离场", date=dta[m + 1])
    if j + hold - 1 >= n:
        return dict(ret=(Ca[-1] / entry - 1) * 100, day=n - j, way="持有中", date=dta[-1])
    m = j + hold - 1
    return dict(ret=(Ca[m] / entry - 1) * 100, day=hold, way="到期", date=dta[m])


def summarize(rows, c):
    done = [r for r in rows if r["exit_way"] != "持有中"]
    if not done:
        return dict(档=c["key"], 增强=c["desc"], 信号=len(rows))
    net = np.array([r["net_ret"] for r in done])
    ways = pd.Series([r["exit_way"] for r in done])
    rob = net[np.abs(net) <= 25]
    return dict(档=c["key"], 增强=c["desc"], 信号=len(rows),
                净胜率=round((net > 0).mean() * 100, 2),
                净均值=round(net.mean(), 3),
                净中位=round(np.median(net), 3),
                稳健均值=round(rob.mean(), 3),
                平均天数=round(float(pd.Series([r["exit_day"] for r in done]).mean()), 1),
                止盈=round((ways == "止盈").mean() * 100, 1),
                止损=round((ways == "止损").mean() * 100, 1),
                踩踏=round((ways == "踩踏离场").mean() * 100, 1),
                到期=round((ways == "到期").mean() * 100, 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"].astype(str), univ["name"].fillna("")))
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    if args.limit:
        syms = syms[:args.limit]
    print(f"{len(syms)} 只 × {len(CONFIGS)} 档（放量踩踏离场增强）…", flush=True)

    acc = {c["key"]: [] for c in CONFIGS}
    t0 = time.time()
    for k, sym in enumerate(syms, 1):
        df = engine.load_bars(d.bars, sym)
        if df is None:
            continue
        try:
            dd = build(df, p)
        except Exception:  # noqa: BLE001
            continue
        if len(dd) < 160:
            continue
        C, O, H, L, V = dd["C"], dd["O"], dd["H"], dd["L"], dd["V"]
        rng = (H - L).replace(0, np.nan)
        lower_sh = (np.minimum(O, C) - L) / rng
        upper_sh = (H - np.maximum(O, C)) / rng
        vr = V / dd["VMA5"].replace(0, np.nan)
        prior_low = L.rolling(LOOKBACK).min().shift(1)
        dta = dd["date"].astype(str).to_numpy()
        ok = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
              & (~dd["excluded"].fillna(False)) & (dd["pct"] > -0.08) & (C > O)
              & (L < prior_low) & (C > prior_low)
              & (lower_sh >= MIN_LOWER_SHADOW) & (vr >= MIN_VR))
        idx = np.flatnonzero(np.asarray(ok.fillna(False), dtype=bool))
        if len(idx) == 0:
            continue
        Ca, Oa, Ha, La = (C.to_numpy(float), O.to_numpy(float),
                          H.to_numpy(float), L.to_numpy(float))
        Vra = vr.to_numpy(float)
        Sha = upper_sh.to_numpy(float)
        n = len(Ca)
        for i in idx:
            j = i + 1
            if j >= n:
                continue
            entry = Oa[j]
            if entry <= 0 or Oa[j] / Ca[i] - 1 >= MAX_GAP:
                continue
            for c in CONFIGS:
                ex = exit_enhanced(j, entry, c["vr"], c["sh"], c["mode"], HOLD,
                                   Oa, Ha, La, Ca, Vra, Sha, dta)
                acc[c["key"]].append(dict(
                    code=sym, name=names.get(sym, ""), date=dta[i], cfg=c["key"],
                    exit_way=ex["way"], exit_day=ex["day"], exit_ret=round(ex["ret"], 3),
                    net_ret=round(ex["ret"] - COST, 3), year=int(dta[i][:4])))
        if k % 1500 == 0:
            print(f"  {k}/{len(syms)} {time.time()-t0:.0f}s", flush=True)

    cmp = pd.DataFrame([summarize(acc[c["key"]], c) for c in CONFIGS])
    cmp.to_csv(os.path.join(d.output, "流动性出场增强_对比.csv"),
               index=False, encoding="utf-8-sig")
    print("\n=== 放量踩踏离场增强对比（净口径）===")
    print(cmp.to_string(index=False), flush=True)

    det = pd.concat([pd.DataFrame(acc[c["key"]]) for c in CONFIGS if acc[c["key"]]],
                    ignore_index=True)
    det.to_csv(os.path.join(d.output, "流动性出场增强_明细.csv"),
               index=False, encoding="utf-8-sig")
    print(f"\n明细 {len(det)} 条 -> output/流动性出场增强_明细.csv", flush=True)


if __name__ == "__main__":
    main()
