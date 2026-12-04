# -*- coding: utf-8 -*-
"""弱市反弹策略研究：在弱市日（指数 < MA200）里找超跌止跌的票，做逆势短打。

与强市趋势策略的区别：
  趋势策略  要求 C > MA60（站上中期均线），持有 30 日，止盈 4×ATR
  反弹策略  要求 C 明显低于 MA20/MA60（超跌），持有 10 日，止盈 2×ATR

候选条件（全部用信号日及之前的数据）：
  流动性    raw ≥ 5，20 日均成交额 ≥ 2000 万美元
  超跌      r20 ≤ -8%（20 日跌超 8%）或 RSI(14) ≤ 35
  止跌      当日收阳，且满足其一：长下影 / 看涨吞没 / 收盘站回布林下轨
  量能      量比 ≥ 1.2（放量止跌）或 前一日缩量到 0.6 以下（缩量见底）
  排除      当日跌幅 < -8%（还在崩）、ATR > 6%（太野）
"""
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib import engine, profiles  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HOLD = 10


def main():
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    day_idx = {x: i for i, x in enumerate(cal)}
    ms = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    weak_map = dict(zip(ms["date"], ~ms["ok"].astype(bool)))
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    print(f"{len(syms)} 只…", flush=True)

    rows = []
    paths = []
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
        C = dd["C"]; O = dd["O"]; H = dd["H"]; L = dd["L"]
        ma20, ma60 = dd["MA20"], dd["MA60"]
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

        ok_map = pd.Series([weak_map.get(x, False) for x in dd["date"].astype(str)], index=dd.index)
        ok = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
              & (~dd["excluded"].fillna(False))
              & ok_map.fillna(False)
              & ((r20 <= -0.08) | (rsi <= 35))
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
        dates = dd["date"].astype(str).to_numpy()
        for i in idx:
            j = i + 1
            if j + HOLD >= len(Ca):
                continue
            entry = Oa[j]
            if entry <= 0 or Oa[j] / Ca[i] - 1 >= 0.01:
                continue
            hi = Ha[j:j + HOLD + 1].max()
            lo = La[j:j + HOLD + 1].min()
            k2 = min(HOLD + 10, len(Ca) - j)
            pth = np.full((HOLD + 10, 4), np.nan, np.float32)
            pth[:k2, 0] = Oa[j:j + k2] / entry - 1
            pth[:k2, 1] = Ha[j:j + k2] / entry - 1
            pth[:k2, 2] = La[j:j + k2] / entry - 1
            pth[:k2, 3] = Ca[j:j + k2] / entry - 1
            paths.append(pth * 100)
            rows.append(dict(code=sym, date=dates[i], day=day_idx.get(dates[i], -1),
                             entry=entry, atr=Aa[i] * 100,
                             sig_low=(La[i] / entry - 1) * 100,
                             sig_high=(Ha[i] / entry - 1) * 100,
                             sig_close=(Ca[i] / entry - 1) * 100,
                             mg=(hi / entry - 1) * 100, md=(lo / entry - 1) * 100,
                             c10=(Ca[min(j + HOLD - 1, len(Ca) - 1)] / entry - 1) * 100,
                             r20=r20.iloc[i] * 100, rsi=rsi.iloc[i], vr=vr.iloc[i],
                             dma20=(Ca[i] / ma20.iloc[i] - 1) * 100 if np.isfinite(ma20.iloc[i]) else np.nan,
                             below_ma200=(Ca[i] / ma200.iloc[i] - 1) * 100 if np.isfinite(ma200.iloc[i]) else np.nan))
        if k % 1000 == 0:
            print(f"  {k}/{len(syms)} 信号 {len(rows)} {time.time()-t0:.0f}s", flush=True)

    r = pd.DataFrame(rows)
    r.to_csv(os.path.join(d.output, "research_弱市反弹候选.csv"), index=False)
    P = np.stack(paths) if paths else np.zeros((0, HOLD + 10, 4), np.float32)
    np.savez_compressed(os.path.join(d.output, "research_弱市反弹路径.npz"),
                        path=P, atr=r["atr"].to_numpy(np.float32),
                        dma200=r["below_ma200"].to_numpy(np.float32),
                        r20=r["r20"].to_numpy(np.float32), day=r["day"].to_numpy(np.int32),
                        date=r["date"].to_numpy(), code=r["code"].to_numpy())
    print(f"\n弱市反弹候选 {len(r)} 条，覆盖 {r['date'].nunique()} 天（弱市总 1363 天）")
    print(f"  未来 10 日摸高 中位 {r.mg.median():.2f}%  破低 中位 {r.md.median():.2f}%")
    print(f"  10 日后收盘 中位 {r.c10.median():+.2f}%  均值 {r.c10.mean():+.2f}%")

    print("\n按 ATR 分档看（止盈 2×ATR / 止损 1×ATR / 10 日）:")
    for lo, hi in ((0, 2.5), (2.5, 3.5), (3.5, 4.5), (4.5, 6)):
        s = r[(r.atr >= lo) & (r.atr < hi)]
        if len(s) < 30:
            continue
        win = (s.mg >= 2 * s.atr) & (s.md > -1 * s.atr)
        print(f"  ATR {lo}-{hi}%  n={len(s):>5}  摸2ATR {(s.mg>=2*s.atr).mean()*100:5.1f}%  "
              f"破1ATR {(s.md<=-1*s.atr).mean()*100:5.1f}%  双达标 {win.mean()*100:5.1f}%")

    print("\n固定组合:")
    for tp, sl in ((6, -4), (8, -4), (8, -5), (10, -5), (6, -3), (12, -6)):
        win = (r.mg >= tp) & (r.md > sl)
        print(f"  止盈 {tp}% / 止损 {sl}%  达标率 {win.mean()*100:5.1f}%  "
              f"摸{tp} {(r.mg>=tp).mean()*100:5.1f}%  破{sl} {(r.md<=sl).mean()*100:5.1f}%")


if __name__ == "__main__":
    main()
