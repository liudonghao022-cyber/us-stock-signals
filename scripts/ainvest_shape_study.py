# -*- coding: utf-8 -*-
"""AInvest 八策略（仅 ES 股票）信号形态特征表 + 固定持有 30 交易日结果。

用于「2026 年信号形态 vs 历史（2026 年前）胜利形态」比对研究。
每条信号在 signalDate 当日收盘后可见的信息上计算形态特征（无未来函数），
结果用 固定持有 30 交易日 定义：entryDate 开盘买入 → 第 30 个交易日收盘卖出，收益 >0 算胜。

输出: output/ainvest_es_shape.csv
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib.chip_dist import calc_for_stock  # noqa: E402

BARS = "data/bars"


def add_feats(b):
    """b: 原始日线 df（date/open/high/low/close/volume/adjclose）→ 复权 OHLC + 形态序列"""
    raw_close = b["close"].astype(float)
    adj = b["adjclose"].astype(float)
    f = (adj / raw_close).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    C = adj
    O = b["open"].astype(float) * f
    H = b["high"].astype(float) * f
    L = b["low"].astype(float) * f
    V = b["volume"].astype(float).fillna(0)
    out = pd.DataFrame(index=b.index)
    out["C"] = C
    prevC = C.shift(1)
    out["pct"] = (C / prevC - 1) * 100
    out["body_pct"] = ((C - O) / O) * 100
    out["range_pct"] = ((H - L) / prevC) * 100
    mx, mn = np.maximum(O, C), np.minimum(O, C)
    out["upper_pct"] = (H - mx) / prevC * 100
    out["lower_pct"] = (mn - L) / prevC * 100
    rng = (H - L).replace(0, np.nan)
    out["close_pos"] = ((C - L) / rng).clip(0, 1).fillna(0.5)
    out["gap_pct"] = (O / prevC - 1) * 100
    out["yang"] = (C > O).astype(int)

    for n in (5, 10, 20, 60, 200):
        out[f"ma{n}"] = C.rolling(n).mean()
    vma5 = V.rolling(5).mean()
    vma20 = V.rolling(20).mean()
    out["vr5"] = (V / vma5.replace(0, np.nan)).clip(0, 20)
    out["vr20"] = (V / vma20.replace(0, np.nan)).clip(0, 20)

    out["r5"] = (C / C.shift(5) - 1) * 100
    out["r20"] = (C / C.shift(20) - 1) * 100
    out["r60"] = (C / C.shift(60) - 1) * 100
    out["dist_ma20"] = (C / out["ma20"] - 1) * 100
    out["dist_ma60"] = (C / out["ma60"] - 1) * 100
    out["dist_ma200"] = (C / out["ma200"] - 1) * 100
    out["ma20_slope5"] = (out["ma20"] / out["ma20"].shift(5) - 1) * 100
    out["ma60_slope20"] = (out["ma60"] / out["ma60"].shift(20) - 1) * 100

    hi60, lo60 = C.rolling(60).max(), C.rolling(60).min()
    out["pos60"] = ((C - lo60) / (hi60 - lo60).replace(0, np.nan)).clip(0, 1)
    out["dist_hi60"] = (C / hi60 - 1) * 100
    hi252, lo252 = C.rolling(252).max(), C.rolling(252).min()
    out["pos252"] = ((C - lo252) / (hi252 - lo252).replace(0, np.nan)).clip(0, 1)

    out["atr20_pct"] = ((H - L) / prevC).rolling(20).mean() * 100
    out["vol20"] = out["pct"].rolling(20).std()
    out["mcd_pct"] = (2 * ((C.ewm(span=12, adjust=False).mean() - C.ewm(span=26, adjust=False).mean())
                           - (C.ewm(span=12, adjust=False).mean() - C.ewm(span=26, adjust=False).mean()).ewm(span=9, adjust=False).mean())
                      / C) * 100
    out["mktcap_proxy"] = (raw_close * V).rolling(20).mean()  # 日均成交额
    return out, C.values, O.values, H.values, L.values, V.values


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chip", action="store_true", help="同时计算筹码分布指标")
    args = ap.parse_args()

    df = pd.read_csv("output/ainvest_us_signals.csv")
    s = df[(df.status == "SELECTED") & (df.securityType == "ES")].copy()
    s["tick"] = s.symbol.str.split(":").str[-1]
    print("ES SELECTED signals", len(s), "tickers", s.tick.nunique(), flush=True)

    rows = []
    t0 = time.time()
    n_tick = 0
    feats_cols = None
    for tick, g in s.groupby("tick"):
        p = f"{BARS}/{tick}.csv.gz"
        if not os.path.exists(p):
            continue
        n_tick += 1
        try:
            b = pd.read_csv(p)
        except Exception:
            continue
        if len(b) < 60:
            continue
        b["date"] = b["date"].astype(str)
        b = b.sort_values("date").drop_duplicates("date").reset_index(drop=True)
        F, C, O, H, L, V = add_feats(b)
        pos = {d: i for i, d in enumerate(b["date"].tolist())}
        n = len(b)
        chips = calc_for_stock(b, g.signalDate.dropna().astype(str).unique().tolist()) if args.chip else {}
        for r in g.itertuples():
            i = pos.get(str(r.signalDate))
            if i is None:
                continue
            j = pos.get(str(r.entryDate))
            ret30 = np.nan
            ret30_sig = np.nan
            if j is not None and j + 29 < n and O[j] > 0:
                ret30 = (C[j + 29] / O[j] - 1) * 100
            if i + 30 < n and C[i] > 0:
                ret30_sig = (C[i + 30] / C[i] - 1) * 100
            row = {"tick": tick, "signalDate": r.signalDate, "entryDate": r.entryDate,
                   "strategyCode": r.strategyCode, "source": r.source, "marketState": r.marketState,
                   "ret30": ret30, "ret30_sig": ret30_sig}
            fr = F.iloc[i]
            if feats_cols is None:
                feats_cols = [c for c in F.columns if c not in ("C",)]
            for c in feats_cols:
                row[c] = fr[c]
            if args.chip:
                ch = chips.get(str(r.signalDate), {})
                for k in ("chip_n_peaks", "chip_main_share", "chip_width70", "chip_width90",
                          "chip_below", "chip_cover90_up", "chip_main_dist"):
                    row[k] = ch.get(k, np.nan)
            rows.append(row)
        if n_tick % 300 == 0:
            print(f"  {n_tick} tickers, {len(rows)} rows, {time.time()-t0:.0f}s", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv("output/ainvest_es_shape.csv", index=False, encoding="utf-8-sig")
    print("saved output/ainvest_es_shape.csv", out.shape, f"{time.time()-t0:.0f}s")
    print("ret30 valid", out.ret30.notna().sum(), "of", len(out))


if __name__ == "__main__":
    main()
