# -*- coding: utf-8 -*-
"""把每条信号的 30 日路径（开/高/低/收，相对建仓价）缓存成 npz，供参数扫描复用。

输出 output/daily_paths.npz：
  o30/h30/l30/c30  N×30，单位 %（相对建仓价），NaN 表示超出数据范围
  idx              对应 每日精选_最终.csv 中已完成退出的行序号
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

H = 30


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
        for i, r in g.iterrows():
            j = idx.get(r["date"])
            if j is None:
                continue
            j += 1                      # 信号次日建仓
            entry = O[j] if j < len(O) else np.nan
            if not np.isfinite(entry) or entry <= 0:
                continue
            k = min(H, len(O) - j)
            if k <= 0:
                continue
            o30[i, :k] = (O[j:j + k] / entry - 1) * 100
            h30[i, :k] = (Hi[j:j + k] / entry - 1) * 100
            l30[i, :k] = (Lo[j:j + k] / entry - 1) * 100
            c30[i, :k] = (C[j:j + k] / entry - 1) * 100
            ok[i] = True

    np.savez_compressed(os.path.join(d.output, "daily_paths.npz"),
                        o30=o30, h30=h30, l30=l30, c30=c30, ok=ok)
    print(f"有效 {ok.sum()} / {n}，已写 output/daily_paths.npz")
    # 抽查：用 8%/15%/30 日复现现有 exit_ret
    e = np.array(f["exit_ret"], float)
    print(f"原 exit_ret 均值 {np.nanmean(e):.3f}%  中位 {np.nanmedian(e):.2f}%")


if __name__ == "__main__":
    main()
