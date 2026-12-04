# -*- coding: utf-8 -*-
"""V3 / K7 / K6 三套策略 × 市场过滤口径（无过滤 / 等权 / SPY / 任一 / 都要）对照。

- 信号：V3 与 K7 用不加市场过滤的 signals_noma.csv（7,272 条），K7 = 其中含「突破回踩」的信号；
        K6 用 output/早晨之星/signals_k6.csv（113 条，已是等权过滤后的结果，只能做子集）。
- 离场：+8% 止盈 / 结构止损与 −15% 取更低者 / 30 日。
- 资金：100,000 起，每笔 = 净值 × 3%，现金不足跳过；双边 5bp；逐日盯市复利。

用法: python scripts/strategy_filter_compare.py
输出: output/策略过滤对照.csv / _资金曲线.csv
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

PCT = 0.03
COST = 0.0005
INIT = 100_000.0


def spy_ok(d):
    b = engine.load_bars(d.bars, "SPY")
    c = b["adjclose"].astype(float)
    ma = c.rolling(200).mean()
    ok = (c > ma).fillna(False)
    return dict(zip(b["date"].astype(str), ok))


def exits_from_bars(d, sig, maxd=30, tp=1.08, sl=-15.0):
    """给每条信号算 entry / exit_ret / exit_day / 路径。"""
    out = []
    for code, g in sig.groupby("code"):
        df = engine.load_bars(d.bars, code)
        if df is None:
            continue
        ratio = (df["adjclose"] / df["close"]).to_numpy(float)
        O = df["open"].to_numpy(float) * ratio
        H = df["high"].to_numpy(float) * ratio
        L = df["low"].to_numpy(float) * ratio
        C = df["adjclose"].to_numpy(float)
        pos = {dt: i for i, dt in enumerate(df["date"].astype(str))}
        n = len(df)
        for r in g.itertuples():
            i = pos.get(str(r.entry_date))
            if i is None or i >= n:
                continue
            entry = O[i]
            if entry <= 0:
                continue
            stop = float(r.stop_adj) if pd.notna(getattr(r, "stop_adj", np.nan)) else np.nan
            use = min((stop / entry - 1) * 100, sl) if (np.isfinite(stop) and stop > 0) else sl
            ret, days = None, 0
            for j in range(i, min(i + maxd, n)):
                days = j - i + 1
                if L[j] <= entry * (1 + use / 100):
                    px = O[j] if O[j] < entry * (1 + use / 100) else entry * (1 + use / 100)
                    ret = px / entry - 1
                    break
                if H[j] >= entry * tp:
                    px = O[j] if O[j] > entry * tp else entry * tp
                    ret = px / entry - 1
                    break
            if ret is None:
                ret = C[min(i + maxd - 1, n - 1)] / entry - 1
            last = min(i + maxd - 1, n - 1)
            path = np.array([(C[j] / entry - 1) * 100 for j in range(i, last + 1)])
            out.append({"code": code, "date": str(r.date), "entry_date": str(r.entry_date),
                        "entry": float(entry), "exit_ret": float(ret * 100),
                        "exit_day": int(days), "path": path,
                        "k7": "突破回踩" in str(r.pattern)})
    return out


def load_k6(d):
    k = pd.read_csv(os.path.join(d.output, "早晨之星", "signals_k6.csv"), dtype={"code": str})
    k["date"] = k["date"].astype(str)
    k["entry_date"] = k["entry_date"].astype(str)
    out = []
    for r in k.itertuples():
        if pd.isna(getattr(r, "exit_ret", np.nan)):
            continue
        path = np.array([getattr(r, f"d{i}", np.nan) for i in range(1, 31)], dtype=float)
        out.append({"code": r.code, "date": r.date, "entry_date": r.entry_date,
                    "entry": float(r.entry), "exit_ret": float(r.exit_ret),
                    "exit_day": int(r.exit_day), "path": path, "k7": False})
    return out


def sim(trades, cal, name):
    pos = {x: i for i, x in enumerate(cal)}
    n = len(cal)
    by_day = {}
    for t in trades:
        i = pos.get(t["entry_date"])
        if i is not None:
            by_day.setdefault(i, []).append(t)
    cash, opens, last_eq = INIT, [], INIT
    eq = np.zeros(n)
    used = np.zeros(n)
    taken = 0
    for t in range(n):
        keep = []
        for o in opens:
            if o["xi"] <= t:
                cash += o["value"] * (1 + o["xret"] / 100) * (1 - COST)
            else:
                keep.append(o)
        opens = keep
        for tr in by_day.get(t, []):
            budget = last_eq * PCT
            if cash < budget or budget <= 0:
                continue
            taken += 1
            cash -= budget * (1 + COST)
            opens.append({"xi": min(t + tr["exit_day"], n - 1), "value": budget,
                          "xret": tr["exit_ret"], "path": tr["path"], "t0": t})
        val = cst = 0.0
        for o in opens:
            k = min(t - o["t0"] - 1, 29)
            dd = o["path"][k] if (k >= 0 and k < len(o["path"])) else 0.0
            if not np.isfinite(dd):
                dd = 0.0
            val += o["value"] * (1 + dd / 100)
            cst += o["value"]
        eq[t] = cash + val
        used[t] = cst
        last_eq = eq[t]
    ddv = (eq / np.maximum.accumulate(eq) - 1) * 100
    years = n / 252.0
    cagr = (eq[-1] / INIT) ** (1 / years) - 1 if eq[-1] > 0 else -1
    r = pd.Series(eq).pct_change().dropna()
    rets = pd.Series([t["exit_ret"] for t in trades])
    return {"策略": name[0], "口径": name[1], "成交": taken,
            "胜率%": round((rets > 0).mean() * 100, 2), "均值%": round(rets.mean(), 3),
            "年化%": round(cagr * 100, 2), "最大回撤%": round(ddv.min(), 2),
            "夏普": round(r.mean() / r.std() * np.sqrt(252), 2),
            "平均敞口%": round((used / eq).mean() * 100, 1)}, eq


def main():
    d = mdirs("美股", create=True)
    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    ew = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    ew_ok = dict(zip(ew["date"], ew["ok"].astype(bool)))
    sp_ok = spy_ok(d)

    def okmap(kind, date):
        e = ew_ok.get(date, False)
        s = sp_ok.get(date, False)
        return {"none": True, "ew": e, "spy": s, "any": e or s, "both": e and s}[kind]

    sig = pd.read_csv(os.path.join(d.output, "signals_noma.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    v3_tr = exits_from_bars(d, sig)
    k7_tr = [t for t in v3_tr if t["k7"]]
    k6_tr = load_k6(d)
    print(f"V3 {len(v3_tr)} · K7 {len(k7_tr)} · K6 {len(k6_tr)}")

    rows, curves = [], {}
    for strat, trades in (("V3", v3_tr), ("K7", k7_tr), ("K6", k6_tr)):
        for kind in ("none", "ew", "spy", "any", "both"):
            sub = [t for t in trades if okmap(kind, t["date"])]
            if not sub:
                continue
            m, eq = sim(sub, cal, (strat, {"none": "无过滤", "ew": "等权", "spy": "SPY",
                                           "any": "任一", "both": "都要"}[kind]))
            rows.append(m)
            curves[f"{strat}-{kind}"] = eq
    tab = pd.DataFrame(rows)
    tab.to_csv(os.path.join(d.output, "策略过滤对照.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(curves, index=cal).to_csv(os.path.join(d.output, "策略过滤对照_资金曲线.csv"),
                                           encoding="utf-8-sig")
    print(tab.to_string(index=False))


if __name__ == "__main__":
    main()
