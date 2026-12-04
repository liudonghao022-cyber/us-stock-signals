# -*- coding: utf-8 -*-
"""把每条信号的 30 日路径 + 信号日技术位缓存成 npz，供止盈止损参数扫描复用。

输出 output/daily_paths.npz：
  o30/h30/l30/c30  N×30，单位 %（相对建仓价 entry），NaN 表示超出数据范围
  ok               该行路径是否有效
  -- 技术位（全部相对 entry 的 %，负数表示在 entry 下方）--
  c_sig    信号日收盘
  ma20/ma60/ma200      均线位置
  hi20/lo20/hi60/lo60  前 20/60 日最高最低
  atr      ATR 绝对价格
  bbu/bbl  布林带上下轨（20,2）
  fb382/fb500/fb618    最近 60 日低→高的斐波那契回撤位
  sup/res  自动挑出的最近支撑 / 最近阻力
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib import engine  # noqa: E402
from lib.levels import nearest_levels  # noqa: E402
from lib.paths import mdirs  # noqa: E402

H = 30
COLS = ("c_sig", "ma20", "ma60", "ma200", "hi20", "lo20", "hi60", "lo60",
        "atr", "bbu", "bbl", "fb382", "fb500", "fb618", "sup", "res")


def main():
    d = mdirs("美股", create=True)
    f = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
    f["date"] = f["date"].astype(str)
    f = f[f["exit_ret"].notna()].reset_index(drop=True)
    n = len(f)
    print(f"已完成信号 {n} 条")

    o30 = np.full((n, H), np.nan, np.float32)
    h30 = np.full((n, H), np.nan, np.float32)
    l30 = np.full((n, H), np.nan, np.float32)
    c30 = np.full((n, H), np.nan, np.float32)
    ok = np.zeros(n, bool)
    tech = {k: np.full(n, np.nan, np.float32) for k in COLS}

    for code, g in f.groupby("code"):
        b = engine.load_bars(d.bars, code)
        if b is None:
            continue
        ratio = (b["adjclose"] / b["close"]).to_numpy(float)
        O = b["open"].to_numpy(float) * ratio
        Hi = b["high"].to_numpy(float) * ratio
        Lo = b["low"].to_numpy(float) * ratio
        C = b["adjclose"].to_numpy(float)
        idx = {dt: i for i, dt in enumerate(b["date"].astype(str))}

        cs = pd.Series(C)
        ma20 = cs.rolling(20).mean().to_numpy()
        ma60 = cs.rolling(60).mean().to_numpy()
        ma200 = cs.rolling(200).mean().to_numpy()
        sd20 = cs.rolling(20).std().to_numpy()
        tr = np.maximum(Hi[1:] - Lo[1:],
                        np.maximum(np.abs(Hi[1:] - C[:-1]), np.abs(Lo[1:] - C[:-1])))
        atr = np.full(len(C), np.nan)
        atr[1:] = pd.Series(tr).rolling(20).mean().to_numpy()

        for i, r in g.iterrows():
            j = idx.get(r["date"])
            if j is None or j < 60:
                continue
            sig = j + 1                      # 信号次日建仓
            if sig >= len(O):
                continue
            entry = O[sig]
            if not np.isfinite(entry) or entry <= 0:
                continue
            k = min(H, len(O) - sig)
            if k <= 0:
                continue
            o30[i, :k] = (O[sig:sig + k] / entry - 1) * 100
            h30[i, :k] = (Hi[sig:sig + k] / entry - 1) * 100
            l30[i, :k] = (Lo[sig:sig + k] / entry - 1) * 100
            c30[i, :k] = (C[sig:sig + k] / entry - 1) * 100
            ok[i] = True

            # 技术位：只用信号日及之前的数据，不含未来
            w20h = np.nanmax(Hi[max(j - 19, 0):j + 1])
            w20l = np.nanmin(Lo[max(j - 19, 0):j + 1])
            w60h = np.nanmax(Hi[max(j - 59, 0):j + 1])
            w60l = np.nanmin(Lo[max(j - 59, 0):j + 1])
            lv = nearest_levels(entry=entry, close=C[j],
                                ma20=ma20[j], ma60=ma60[j], ma200=ma200[j],
                                hi20=w20h, lo20=w20l, hi60=w60h, lo60=w60l)
            vals = dict(
                c_sig=C[j], ma20=ma20[j], ma60=ma60[j], ma200=ma200[j],
                hi20=w20h, lo20=w20l, hi60=w60h, lo60=w60l,
                atr=atr[j], bbu=ma20[j] + 2 * sd20[j], bbl=ma20[j] - 2 * sd20[j],
                fb382=lv["fb382"], fb500=lv["fb500"], fb618=lv["fb618"],
                sup=lv["sup"], res=lv["res"],
            )
            for key, v in vals.items():
                if not np.isfinite(v):
                    tech[key][i] = np.nan
                elif key == "atr":
                    tech[key][i] = v / entry * 100      # ATR 是绝对波动，存成占 entry 的 %
                else:
                    tech[key][i] = (v / entry - 1) * 100

    out = dict(o30=o30, h30=h30, l30=l30, c30=c30, ok=ok, **tech)
    np.savez_compressed(os.path.join(d.output, "daily_paths.npz"), **out)
    print(f"有效 {ok.sum()} / {n}，已写 output/daily_paths.npz")
    for k in COLS:
        v = tech[k][ok]
        print(f"  {k:<6} 中位 {np.nanmedian(v):+7.2f}%  分位 10/90 "
              f"{np.nanpercentile(v, 10):+7.2f} / {np.nanpercentile(v, 90):+7.2f}%")


if __name__ == "__main__":
    main()
