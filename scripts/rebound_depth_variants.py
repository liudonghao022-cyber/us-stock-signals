# -*- coding: utf-8 -*-
"""弱市反弹「个股超跌门槛」对比实验：只改「跌多深才算超跌」，其余全不变。

现行(base)：距MA200 ≤ −15%  且  (20日跌幅 ≤ −8%  或  RSI ≤ 35)
被测变体把这两条一起收紧，看信号数/胜率/均值怎么变。

市场门槛、出场(2R/硬顶8%/10日)、成本、TOP_N 全部与生产脚本 build_weak_rebound.py 一致，
唯一差别是个股超跌门槛，所以各变体之间可直接对比。

用法: python scripts/rebound_depth_variants.py [--limit N]
输出 output/弱市反弹_超跌门槛对比.csv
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

HOLD = 10
SL_PAD = 0.3
TP_MULT = 2.0
TP_CAP = 8.0
TOP_N = 8
MAX_GAP = 0.01
COST = 0.3          # 双边成本（%），净口径
IDX_D1_MIN = -1.0   # 指数当日跌幅下限（%），低于此值不买


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（调试）")
    args = ap.parse_args()

    p = profiles.get("美股-V3")
    d = mdirs("美股", create=False)

    # 市场门槛：等权<MA200 或 SPY<MA200，且等权当日跌幅 > −1%（与生产一致）
    ms = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    ms["d1"] = (ms["index"] / ms["index"].shift(1) - 1) * 100
    weak_ew = dict(zip(ms["date"], ~ms["ok"].astype(bool)))
    eqd1 = dict(zip(ms["date"], ms["d1"]))
    sp = pd.read_csv(os.path.join(d.output, "市场状态_spy.csv"), dtype={"date": str})
    weak_spy = dict(zip(sp["date"], ~sp["ok"].astype(bool)))
    weak = {dt: bool(weak_ew.get(dt, False) or weak_spy.get(dt, False))
            for dt in set(weak_ew) | set(weak_spy)}

    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    if args.limit:
        syms = syms[:args.limit]
    print(f"{len(syms)} 只…", flush=True)

    rows = []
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
        C, O, H, L = dd["C"], dd["O"], dd["H"], dd["L"]
        ma20 = dd["MA20"]
        ma200 = C.rolling(200).mean()
        sd20 = C.rolling(20).std()
        bbl = ma20 - 2 * sd20
        r20 = C / C.shift(20) - 1
        diff = C.diff()
        up = diff.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        dn = (-diff.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
        prevC = C.shift(1)
        tr = pd.concat([H - L, (H - prevC).abs(), (L - prevC).abs()], axis=1).max(axis=1)
        atr_pct = tr.rolling(20).mean() / prevC
        vma5 = dd["V"].rolling(5).mean()
        vr = dd["V"] / vma5.replace(0, np.nan)
        rng = (H - L).replace(0, np.nan)
        lower_sh = (np.minimum(O, C) - L) / rng
        is_yang = C > O
        engulf = is_yang & (C > O.shift(1)) & (O < C.shift(1)) & (C.shift(1) < O.shift(1))
        back_in = (C > bbl) & (C.shift(1) <= bbl.shift(1))
        dma200 = C / ma200 - 1

        # ── 只保留「非超跌」的通用条件，超跌门槛留给后面按变体过滤 ──
        ok = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
              & (~dd["excluded"].fillna(False))
              & (dma200 <= -0.08)              # 宽门槛：至少是弱势股，避免候选池爆炸
              & is_yang
              & ((lower_sh >= 0.4) | engulf | back_in)
              & ((vr >= 1.2) | (vr.shift(1) <= 0.6))
              & (dd["pct"] > -0.08)
              & (atr_pct <= 0.06))
        idx = np.flatnonzero(np.asarray(ok.fillna(False), dtype=bool))
        if len(idx) == 0:
            continue
        Oa, Ha, La, Ca = O.to_numpy(float), H.to_numpy(float), L.to_numpy(float), C.to_numpy(float)
        Aa = atr_pct.to_numpy(float)
        dta = dd["date"].astype(str).to_numpy()
        d200a = dma200.to_numpy(float)
        r20a = r20.to_numpy(float)
        rsia = rsi.to_numpy(float)
        lsha = lower_sh.to_numpy(float)
        vra = vr.to_numpy(float)
        for i in idx:
            j = i + 1
            if j >= len(Ca):
                continue
            entry = Oa[j]
            if entry <= 0 or Oa[j] / Ca[i] - 1 >= MAX_GAP:
                continue
            sl = min(La[i] - SL_PAD * Aa[i] * Ca[i], entry * 0.97)
            if sl >= entry:
                continue
            risk = (entry - sl) / entry
            tp = entry * min(1 + TP_MULT * risk, 1 + TP_CAP / 100)
            exit_ret = exit_day = exit_way = None
            for m in range(j, min(j + HOLD, len(Ca))):
                if La[m] <= sl:
                    px = Oa[m] if Oa[m] <= sl else sl
                    exit_ret = (px / entry - 1) * 100
                    exit_day, exit_way = m - j + 1, "止损"
                    break
                if Ha[m] >= tp:
                    px = Oa[m] if Oa[m] >= tp else tp
                    exit_ret = (px / entry - 1) * 100
                    exit_day, exit_way = m - j + 1, "止盈"
                    break
            if exit_ret is None:
                if j + HOLD - 1 >= len(Ca):
                    exit_ret = (Ca[-1] / entry - 1) * 100
                    exit_day, exit_way = len(Ca) - j, "持有中"
                else:
                    m = j + HOLD - 1
                    exit_ret = (Ca[m] / entry - 1) * 100
                    exit_day, exit_way = m - j + 1, "到期"
            dt = dta[i]
            rows.append(dict(
                code=sym, date=dt, exit_day=exit_day, exit_way=exit_way, exit_ret=exit_ret,
                dma200=d200a[i] * 100, r20=r20a[i] * 100, rsi=rsia[i],
                score=float(lsha[i] * 0.5 + min(vra[i], 3) / 3 * 0.3
                            + min(-r20a[i] / 0.3, 1) * 0.2),
                mkt=bool(weak.get(dt, False)),
                eqd1=eqd1.get(dt, np.nan),
            ))
        if k % 1000 == 0:
            print(f"  {k}/{len(syms)} 候选 {len(rows)} {time.time()-t0:.0f}s", flush=True)

    r = pd.DataFrame(rows)
    if not len(r):
        print("无候选")
        return
    # 统一市场门槛（与生产一致）：弱市 且 等权跌幅 > −1%
    mkt_ok = r["mkt"] & (r["eqd1"] > IDX_D1_MIN)

    # ── 个股超跌门槛：唯一变量 ──
    # 每条 = (名称, 距MA200上限%, 20日跌幅上限%, RSI上限)
    D = {
        "base 现行 MA200≤−15 且(20日≤−8 或 RSI≤35)": (-15, -8, 35),
        "A 略严 MA200≤−18 且(20日≤−10 或 RSI≤32)": (-18, -10, 32),
        "B 中等 MA200≤−20 且(20日≤−12 或 RSI≤30)": (-20, -12, 30),
        "C 严格 MA200≤−25 且(20日≤−15 或 RSI≤28)": (-25, -15, 28),
        "D 只看深跌 MA200≤−20(不看20日/RSI)": (-20, 0, 0),
        "E 只看急跌 20日≤−12 且 MA200≤−12": (-12, -12, 999),
    }

    out = []
    for name, (dma, r20lim, rsilim) in D.items():
        if name.startswith("D "):
            m = (r["dma200"] <= dma)
        elif name.startswith("E "):
            m = (r["r20"] <= r20lim) & (r["dma200"] <= dma)
        else:
            m = (r["dma200"] <= dma) & ((r["r20"] <= r20lim) | (r["rsi"] <= rsilim))
        x = r[m & mkt_ok].copy()
        x = (x.sort_values(["date", "score"], ascending=[True, False])
              .groupby("date", sort=False).head(TOP_N))
        done = x[x["exit_way"] != "持有中"]
        net = done["exit_ret"] - COST
        out.append(dict(
            变体=name, 信号=len(x), 天数=x["date"].nunique(),
            净胜率=round((net > 0).mean() * 100, 1) if len(net) else 0,
            净均值=round(net.mean(), 3) if len(net) else 0,
            中位=round(net.median(), 2) if len(net) else 0,
            止损占比=round((done["exit_way"] == "止损").mean() * 100, 1) if len(done) else 0,
            止盈占比=round((done["exit_way"] == "止盈").mean() * 100, 1) if len(done) else 0,
            深跌中位=round(x["dma200"].median(), 1) if len(x) else 0,
            跌20中位=round(x["r20"].median(), 1) if len(x) else 0,
        ))
    summ = pd.DataFrame(out)
    print("\n" + summ.to_string(index=False))
    pth = os.path.join(d.output, "弱市反弹_超跌门槛对比.csv")
    summ.to_csv(pth, index=False, encoding="utf-8-sig")
    print(f"\n已保存 {pth}")


if __name__ == "__main__":
    main()
