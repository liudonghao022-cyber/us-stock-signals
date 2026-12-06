# -*- coding: utf-8 -*-
"""弱市反弹「市场门槛」对比实验：把市场条件换成不同写法，看信号与收益怎么变。

现行（base）：等权指数 < MA200  且  等权当日跌幅 > −1%（不在暴跌当天接飞刀）

被测变体
  A  OR 加条件、保留暴跌过滤     (等权<MA200 或 SPY跌≥1%) 且 等权当日跌幅 > −1%
  B  OR 加条件、去掉暴跌过滤     (等权<MA200 或 SPY跌≥1%)
  C  只在弱市里抓 SPY 急跌       等权<MA200 且 SPY跌≥1%
  D  纯急跌（不看 MA200）        SPY跌≥1% 且 等权当日跌幅 > −1%
  E  等权跌幅按 SPY 放宽         等权<MA200 且 (等权跌幅>−1% 或 SPY跌≥1%)

同一个候选池（只算个股条件，不加任何市场门槛），一次跑完再按各变体过滤，
所以各变体之间唯一差别就是市场门槛，出场/成本/TOP_N 完全一致。

用法: python scripts/rebound_gate_variants.py [--limit N]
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
MIN_DMA200 = -15.0
MAX_GAP = 0.01
COST = 0.3          # 双边成本（%），净口径


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（调试）")
    args = ap.parse_args()

    p = profiles.get("美股-V3")
    d = mdirs("美股", create=False)

    ms = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    ms["d1"] = (ms["index"] / ms["index"].shift(1) - 1) * 100
    weak = dict(zip(ms["date"], ~ms["ok"].astype(bool)))
    eqd1 = dict(zip(ms["date"], ms["d1"]))

    sp = pd.read_csv(os.path.join(d.output, "市场状态_spy.csv"), dtype={"date": str})
    sp["d1"] = (sp["index"] / sp["index"].shift(1) - 1) * 100
    spd1 = dict(zip(sp["date"], sp["d1"]))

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

        # 只保留个股条件，市场门槛留给后面按变体过滤
        ok = ((dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 120)
              & (~dd["excluded"].fillna(False))
              & (dma200 <= MIN_DMA200 / 100)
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
        r20a = r20.to_numpy(float)
        dta = dd["date"].astype(str).to_numpy()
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
                    exit_day = len(Ca) - j
                    exit_way = "持有中"
                else:
                    m = j + HOLD - 1
                    exit_ret = (Ca[m] / entry - 1) * 100
                    exit_day = m - j + 1
                    exit_way = "到期"
            dt = dta[i]
            rows.append(dict(
                code=sym, date=dt, exit_day=exit_day, exit_way=exit_way, exit_ret=exit_ret,
                risk=risk * 100, atr=Aa[i] * 100, r20=r20a[i] * 100,
                score=float(lower_sh.iloc[i] * 0.5 + min(vr.iloc[i], 3) / 3 * 0.3
                            + min(-r20a[i] / 0.3, 1) * 0.2),
                weak=bool(weak.get(dt, False)),
                eqd1=eqd1.get(dt, np.nan),
                spyd1=spd1.get(dt, np.nan),
            ))
        if k % 1000 == 0:
            print(f"  {k}/{len(syms)} 候选 {len(rows)} {time.time()-t0:.0f}s", flush=True)

    r = pd.DataFrame(rows)
    if not len(r):
        print("无候选")
        return
    r["spy_dn1"] = r["spyd1"] <= -1.0
    r.to_csv(os.path.join(d.output, "弱市反弹_候选池_仅个股条件.csv"), index=False,
             encoding="utf-8")
    print(f"\n候选池 {len(r)} 条（只过个股条件，未加市场门槛）")

    V = {
        "base 现行 等权<MA200 且 等权跌>−1%": (r["weak"]) & (r["eqd1"] > -1),
        "A 或：+SPY跌1%（仍过滤暴跌日）": (r["weak"] | r["spy_dn1"]) & (r["eqd1"] > -1),
        "B 或：+SPY跌1%（不过滤暴跌日）": (r["weak"] | r["spy_dn1"]),
        "C 弱市内抓 SPY 急跌": (r["weak"]) & (r["spy_dn1"]),
        "D 纯急跌 不看 MA200": (r["spy_dn1"]) & (r["eqd1"] > -1),
        "E 弱市 且（跌>−1% 或 SPY跌1%）": (r["weak"]) & ((r["eqd1"] > -1) | (r["spy_dn1"])),
    }

    out = []
    for name, mask in V.items():
        x = r[mask.fillna(False)].copy()
        x = (x.sort_values(["date", "score"], ascending=[True, False])
              .groupby("date", sort=False).head(TOP_N))
        done = x[x["exit_way"] != "持有中"]
        net = done["exit_ret"] - COST
        out.append(dict(
            变体=name, 信号=len(x), 天数=x["date"].nunique(),
            净胜率=round((net > 0).mean() * 100, 1),
            净均值=round(net.mean(), 3),
            中位=round(net.median(), 2),
            止损占比=round((done["exit_way"] == "止损").mean() * 100, 1),
            止盈占比=round((done["exit_way"] == "止盈").mean() * 100, 1),
            持有=round(done["exit_day"].mean(), 2),
        ))
    summ = pd.DataFrame(out)
    print("\n" + summ.to_string(index=False))

    # 只看「SPY 条款新带进来的信号」本身质量
    add = r[(r["spy_dn1"]) & (~r["weak"])].copy()
    if len(add):
        add = (add.sort_values(["date", "score"], ascending=[True, False])
                  .groupby("date", sort=False).head(TOP_N))
        dn = add[add["exit_way"] != "持有中"]
        net = dn["exit_ret"] - COST
        print(f"\nSPY 条款新增（非弱市日、SPY跌≥1%）{len(add)} 条 / {add['date'].nunique()} 天："
              f"净胜率 {(net>0).mean()*100:.1f}%  净均值 {net.mean():+.3f}%")

    # base vs B 分年
    yr = []
    for name in ["base 现行 等权<MA200 且 等权跌>−1%", "B 或：+SPY跌1%（不过滤暴跌日）"]:
        x = r[V[name].fillna(False)]
        x = (x.sort_values(["date", "score"], ascending=[True, False])
              .groupby("date", sort=False).head(TOP_N))
        x["y"] = x["date"].str[:4]
        g = x.groupby("y").apply(lambda z: pd.Series({
            "n": len(z),
            "win": ((z["exit_ret"] - COST) > 0).mean() * 100,
            "avg": (z["exit_ret"] - COST).mean()}), include_groups=False)
        g.columns = pd.MultiIndex.from_product([[name[:6]], g.columns])
        yr.append(g)
    if yr:
        print("\n分年（净）：")
        print(pd.concat(yr, axis=1).round(1).to_string())

    summ.to_csv(os.path.join(d.output, "弱市反弹_市场门槛对比.csv"), index=False,
                encoding="utf-8-sig")


if __name__ == "__main__":
    main()
