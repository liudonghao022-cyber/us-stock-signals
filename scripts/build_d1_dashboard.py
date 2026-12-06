# -*- coding: utf-8 -*-
"""生成 D1 的看板数据：signals_d1.js + capital_d1.js + dist_d1.js + pathstats_d1.js。

数据源：output/D1_MA60回踩_信号.csv（49,548 条）+ data/bars。
用法: python scripts/build_d1_dashboard.py
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

import path_stats  # noqa: E402
from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402

XMIN, XMAX, NBIN = -20.0, 20.0, 160


def main():
    d = mdirs("美股", create=True)
    dd = os.path.join(d.base, "dashboard", "data")
    sig = pd.read_csv(os.path.join(d.output, "D1_MA60回踩_信号.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"], univ["name"].fillna("")))

    rows, paths = [], []
    bad_keys = set()          # 拆股/数据跳变污染的样本，直接从统计里剔除
    for code, g in sig.groupby("code"):
        df = engine.load_bars(d.bars, code)
        if df is None:
            continue
        ratio = (df["adjclose"] / df["close"]).to_numpy(float)
        O = df["open"].to_numpy(float) * ratio
        H = df["high"].to_numpy(float) * ratio
        L = df["low"].to_numpy(float) * ratio
        C = df["adjclose"].to_numpy(float)
        V = df["V"].to_numpy(float) if "V" in df else df["volume"].to_numpy(float)
        rawC = df["close"].to_numpy(float)
        rawO = df["open"].to_numpy(float)
        pos = {dt: i for i, dt in enumerate(df["date"].astype(str))}
        n = len(df)
        vma5 = pd.Series(V).rolling(5).mean().to_numpy()
        # 单日收盘跳变 >2 倍（或 <1/2）= 未复权的拆股/合股，持有窗口跨过它的样本不可信
        jump = np.zeros(n, dtype=bool)
        if n > 1:
            rr = C[1:] / np.where(C[:-1] == 0, np.nan, C[:-1])
            jump[1:] = np.nan_to_num((rr > 2) | (rr < 0.5), nan=False).astype(bool)
        for r in g.itertuples():
            i = pos.get(str(r.date)); ie = pos.get(str(r.entry_date))
            if i is None or ie is None or ie >= n:
                continue
            entry = O[ie]
            if entry <= 0:
                continue
            if jump[ie:min(ie + 30, n)].any():
                bad_keys.add((code, str(r.date)))
                continue
            last = min(ie + 29, n - 1)
            cl = C[ie:last + 1] / entry - 1
            hi = H[ie + 1:last + 1] / entry - 1
            lo = L[ie + 1:last + 1] / entry - 1
            paths.append((code, str(r.date), float(entry), float(r.exit_ret), int(r.exit_day)))
            rows.append({
                "c": code, "n": names.get(code, code), "b": "", "d": str(r.date), "e": str(r.entry_date),
                "cl": round(float(rawC[i]), 2), "en": round(float(rawO[ie]), 3),
                "r1": round(float(C[min(ie + 1, n - 1)] / entry - 1) * 100, 2),
                "r5": round(float(C[min(ie + 5, n - 1)] / entry - 1) * 100, 2),
                "r15": round(float(C[min(ie + 15, n - 1)] / entry - 1) * 100, 2),
                "r30": None if pd.isna(r.r30) else round(float(r.r30), 2),
                "rn": round(float(C[-1] / entry - 1) * 100, 2),
                "hd": int(n - 1 - ie),
                "ex": round(float(r.exit_ret), 2), "exd": int(r.exit_day), "exw": str(r.exit_way),
                "s": 0, "p": "MA60回踩", "pa": "MA60回踩",
                "pc": round(float(rawC[i] / rawC[i - 1] - 1) * 100, 2) if i > 0 else 0.0,
                "vr": round(float(V[i] / vma5[i]), 2) if np.isfinite(vma5[i]) and vma5[i] > 0 else 0.0,
                "at": 0.0, "ad": 0, "dm": 0.0, "g6": 0.0,
                "_hi": float(hi.max()) if len(hi) else 0.0,
                "_lo": float(lo.min()) if len(lo) else 0.0,
                "_path": [round(float(x) * 100, 2) for x in cl],
            })

    out = pd.DataFrame(rows)
    table = out.drop(columns=["_hi", "_lo", "_path"])
    with io.open(os.path.join(dd, "signals_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_D1=")
        json.dump(table.to_dict(orient="records"), f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"D1 {len(table):,} 条 -> data/signals_d1.js")

    # ---------- 分布 ----------
    gain = out["_hi"].to_numpy() * 100
    dd_ = out["_lo"].to_numpy() * 100
    edges = np.linspace(XMIN, XMAX, NBIN + 1)
    centers = ((edges[:-1] + edges[1:]) / 2).round(2).tolist()
    bw = (XMAX - XMIN) / NBIN

    def pack(x, key):
        # 与 dist.js / dist_daily.js 同口径：hist 与 norm 都是概率密度
        hist = np.histogram(np.clip(x, XMIN, XMAX), edges)[0] / (len(x) * bw)
        mu, sd = float(np.mean(x)), float(np.std(x))
        pdf = np.exp(-0.5 * ((np.array(centers) - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
        return {"hist": [round(float(v), 5) for v in hist],
                "norm": [round(float(v), 5) for v in pdf],
                "mu": round(mu, 2), "median": round(float(np.median(x)), 2), "sd": round(sd, 2),
                key: round(float((x > 0).mean() * 100 if key == "pos_share" else (x < 0).mean() * 100), 1)}

    payload = {"n": int(len(out)), "xmin": XMIN, "xmax": XMAX, "centers": centers,
               "gain": pack(gain, "pos_share"), "dd": pack(dd_, "neg_share")}
    with io.open(os.path.join(dd, "dist_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__DIST_D1=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("分布 -> data/dist_d1.js")

    # ---------- 路径分位数 + 规则扫描（复用 path_stats） ----------
    sig2 = sig.copy()
    if bad_keys:
        keep = [k not in bad_keys for k in zip(sig2["code"], sig2["date"])]
        sig2 = sig2[keep].copy()
        print(f"剔除拆股跳变污染样本 {len(bad_keys):,} 条（{len(sig)-len(sig2):,}）")
    sig2["stop_adj"] = np.nan
    pth_rows, path_arrays = path_stats.build_paths(d, sig2)
    pth_rows.to_csv(os.path.join(d.output, "D1_持仓路径.csv"), index=False, encoding="utf-8-sig")
    QS = path_stats.QS
    pth_rows["max_gain"] = pth_rows[["d%d" % k for k in range(1, 31)]].max(axis=1)
    q = pd.DataFrame({"分位": [f"{x}%" for x in QS],
                      "最大涨幅%": [round(float(np.percentile(pth_rows["max_gain"], x)), 2) for x in QS],
                      "最大跌幅%": [round(float(np.percentile(pth_rows["min_dd"] if "min_dd" in pth_rows else pth_rows["max_dd"], x)), 2) for x in QS]}) \
        if "max_dd" in pth_rows else None
    # path_stats.build_paths 返回 max_gain / max_dd 两列
    q = pd.DataFrame({"分位": [f"{x}%" for x in QS],
                      "最大涨幅%": [round(float(np.percentile(pth_rows["max_gain"], x)), 2) for x in QS],
                      "最大跌幅%": [round(float(np.percentile(pth_rows["max_dd"], x)), 2) for x in QS]})
    extra = pd.DataFrame({"分位": ["平均", "中位", "最大", "最小"],
                          "最大涨幅%": [round(pth_rows["max_gain"].mean(), 2), round(pth_rows["max_gain"].median(), 2),
                                    round(pth_rows["max_gain"].max(), 2), round(pth_rows["max_gain"].min(), 2)],
                          "最大跌幅%": [round(pth_rows["max_dd"].mean(), 2), round(pth_rows["max_dd"].median(), 2),
                                    round(pth_rows["max_dd"].max(), 2), round(pth_rows["max_dd"].min(), 2)]})
    q = pd.concat([q, extra], ignore_index=True)

    rules = []
    r, w, dy = path_stats.simulate(path_arrays, None, None)
    rules.append(path_stats.summarize("基线：持满 30 日", r, w, dy))
    r, w, dy = path_stats.simulate(path_arrays, 8.0, -15.0)
    rules.append(path_stats.summarize("清仓标准：8% 止盈 / -15% 止损 / 30 日到期", r, w, dy))
    for sl in (-8, -10, -12, -15, -18, -20):
        r, w, dy = path_stats.simulate(path_arrays, None, sl)
        rules.append(path_stats.summarize(f"固定止损 {sl}%", r, w, dy))
    for pct in QS:
        tp = round(float(np.percentile(pth_rows["max_gain"], pct)), 2)
        r, w, dy = path_stats.simulate(path_arrays, tp, None)
        rules.append(path_stats.summarize(f"止盈 = p{pct} (+{tp:.2f}%)", r, w, dy))
    payload = {"q": q.to_dict(orient="records"), "rules": rules}
    with io.open(os.path.join(dd, "pathstats_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__PATHSTATS_D1=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("路径分位数/规则 -> data/pathstats_d1.js")

    # ---------- 资金（每笔等额 $10,000） ----------
    # 原来用「1 股 × 复权建仓价」：D1 无价格上限，拆股前几百上千美元一股的票会主导盈亏，
    # 等权收益 +0.6%，1 股口径却能算成 -2.6%，方向和量级都失真。
    UNIT = 10000.0
    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    cpos = {x: i for i, x in enumerate(cal)}
    daily_cap = np.zeros(len(cal)); daily_cnt = np.zeros(len(cal)); new_cap = np.zeros(len(cal))
    pnl, cnt_by_month = {}, {}
    for code, date, entry, xret, xday in paths:
        i0 = cpos.get(str(date))
        if i0 is None:
            continue
        i_in = min(i0 + 1, len(cal) - 1)                 # 建仓日 = 信号日下一交易日
        i1 = min(i0 + int(xday), len(cal) - 1)           # 第 xday 个交易日平仓
        daily_cap[i_in] += UNIT; daily_cnt[i_in] += 1
        # 当天进当天出（xday=1）时 i1 == i_in：加与减落在同一根 K 线上净额为 0。
        # 原来写成 if i1 > i_in 才减，这类单子只加不减，并发持仓会一直累积。
        daily_cap[i1] -= UNIT; daily_cnt[i1] -= 1
        new_cap[i_in] += UNIT
        key = cal[i1][:7]
        pnl[key] = pnl.get(key, 0.0) + UNIT * xret / 100.0
        cnt_by_month[key] = cnt_by_month.get(key, 0) + 1
    cap_run = np.cumsum(daily_cap); cnt_run = np.cumsum(daily_cnt)
    dfd = pd.DataFrame({"date": cal, "cap": cap_run, "cnt": cnt_run, "new": new_cap})
    dfd["ym"] = dfd["date"].str[:7]
    g = dfd.groupby("ym").agg(avg_cap=("cap", "mean"), avg_cnt=("cnt", "mean"), new_n=("new", "sum"))
    g["pnl"] = [pnl.get(m, 0.0) for m in g.index]
    g["ret"] = np.where(g["avg_cap"] > 0, g["pnl"] / g["avg_cap"] * 100, np.nan)
    months = []
    for ym, r in g.iterrows():
        months.append({"月份": ym, "平均在持仓位数": round(float(r["avg_cnt"]), 1),
                       "月均在持本金_1股": round(float(r["avg_cap"]), 0),
                       "当月平仓笔数": int(cnt_by_month.get(ym, 0)),
                       "当月盈亏_1股": round(float(r["pnl"]), 2),
                       "月度收益率%": None if pd.isna(r["ret"]) else round(float(r["ret"]), 2)})
    total_pnl = sum(pnl.values())
    nm = len(months)
    valid_rows = [m for m in months if m["月度收益率%"] is not None]
    nv = len(valid_rows)
    avg_cap = float(np.mean([m["月均在持本金_1股"] for m in valid_rows])) if nv else 0.0
    avg_pnl = total_pnl / nv if nv else 0.0
    avg_ret = float(np.mean([m["月度收益率%"] for m in valid_rows])) if nv else 0.0
    valid = [m["月度收益率%"] for m in valid_rows]
    peak_i = int(np.argmax(cap_run))
    overall = {"n": len(paths), "days": len(cal), "months": nm, "all_months": nm,
               "sizing": f"每笔等额 ${UNIT:,.0f}", "unit": UNIT,
               "avg_month_capital_1": round(avg_cap, 0), "avg_month_new_1": 0,
               "avg_positions": round(float(g["avg_cnt"].mean()), 1), "avg_month_pnl_1": round(avg_pnl, 2),
               "avg_month_ret": round(avg_ret, 2),
               "annual_ret": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "simple_annual": round(avg_ret * 12, 2),
               "annual_irr": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "peak_capital_1": round(float(cap_run[peak_i]), 0), "peak_date": cal[peak_i],
               "win_months": int(sum(1 for v in valid if v > 0)), "valid_months": len(valid)}
    with io.open(os.path.join(dd, "capital_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__CAPITAL_D1=")
        json.dump({"months": months, "overall": overall}, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("资金 -> data/capital_d1.js")

    # 2026-12-06 加守卫：本脚本会重写 signals_d1.js，冲掉 enrich_signals.py /
    # patch_dynamic_stops.py 补的 r0~r30 与 tpx/slx。手动单跑时必须自动补回，
    # 否则看板 D1 的 0日%~30日% 会整片空白。
    from _ensure_enriched import ensure
    ensure()


if __name__ == "__main__":
    main()
