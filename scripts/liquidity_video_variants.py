# -*- coding: utf-8 -*-
"""视频真实机制 vs SMC扫荡 · 对照回测（日线代理，勿当交易信号）

用户提供的「易天循谈交易(本拓投资)」10-30 直播文字整理，核心机制：
  1) 挂单即流动性：价格走到哪里取决于该价位有没有对手盘挂单。
  2) 缺口 = 流动性真空：上涨途中的缺口是空头被打干净、该区域没有卖单，
     "几手买单就能推上去" → 真空缺口后价格易延续（且**不需要放量**）。
  3) 末端放量 = 空头爆仓平仓 + 突破单 + 踩踏，不是主力进场 → 见顶/见底反转。
  4) 支撑阻力是结果不是原因，撤掉供给价格直接跳空。
作者边界：MT4 零售外汇/CFD 盘口微观结构；股票期货集中撮合、中长期不完全适用；
"价值改变不了"，短期报价只影响节奏；视频标注"仅作行业动态分享，不构成投资引导"。

本脚本把这些**盘口机制**映射为**日线 OHLCV 代理**（本地无 DOM/分钟数据），
目的是检验"视频机制在日线上是否留下统计痕迹"，并与上一版 SMC 扫荡同场对比。
若某档有效，也只是间接映射，不等于视频观点被验证，更不构成交易信号。

档位：
  V1 缺口延续(做多)       L>H.shift(1) 真跳空 + 收阳，量能不限
  V2 缺口真空缩量(做多)   V1 + vr<=0.9  ← 视频"几手就能推"的代理
  V3 缺口放量(做多)       V1 + vr>=1.2  ← 传统突破口径对照
  V4 末端放量见底(做多)   20日跌幅<=-12% + vr>=2.0 + 下影>=0.4 + 收阳
  V5 SMC扫荡(做多,基准)   前20日低被刺破+收复+下影0.4+vr1.2（上一版 A 档）
  V6 末端放量见顶(做空)   20日涨幅>=+15% + vr>=2.0 + 上影>=0.4 + 收阴（验证性）

入场：次日开盘；做多多头高开>=1%放弃，做空低开<=-1%放弃（与系统一致）。
出场：±档 +8% 止盈 / -15% 止损 / 30 日；同日双触按止损。做空镜像。
净口径 = 毛收益 - 0.3%（双边成本）。

用法: python scripts/liquidity_video_variants.py [--limit N]
输出: output/流动性视频机制_参数对比.csv / output/流动性视频机制_分年.csv
      output/流动性视频机制_信号.csv（各档明细合并，cfg 列标档）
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

COST = 0.3
MAX_GAP = 0.01
TP_PCT, SL_PCT, HOLD = 8.0, 15.0, 30

CONFIGS = [
    dict(key="V1", side="long",  kind="gap",   vr_lo=None, vr_hi=None, desc="缺口延续(不限量)"),
    dict(key="V2", side="long",  kind="gap",   vr_lo=None, vr_hi=0.9,  desc="缺口真空缩量"),
    dict(key="V3", side="long",  kind="gap",   vr_lo=1.2,  vr_hi=None, desc="缺口放量(传统)"),
    dict(key="V4", side="long",  kind="bottom", desc="末端放量见底"),
    dict(key="V5", side="long",  kind="sweep",  desc="SMC扫荡(上一版基准)"),
    dict(key="V6", side="short", kind="top",    desc="末端放量见顶(做空验证)"),
]


def sim_exit(j, entry, side, hold, Oa, Ha, La, Ca, dta):
    """逐日出场；同日双触按止损（最坏口径）。"""
    n = len(Ca)
    if side == "long":
        sl, tp = entry * (1 - SL_PCT / 100), entry * (1 + TP_PCT / 100)
    else:
        sl, tp = entry * (1 + SL_PCT / 100), entry * (1 - TP_PCT / 100)

    def ret_of(px):
        return (px / entry - 1) * 100 if side == "long" else (1 - px / entry) * 100

    for m in range(j, min(j + hold, n)):
        if side == "long" and La[m] <= sl:
            px = Oa[m] if Oa[m] <= sl else sl
            return dict(ret=ret_of(px), day=m - j + 1, way="止损", date=dta[m])
        if side == "short" and Ha[m] >= sl:
            px = Oa[m] if Oa[m] >= sl else sl
            return dict(ret=ret_of(px), day=m - j + 1, way="止损", date=dta[m])
        if side == "long" and Ha[m] >= tp:
            px = Oa[m] if Oa[m] >= tp else tp
            return dict(ret=ret_of(px), day=m - j + 1, way="止盈", date=dta[m])
        if side == "short" and La[m] <= tp:
            px = Oa[m] if Oa[m] <= tp else tp
            return dict(ret=ret_of(px), day=m - j + 1, way="止盈", date=dta[m])
    if j + hold - 1 >= n:
        return dict(ret=ret_of(Ca[-1]), day=n - j, way="持有中", date=dta[-1])
    m = j + hold - 1
    return dict(ret=ret_of(Ca[m]), day=hold, way="到期", date=dta[m])


def summarize(rows, key, desc):
    done = [r for r in rows if r["exit_way"] != "持有中"]
    if not done:
        return dict(档=key, 机制=desc, 信号=len(rows), 天数=0, 净胜率=np.nan,
                    净均值=np.nan, 净中位=np.nan, 止盈占比=np.nan, 止损占比=np.nan)
    net = np.array([r["net_ret"] for r in done])
    ways = pd.Series([r["exit_way"] for r in done])
    return dict(档=key, 机制=desc, 信号=len(rows), 天数=len(set(r["date"] for r in rows)),
                净胜率=round((net > 0).mean() * 100, 2),
                净均值=round(net.mean(), 3),
                净中位=round(np.median(net), 3),
                止盈占比=round((ways == "止盈").mean() * 100, 1),
                止损占比=round((ways == "止损").mean() * 100, 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（调试）")
    args = ap.parse_args()

    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"].astype(str), univ["name"].fillna("")))
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    if args.limit:
        syms = syms[:args.limit]
    print(f"{len(syms)} 只 × {len(CONFIGS)} 档（视频机制对照）…", flush=True)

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
        prevC, prevH = C.shift(1), H.shift(1)
        rng = (H - L).replace(0, np.nan)
        lower_sh = (np.minimum(O, C) - L) / rng
        upper_sh = (H - np.maximum(O, C)) / rng
        vr = V / dd["VMA5"].replace(0, np.nan)
        ret20 = C / C.shift(20) - 1
        prior_low = L.rolling(20).min().shift(1)
        dta = dd["date"].astype(str).to_numpy()
        ok_base = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
                   & (~dd["excluded"].fillna(False)))
        Ca, Oa, Ha, La = (C.to_numpy(float), O.to_numpy(float),
                          H.to_numpy(float), L.to_numpy(float))
        n = len(Ca)
        arr = dict(gap=(L > prevH), vr=vr, ret20=ret20, lower=lower_sh,
                   upper=upper_sh, prior_low=prior_low)

        for c in CONFIGS:
            kind = c["kind"]
            if kind == "gap":
                cond = ok_base & arr["gap"] & (C > O)
                if c["vr_lo"] is not None:
                    cond = cond & (vr >= c["vr_lo"])
                if c["vr_hi"] is not None:
                    cond = cond & (vr <= c["vr_hi"])
            elif kind == "bottom":
                cond = (ok_base & (arr["ret20"] <= -0.12) & (vr >= 2.0)
                        & (arr["lower"] >= 0.4) & (C > O))
            elif kind == "top":
                cond = (ok_base & (arr["ret20"] >= 0.15) & (vr >= 2.0)
                        & (arr["upper"] >= 0.4) & (C < O))
            else:  # sweep 基准
                cond = (ok_base & (dd["pct"] > -0.08) & (C > O)
                        & (L < prior_low) & (C > prior_low)
                        & (arr["lower"] >= 0.4) & (vr >= 1.2))
            idx = np.flatnonzero(np.asarray(cond.fillna(False), dtype=bool))
            if len(idx) == 0:
                continue
            for i in idx:
                j = i + 1
                if j >= n:
                    continue
                entry = Oa[j]
                if entry <= 0:
                    continue
                chg = Oa[j] / Ca[i] - 1
                if c["side"] == "long" and chg >= MAX_GAP:
                    continue
                if c["side"] == "short" and chg <= -MAX_GAP:
                    continue
                ex = sim_exit(j, entry, c["side"], HOLD, Oa, Ha, La, Ca, dta)
                acc[c["key"]].append(dict(
                    code=sym, name=names.get(sym, ""), date=dta[i], entry_date=dta[j],
                    side=c["side"], close=round(float(Ca[i]), 4), entry=round(float(entry), 4),
                    vr=round(float(vr.iloc[i]), 3) if np.isfinite(vr.iloc[i]) else None,
                    ret20=round(float(ret20.iloc[i]) * 100, 2) if np.isfinite(ret20.iloc[i]) else None,
                    lower_sh=round(float(arr["lower"].iloc[i]), 3)
                    if np.isfinite(arr["lower"].iloc[i]) else None,
                    upper_sh=round(float(arr["upper"].iloc[i]), 3)
                    if np.isfinite(arr["upper"].iloc[i]) else None,
                    exit_date=ex["date"], exit_day=ex["day"], exit_way=ex["way"],
                    exit_ret=round(ex["ret"], 3), net_ret=round(ex["ret"] - COST, 3),
                    year=int(dta[i][:4]), cfg=c["key"],
                ))
        if k % 1500 == 0:
            print(f"  {k}/{len(syms)}  {time.time()-t0:.0f}s", flush=True)

    cmp = pd.DataFrame([summarize(acc[c["key"]], c["key"], c["desc"]) for c in CONFIGS])
    cmp.to_csv(os.path.join(d.output, "流动性视频机制_参数对比.csv"),
               index=False, encoding="utf-8-sig")
    print("\n=== 视频机制对照（净口径，扣0.3%）===")
    print(cmp.to_string(index=False), flush=True)

    yr = []
    for c in CONFIGS:
        rows = pd.DataFrame(acc[c["key"]])
        if rows.empty:
            continue
        for y, g in rows.groupby("year"):
            gdone = g[g["exit_way"] != "持有中"]
            if len(gdone) == 0:
                continue
            yr.append(dict(档=c["key"], 年=y, 信号=len(g),
                           净胜率=round((gdone["net_ret"] > 0).mean() * 100, 2),
                           净均值=round(gdone["net_ret"].mean(), 3)))
    pd.DataFrame(yr).to_csv(os.path.join(d.output, "流动性视频机制_分年.csv"),
                            index=False, encoding="utf-8-sig")

    allrows = pd.concat([pd.DataFrame(acc[c["key"]]) for c in CONFIGS
                         if acc[c["key"]]], ignore_index=True)
    if len(allrows):
        allrows = allrows.sort_values(["cfg", "date", "code"]).reset_index(drop=True)
        allrows.to_csv(os.path.join(d.output, "流动性视频机制_信号.csv"),
                       index=False, encoding="utf-8-sig")
        print(f"\n明细 {len(allrows)} 条 -> output/流动性视频机制_信号.csv", flush=True)


if __name__ == "__main__":
    main()
