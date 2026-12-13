# -*- coding: utf-8 -*-
"""流动性扫荡（Liquidity Sweep）反转做多 · 全市场参数对比实验

方法论来源：易天循谈交易（PYTA自营 / 本拓投资）的做市商 + 订单流体系里
「流动性」的定义——止损单/挂单堆积、行情愿意去「取」的那一池子单子。
公网无该账号 10-30 直播的文字稿，本脚本按该体系通行的 SMC / 订单流口径做
**日线代理**（本地数据只有日线 OHLCV，无 DOM 盘口/分钟数据）：

  流动性池   = 前 N 日最低价 Lmin(N).shift(1)  ← 下方卖方流动性（多头止损聚集）
  扫荡        = 当日最低价 L < 流动性池  ← 价格「刺破」去取流动性、触发止损
  收复        = 当日收盘 C > 流动性池  ← 扫完快速收回，证明是假破而非有效跌破
  影线确认    = 下影 / 振幅 ≥ sh        ← 长下影＝被扫后强力接回
  收阳        = C > O
  量能        = 量比 vr ≥ vr_min（放量＝止损单被触发、有主动成交）

入场：次日开盘，高开 ≥ 1% 放弃（短线反转口径，与弱市反弹一致）。
出场：两档对比——
  fixed : +8% 止盈 / −15% 止损 / 30 日到期（与趋势单统一，便于横向对比）
  struct: 止损=信号日低点−0.3ATR（至少留 3%）、2R 止盈（顶 8%）、10 日到期（与反弹统一）

净口径 = 毛收益 − 0.3%（双边成本），与 README / 总表一致。

用法: python scripts/liquidity_variants.py [--limit N]
输出: output/流动性扫荡_参数对比.csv / output/流动性扫荡_分年.csv
      output/流动性扫荡_信号.csv（基准档 A 明细，供定稿）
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

COST = 0.3       # 双边成本（%），净口径
MAX_GAP = 0.01   # 次日高开 ≥1% 放弃

# 各档：N=流动性池回看窗；sh=下影/振幅门槛；vr_min=量比门槛(0=不限)
#       mkt=是否只在强市(SPY>MA200)出手；exit=出场模式；hold=持有上限
CONFIGS = [
    dict(key="A", N=20, sh=0.4, vr_min=1.2, mkt=False, exit="fixed",  hold=30),
    dict(key="B", N=20, sh=0.4, vr_min=0.0, mkt=False, exit="fixed",  hold=30),
    dict(key="C", N=40, sh=0.4, vr_min=1.2, mkt=False, exit="fixed",  hold=30),
    dict(key="D", N=20, sh=0.6, vr_min=1.2, mkt=False, exit="fixed",  hold=30),
    dict(key="E", N=20, sh=0.4, vr_min=1.2, mkt=True,  exit="fixed",  hold=30),
    dict(key="F", N=20, sh=0.4, vr_min=1.2, mkt=False, exit="struct", hold=10),
]
BASE_KEY = "A"


def sim_exit(j, entry, sl, tp, hold, Oa, Ha, La, Ca, dta, mode):
    """逐日走出场：先看止损、再看止盈、最后到期；同日双触按止损（最坏）。"""
    n = len(Ca)
    for m in range(j, min(j + hold, n)):
        if La[m] <= sl:
            px = Oa[m] if Oa[m] <= sl else sl
            return dict(ret=(px / entry - 1) * 100, day=m - j + 1,
                        way="止损", date=dta[m])
        if Ha[m] >= tp:
            px = Oa[m] if Oa[m] >= tp else tp
            return dict(ret=(px / entry - 1) * 100, day=m - j + 1,
                        way="止盈", date=dta[m])
    if j + hold - 1 >= n:
        return dict(ret=(Ca[-1] / entry - 1) * 100, day=n - j,
                    way="持有中", date=dta[-1])
    m = j + hold - 1
    return dict(ret=(Ca[m] / entry - 1) * 100, day=hold,
                way="到期", date=dta[m])


def summarize(rows, key):
    done = [r for r in rows if r["exit_way"] != "持有中"]
    n = len(done)
    if n == 0:
        return dict(档=key, 信号=len(rows), 天数=0, 净胜率=np.nan, 净均值=np.nan,
                    净中位=np.nan, 毛胜率=np.nan, 止盈占比=np.nan, 止损占比=np.nan)
    net = np.array([r["net_ret"] for r in done])
    ways = pd.Series([r["exit_way"] for r in done])
    return dict(
        档=key, 信号=len(rows), 天数=len(set(r["date"] for r in rows)),
        净胜率=round((net > 0).mean() * 100, 2),
        净均值=round(net.mean(), 3),
        净中位=round(np.median(net), 3),
        毛胜率=round((np.array([r["exit_ret"] for r in done]) > 0).mean() * 100, 2),
        止盈占比=round((ways == "止盈").mean() * 100, 1),
        止损占比=round((ways == "止损").mean() * 100, 1),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（调试）")
    args = ap.parse_args()

    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)

    # 强市标记（SPY > MA200），供 E 档使用
    sp = pd.read_csv(os.path.join(d.output, "市场状态_spy.csv"), dtype={"date": str})
    mkt_ok = dict(zip(sp["date"], sp["ok"].astype(bool)))

    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"].astype(str), univ["name"].fillna("")))
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    if args.limit:
        syms = syms[:args.limit]
    print(f"{len(syms)} 只，{len(CONFIGS)} 档…", flush=True)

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
        if len(dd) < 140:
            continue
        C, O, H, L, V = dd["C"], dd["O"], dd["H"], dd["L"], dd["V"]
        prevC = C.shift(1)
        rng = (H - L).replace(0, np.nan)
        lower_sh = (np.minimum(O, C) - L) / rng
        vr = V / dd["VMA5"].replace(0, np.nan)
        tr = pd.concat([H - L, (H - prevC).abs(), (L - prevC).abs()], axis=1).max(axis=1)
        atr_pct = tr.rolling(20).mean() / prevC
        dta = dd["date"].astype(str).to_numpy()
        ok_base = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
                   & (~dd["excluded"].fillna(False)) & (dd["pct"] > -0.08) & (C > O))
        mkt_series = pd.Series([mkt_ok.get(x, False) for x in dta], index=dd.index)
        Ca, Oa, Ha, La, Aa = (C.to_numpy(float), O.to_numpy(float), H.to_numpy(float),
                              L.to_numpy(float), atr_pct.to_numpy(float))
        n = len(Ca)

        for c in CONFIGS:
            prior_low = L.rolling(c["N"]).min().shift(1)
            cond = (ok_base & (L < prior_low) & (C > prior_low)
                    & (lower_sh >= c["sh"]))
            if c["vr_min"] > 0:
                cond = cond & (vr >= c["vr_min"])
            if c["mkt"]:
                cond = cond & mkt_series
            idx = np.flatnonzero(np.asarray(cond.fillna(False), dtype=bool))
            if len(idx) == 0:
                continue
            for i in idx:
                j = i + 1
                if j >= n:
                    continue
                entry = Oa[j]
                if entry <= 0 or Oa[j] / Ca[i] - 1 >= MAX_GAP:
                    continue
                if c["exit"] == "fixed":
                    sl, tp = entry * 0.85, entry * 1.08
                else:
                    sl = La[i] - 0.3 * Aa[i] * Ca[i]
                    sl = min(sl, entry * 0.97)
                    if sl >= entry:
                        continue
                    risk = (entry - sl) / entry
                    tp = entry * min(1 + 2.0 * risk, 1.08)
                ex = sim_exit(j, entry, sl, tp, c["hold"], Oa, Ha, La, Ca, dta, c["exit"])
                acc[c["key"]].append(dict(
                    code=sym, name=names.get(sym, ""), date=dta[i], entry_date=dta[j],
                    close=round(float(Ca[i]), 4), entry=round(float(entry), 4),
                    prior_low=round(float(prior_low.iloc[i]), 4),
                    lower_sh=round(float(lower_sh.iloc[i]), 3),
                    vr=round(float(vr.iloc[i]), 3) if np.isfinite(vr.iloc[i]) else None,
                    tp_pct=round((tp / entry - 1) * 100, 2),
                    sl_pct=round((sl / entry - 1) * 100, 2),
                    exit_date=ex["date"], exit_day=ex["day"], exit_way=ex["way"],
                    exit_ret=round(ex["ret"], 3),
                    net_ret=round(ex["ret"] - COST, 3),
                    year=int(dta[i][:4]), cfg=c["key"],
                ))
        if k % 1500 == 0:
            print(f"  {k}/{len(syms)}  {time.time()-t0:.0f}s", flush=True)

    # 汇总对比
    cmp = pd.DataFrame([summarize(acc[c["key"]], c["key"]) for c in CONFIGS])
    cmp.to_csv(os.path.join(d.output, "流动性扫荡_参数对比.csv"),
               index=False, encoding="utf-8-sig")
    print("\n=== 参数对比（净口径，扣 0.3% 成本）===")
    print(cmp.to_string(index=False), flush=True)

    # 分年（每档）
    yr = []
    for c in CONFIGS:
        rows = acc[c["key"]]
        for y, g in pd.DataFrame(rows).groupby("year") if rows else []:
            gdone = g[g["exit_way"] != "持有中"]
            if len(gdone) == 0:
                continue
            yr.append(dict(档=c["key"], 年=y, 信号=len(g),
                           净胜率=round((gdone["net_ret"] > 0).mean() * 100, 2),
                           净均值=round(gdone["net_ret"].mean(), 3)))
    pd.DataFrame(yr).to_csv(os.path.join(d.output, "流动性扫荡_分年.csv"),
                            index=False, encoding="utf-8-sig")

    # 基准档明细（供定稿）
    base = pd.DataFrame(acc[BASE_KEY])
    if len(base):
        base = base.drop(columns=["cfg"]).sort_values(["date", "code"]).reset_index(drop=True)
        base.to_csv(os.path.join(d.output, "流动性扫荡_信号.csv"),
                    index=False, encoding="utf-8-sig")
        print(f"\n基准档 {BASE_KEY} 明细 {len(base)} 条 -> output/流动性扫荡_信号.csv", flush=True)


if __name__ == "__main__":
    main()
