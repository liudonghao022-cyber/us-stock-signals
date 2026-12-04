# -*- coding: utf-8 -*-
"""止盈线扫描 v2：把 V3 拆成「路径A」和「K7 突破回踩」，三条策略 × 三档止盈。"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("cs", os.path.join(BASE, "scripts", "capital_sim.py"))
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

INIT = 100000.0
HOLD = 30
TPS = [10.0, 8.0, 5.0]      # 现在 / 8% / 5%


def load_adjusted(d, code):
    bars = engine.load_bars(d.bars, code)
    if bars is None or len(bars) < 10:
        return None
    bars = bars.copy()
    bars["date"] = bars["date"].astype(str)
    f = (bars["adjclose"] / bars["close"]).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    return {
        "H": (bars["high"].astype(float) * f).to_numpy(),
        "L": (bars["low"].astype(float) * f).to_numpy(),
        "C": bars["adjclose"].astype(float).to_numpy(),
        "O": (bars["open"].astype(float) * f).to_numpy(),
        "f": f.to_numpy(),
        "pos": {x: i for i, x in enumerate(bars["date"].astype(str))},
    }


def sim_one(B, ei, entry_px, stop_px, tp):
    last = min(ei + HOLD, len(B["C"]) - 1)
    if last <= ei:
        return None
    sl = -15.0
    if stop_px == stop_px and stop_px > 0:
        sl = max((stop_px / entry_px - 1) * 100, -15.0)   # 谁亏得少用谁
    for k in range(ei + 1, last + 1):
        if (B["L"][k] / entry_px - 1) * 100 <= sl:
            return sl, k - ei, "止损"
        if (B["H"][k] / entry_px - 1) * 100 >= tp:
            return tp, k - ei, "止盈"
    return (B["C"][last] / entry_px - 1) * 100, last - ei, "到期"


def main():
    d = mdirs("美股", create=True)
    cal = cs.load_calendar(d)
    months = len(cal) / 21.0

    v3 = pd.read_csv(os.path.join(d.output, "signals_v3.csv"), dtype={"code": str})
    k6 = pd.read_csv(os.path.join(d.output, "早晨之星", "signals_k6.csv"), dtype={"code": str})
    for df in (v3, k6):
        for c in ("date", "entry_date"):
            df[c] = df[c].astype(str)

    groups = {"路径A（K1~K4）": [], "K7 突破回踩": [], "早晨之星": []}
    cache = {}

    for r in v3.itertuples():
        B = cache.get(r.code) or cache.setdefault(r.code, load_adjusted(d, r.code))
        if B is None:
            continue
        ei = B["pos"].get(r.entry_date)
        if ei is None or not (B["O"][ei] > 0):
            continue
        entry = float(B["O"][ei])
        stop = float(r.stop_adj) if (r.stop_adj == r.stop_adj) else np.nan
        key = "K7 突破回踩" if "突破回踩" in str(r.pattern) else "路径A（K1~K4）"
        groups[key].append((B, ei, entry, stop, r.date, r.entry_date))

    for r in k6.itertuples():
        B = cache.get(r.code) or cache.setdefault(r.code, load_adjusted(d, r.code))
        if B is None:
            continue
        ei = B["pos"].get(r.entry_date)
        si = B["pos"].get(r.date)
        if ei is None or si is None or si < 1:
            continue
        entry = float(r.entry) * float(B["f"][ei])
        if not entry > 0:
            continue
        groups["早晨之星"].append((B, ei, entry, float(B["L"][si - 1]), r.date, r.entry_date))

    rows = []
    for name, recs in groups.items():
        print(f"\n{name}：{len(recs)} 条")
        for tp in TPS:
            res = [sim_one(B, ei, e, s, tp) for B, ei, e, s, _d, _ed in recs]
            res = [x for x in res if x is not None]
            rets = np.array([x[0] for x in res])
            days = np.array([x[1] for x in res])
            ways = pd.Series([x[2] for x in res])
            sim = pd.DataFrame([{"code": "X", "date": recs[i][4], "entry_date": recs[i][5],
                                 "entry": 1.0, "exit_ret": r[0], "exit_day": r[1]}
                                for i, r in enumerate(res)])
            conc = max(1.0, len(sim) / months * days.mean() / 21.0)
            slots = round(max(3.0, min(conc, 40.0)), 2)
            m, _, _ = cs.simulate2(sim, cal, INIT, 0.0, 1.0 / slots)
            rows.append({
                "策略": name, "止盈": f"{tp:g}%", "样本": len(rets),
                "单笔均值%": round(float(rets.mean()), 2),
                "中位%": round(float(np.median(rets)), 2),
                "胜率%": round(float((rets > 0).mean() * 100), 1),
                "持有日": round(float(days.mean()), 1),
                "止盈%": round(float((ways == "止盈").mean() * 100), 1),
                "止损%": round(float((ways == "止损").mean() * 100), 1),
                "到期%": round(float((ways == "到期").mean() * 100), 1),
                "每笔占净值%": round(100 / slots, 2),
                "年化%": round(m["年化%"], 2),
                "回撤%": round(m["最大回撤%"], 2),
                "期末权益": round(m["期末权益"], 0),
            })
            print(f"  TP={tp:g}%: 均值 {rets.mean():+.2f}%  胜率 {(rets>0).mean()*100:.1f}%  "
                  f"持有 {days.mean():.1f} 天  年化 {m['年化%']:.2f}%  回撤 {m['最大回撤%']:.2f}%", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(d.output, "止盈线对比.csv"), index=False, encoding="utf-8-sig")
    print("\n=== 三条策略 × 三档止盈 ===")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
