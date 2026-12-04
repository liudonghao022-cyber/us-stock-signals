# -*- coding: utf-8 -*-
"""K7 假突破诊断：提取每个信号的形态特征，按分位看 30 日收益。

用法: python scripts/k7_features.py
输出: output/K7特征诊断.csv
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import engine, profiles  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

H = 30


def main():
    d0 = mdirs("美股", create=True)
    p = profiles.get("美股-V3")
    sig = pd.read_csv(os.path.join(d0.output, "signals_v3.csv"), dtype={"code": str})
    sig = sig[sig["pattern"].astype(str).str.contains("突破回踩")].copy()
    sig["date"] = sig["date"].astype(str)
    print(f"K7 信号 {len(sig)} 个", flush=True)

    rows = []
    cache = {}
    for r in sig.itertuples():
        code = r.code
        if code not in cache:
            b = engine.load_bars(d0.bars, code)
            if b is None or len(b) < 120:
                cache[code] = None
            else:
                d = build(b, p)
                cache[code] = None if d is None else {
                    "d": d,
                    "pos": {x: k for k, x in enumerate(d["date"].astype(str))},
                }
        box = cache[code]
        if not box:
            continue
        d = box["d"]
        i = box["pos"].get(r.date)
        if i is None or i < 80:
            continue

        C = d["C"].to_numpy(float)
        O = d["O"].to_numpy(float)
        L = d["L"].to_numpy(float)
        V = d["V"].to_numpy(float)
        vma5 = d["VMA5"].to_numpy(float)
        level = float(d["brk_level"].iloc[i]) if pd.notna(d["brk_level"].iloc[i]) else np.nan
        boxlow = float(d["box_low"].iloc[i]) if pd.notna(d["box_low"].iloc[i]) else np.nan
        if not np.isfinite(level) or level <= 0:
            continue
        nh = d["newhigh"].to_numpy(bool)
        j = i - 1
        while j > 0 and not nh[j]:
            j -= 1
        days = i - j if j > 0 else np.nan
        brk_vol = V[j] / vma5[j] if j > 0 and vma5[j] > 0 else np.nan
        fwd = C[i + H] / C[i] - 1 if i + H < len(C) else np.nan
        ma20 = C[max(0, i - 19):i + 1].mean()
        ma60 = C[max(0, i - 59):i + 1].mean()
        rows.append({
            "code": code,
            "date": r.date,
            "30日%": fwd * 100 if np.isfinite(fwd) else np.nan,
            "突破幅度%": (C[j] / level - 1) * 100 if j > 0 else np.nan,
            "突破日量比": brk_vol,
            "确认日量比": V[i] / vma5[i] if vma5[i] > 0 else np.nan,
            "回踩深度%": (level - L[i]) / level * 100,
            "确认阳线%": (C[i] / O[i] - 1) * 100,
            "突破到回踩天数": days,
            "高于突破位%": (C[i] / level - 1) * 100,
            "距箱底%": (C[i] - boxlow) / C[i] * 100 if np.isfinite(boxlow) else np.nan,
            "箱体高度%": (d["brk_top"].iloc[i] - boxlow) / boxlow * 100 if np.isfinite(boxlow) and pd.notna(d["brk_top"].iloc[i]) else np.nan,
            "距MA20%": (C[i] / ma20 - 1) * 100,
            "距MA60%": (C[i] / ma60 - 1) * 100,
            "前60日涨幅%": (C[i] / C[i - 60] - 1) * 100 if i >= 60 else np.nan,
        })

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(d0.output, "K7特征诊断.csv"), index=False, encoding="utf-8-sig")
    print(f"有效样本 {len(df)}")

    base = df["30日%"].mean()
    print(f"\n整体 30 日均值 {base:+.2f}%  胜率 {(df['30日%'] > 0).mean() * 100:.1f}%")
    print("\n=== 按特征分位看 30 日收益 ===")
    for col in ("突破幅度%", "突破日量比", "确认日量比", "回踩深度%", "确认阳线%",
                "突破到回踩天数", "箱体高度%", "距MA20%", "距MA60%", "前60日涨幅%"):
        v = pd.to_numeric(df[col], errors="coerce")
        ok = df["30日%"].notna() & v.notna()
        if ok.sum() < 100:
            continue
        q = pd.qcut(v[ok], 4, labels=["Q1", "Q2", "Q3", "Q4"], duplicates="drop")
        g = df.loc[ok].groupby(q, observed=True)["30日%"]
        line = "  ".join(
            f"{k}: n={int(cnt)} {v2.mean():+.2f}% ({(v2 > 0).mean() * 100:.0f}%)"
            for k, v2, cnt in zip(g.mean().index, [g.get_group(x) for x in g.groups], g.size())
        )
        print(f"{col:14} {line}")


if __name__ == "__main__":
    main()
