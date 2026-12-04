# -*- coding: utf-8 -*-
"""同一批信号、不同出场规则的正面对比（回答「为什么胜率从 65% 掉到 42%」）。

只换出场规则，选股信号一条不动：
  A  固定  +8% / -15% / 30 日      ← 用户记忆里的「65% 胜率」那一版
  B  固定  +6% / -15% / 30 日      ← 中间试过的一版
  C  4×ATR / 2×ATR / 30 日         ← 现在线上跑的

用法: python scripts/research/compare_exit_rules.py
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

import capital_sim as cs  # noqa: E402
from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HOLD = 30
RULES = [
    ("A 固定 +8%/-15%", "fix", 8.0, -15.0),
    ("B 固定 +6%/-15%", "fix", 6.0, -15.0),
    ("C 4ATR/2ATR", "atr", 4.0, -2.0),
    ("D 固定 +10%/-8%", "fix", 10.0, -8.0),
    ("E 固定 +12%/-8%", "fix", 12.0, -8.0),
    ("F 固定 +15%/-10%", "fix", 15.0, -10.0),
]
PCT = 0.03          # 资金模拟每笔 = 净值 3%（三个规则用同一个，只比出场规则）


def sim_fixed(O, H, L, C, j, entry, tp, sl, hold=HOLD):
    """与 build_daily_model_dashboard.py 完全相同的撮合顺序：先看止损再看止盈，跳空按开盘价。"""
    for m in range(j, min(j + hold, len(O))):
        if L[m] <= entry * (1 + sl / 100):
            return (sl if O[m] >= entry * (1 + sl / 100) else (O[m] / entry - 1) * 100,
                    m - j + 1, "止损")
        if H[m] >= entry * (1 + tp / 100):
            return (tp if O[m] <= entry * (1 + tp / 100) else (O[m] / entry - 1) * 100,
                    m - j + 1, "止盈")
    if j + hold - 1 < len(C):
        return ((C[j + hold - 1] / entry - 1) * 100, hold, "到期")
    return (None, None, "持有中")


def main():
    d = mdirs("美股", create=True)
    sig = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    sig = sig[sig["entry_date"].notna() & sig["entry"].notna()]
    if "strat" not in sig.columns:
        sig["strat"] = "daily"
    print(f"信号 {len(sig)} 条（daily {(sig.strat=='daily').sum()} / rebound {(sig.strat=='rebound').sum()}）")

    out = {name: [] for name, *_ in RULES}
    for code, g in sig.groupby("code"):
        b = engine.load_bars(d.bars, code)
        if b is None:
            continue
        ratio = (b["adjclose"] / b["close"]).to_numpy(float)
        O = b["open"].to_numpy(float) * ratio
        H = b["high"].to_numpy(float) * ratio
        L = b["low"].to_numpy(float) * ratio
        C = b["adjclose"].to_numpy(float)
        dates = b["date"].astype(str).to_numpy()
        n = len(C)
        idx = {dt: i for i, dt in enumerate(dates)}
        tr = np.maximum(H - L, np.maximum(np.abs(H - np.roll(C, 1)), np.abs(L - np.roll(C, 1))))
        atr20 = pd.Series(tr).rolling(20).mean().to_numpy()
        for r in g.itertuples():
            i = idx.get(r.date)
            j = idx.get(r.entry_date)
            if i is None or j is None or j >= n:
                continue
            entry = O[j]
            if entry <= 0:
                continue
            atr = float(atr20[i] / C[i] * 100) if np.isfinite(atr20[i]) and C[i] > 0 else 4.0
            path = {}
            for h in range(1, HOLD + 1):
                if j + h - 1 < n:
                    path[f"d{h}"] = round(float(C[j + h - 1] / entry - 1) * 100, 4)
            for name, kind, a, b_ in RULES:
                if kind == "fix":
                    tp, sl = a, b_
                else:
                    tp = min(max(a * atr, 4.0), 30.0)
                    sl = -min(max(abs(b_) * atr, 2.5), 12.0)
                ret, days, way = sim_fixed(O, H, L, C, j, entry, tp, sl)
                if ret is None:
                    continue
                rec = {"code": code, "date": r.date, "entry_date": r.entry_date,
                       "entry": round(float(entry), 4), "exit_ret": round(float(ret), 4),
                       "exit_day": int(days), "way": way, "strat": r.strat}
                rec.update(path)
                out[name].append(rec)

    cal = cs.load_calendar(d)
    rows = []
    for name, *_ in RULES:
        df = pd.DataFrame(out[name])
        if not len(df):
            continue
        v = df["exit_ret"]
        win = (v > 0).mean() * 100
        aw = v[v > 0].mean()
        al = v[v <= 0].mean()
        be = abs(al) / (aw + abs(al)) * 100
        cap, eq, used = cs.simulate2(df, cal, init=100000.0, pct=PCT)
        rows.append({
            "规则": name, "笔数": len(df), "胜率%": round(win, 2),
            "均值%": round(v.mean(), 3), "中位%": round(v.median(), 2),
            "平均盈利%": round(aw, 2), "平均亏损%": round(al, 2),
            "盈亏比": round(aw / abs(al), 2), "保本胜率%": round(be, 1),
            "止盈": int((df["way"] == "止盈").sum()),
            "止损": int((df["way"] == "止损").sum()),
            "到期": int((df["way"] == "到期").sum()),
            "平均持有": round(df["exit_day"].mean(), 1),
            "最差%": round(v.min(), 2), "最好%": round(v.max(), 2),
            "年化%": round(cap["年化%"], 2), "回撤%": round(cap["最大回撤%"], 2),
            "跳过率%": round(cap["跳过"] / (cap["跳过"] + cap["笔数"]) * 100, 1),
        })
        df.to_csv(os.path.join(d.output, f"_exitrule_{name.split()[0]}.csv"), index=False)
    res = pd.DataFrame(rows)
    print(res.to_string(index=False))
    res.to_csv(os.path.join(d.output, "出场规则对比_20261204.csv"), index=False, encoding="utf-8-sig")

    # 只看趋势策略（不含弱市反弹），和「65% 那版」同口径
    rows2 = []
    for name, *_ in RULES:
        df = pd.DataFrame(out[name])
        df = df[df.strat == "daily"]
        v = df["exit_ret"]
        aw = v[v > 0].mean()
        al = v[v <= 0].mean()
        cap, _, _ = cs.simulate2(df, cal, init=100000.0, pct=PCT)
        rows2.append({"规则": name, "笔数": len(df), "胜率%": round((v > 0).mean() * 100, 2),
                      "均值%": round(v.mean(), 3), "盈亏比": round(aw / abs(al), 2),
                      "保本胜率%": round(abs(al) / (aw + abs(al)) * 100, 1),
                      "年化%": round(cap["年化%"], 2), "回撤%": round(cap["最大回撤%"], 2)})
    res2 = pd.DataFrame(rows2)
    print("\n== 只含趋势策略（daily）==")
    print(res2.to_string(index=False))
    res2.to_csv(os.path.join(d.output, "出场规则对比_daily_20261204.csv"), index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
