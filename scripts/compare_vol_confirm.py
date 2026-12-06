# -*- coding: utf-8 -*-
"""对比「MACD柱变好但量没跟上」的放量确认口径，选效果最好的一档。

复用 run_daily_model.py 完全相同的训练/打分/选股流程，只在 pick() 里
追加一个量比过滤：MACD柱变好(X[:,20]==1) 时，要求当日量比 vr(X[:,10]) 达标，
否则跳过（当天补下一只候选）。

对比档位：
  基线   —— 不加量能确认（当前逻辑）
  vr>1.0 —— 当日量 > 5 日均量
  vr>1.1 / 1.2 / 1.5 —— 更强放量

指标：达标率、8%档胜率/均值、2%档胜率/均值、摸8%、破15%、笔数。
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
OUT = os.path.join(BASE, "output")

from lib import candle_filter, hot_filter  # noqa: E402
from run_daily_model import SPLITS, TOP_N, fit  # noqa: E402

# 量比在 X 里的列号（见 build_ml_dataset.py 第114行 features 顺序）
VOL_COL = 10
MCD_COL = 20
VR_LEVELS = [None, 1.0, 1.1, 1.2, 1.5]


def main():
    z = np.load(os.path.join(OUT, "daily_ml.npz"))
    X, y, day = z["X"], z["y"], z["day"]
    r2, r8 = z["r2"], z["r8"]
    cidx = z["cidx"]
    mg, md = z["mg"], z["md"]

    cal = sorted(pd.read_csv(os.path.join(OUT, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    years = np.array([int(cal[d][:4]) if 0 <= d < len(cal) else 0 for d in day])

    print("训练模型（与 run_daily_model 完全一致）…", flush=True)
    prob = np.full(len(y), np.nan, dtype=np.float32)
    for tr0, tr1, te0, te1 in SPLITS:
        tr = (years >= tr0) & (years <= tr1)
        te = (years >= te0) & (years <= te1)
        if tr.sum() < 1000 or te.sum() == 0:
            continue
        mu, sd = X[tr].mean(axis=0), X[tr].std(axis=0) + 1e-6
        Xt = np.clip((X[tr] - mu) / sd, -6, 6)
        Xe = np.clip((X[te] - mu) / sd, -6, 6)
        w, b = fit(Xt, y[tr].astype(np.float32))
        prob[te] = 1 / (1 + np.exp(-(Xe @ w + b)))
        print(f"  训练 {tr0}-{tr1} → 预测 {te0}-{te1}：{te.sum()} 条", flush=True)

    valid = np.isfinite(prob)

    cpath = os.path.join(OUT, "daily_ml_candle.npz")
    cf = np.load(cpath)
    body_r, up_sh, dn_sh = cf["body_r"], cf["up_sh"], cf["dn_sh"]
    r5, dm60 = cf["r5"], cf["dm60"]
    bad_candle = candle_filter.mask(body_r, up_sh, dn_sh)
    bad_hot = hot_filter.mask(r5, dm60)

    idx0 = np.flatnonzero(valid)
    order = np.lexsort((-prob[idx0], day[idx0]))
    idx_sorted = idx0[order]

    def pick(n_top, vr_min):
        picked, cnt, last_day = [], {}, {}
        n_vol = 0
        for i in idx_sorted:
            d = day[i]
            if cnt.get(d, 0) >= n_top:
                continue
            if X[i, MCD_COL] < 0.5:
                continue
            if bad_candle[i]:
                continue
            if bad_hot[i]:
                continue
            # 新增：MACD柱变好(X[:,20]=1) 时，量比必须达标，否则跳过
            if vr_min is not None and X[i, VOL_COL] < vr_min:
                n_vol += 1
                continue
            c = int(cidx[i])
            if d - last_day.get(c, -10 ** 9) <= 5:
                continue
            cnt[d] = cnt.get(d, 0) + 1
            last_day[c] = d
            picked.append(i)
        return np.array(picked), n_vol

    def summarize(pk):
        yy = y[pk]
        net8 = r8[pk] - 0.3
        nd = len({day[i] for i in pk})
        return dict(笔数=len(pk), 日均=round(len(pk) / max(nd, 1), 2),
                    达标率=round(yy.mean() * 100, 2),
                    摸8=round((mg[pk] >= 8).mean() * 100, 2),
                    破15=round((md[pk] < -15).mean() * 100, 2),
                    胜率8=round((r8[pk] > 0).mean() * 100, 2),
                    均值8=round(float(r8[pk].mean()), 3),
                    净胜率8=round((net8 > 0).mean() * 100, 2),
                    净均值8=round(float(net8.mean()), 3),
                    胜率2=round((r2[pk] > 0).mean() * 100, 2),
                    均值2=round(float(r2[pk].mean()), 3))

    rows = []
    for top in (8, 3):
        for lvl in VR_LEVELS:
            pk, nvol = pick(top, lvl)
            s = summarize(pk)
            s["档位"] = f"top{top}"
            s["量比门槛"] = "基线" if lvl is None else f">{lvl}"
            s["跳过_量"] = nvol
            rows.append(s)
            print(f"top{top} {s['量比门槛']:>6}: "
                  f"笔数{s['笔数']:>6} 达标{s['达标率']:>5}% "
                  f"净胜率8 {s['净胜率8']:>5}% 净均值8 {s['净均值8']:>+6} "
                  f"破15 {s['破15']:>5}% 胜率2 {s['胜率2']:>5}%", flush=True)

    df = pd.DataFrame(rows)
    cols = ["档位", "量比门槛", "笔数", "日均", "跳过_量", "达标率", "摸8", "破15",
            "胜率8", "均值8", "净胜率8", "净均值8", "胜率2", "均值2"]
    df = df[cols]
    out = os.path.join(OUT, "每日精选_放量确认口径对比.csv")
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n已写出 {out}")
    print("\n=== top8（每日精选当前档）===")
    print(df[df["档位"] == "top8"].to_string(index=False))


if __name__ == "__main__":
    main()
