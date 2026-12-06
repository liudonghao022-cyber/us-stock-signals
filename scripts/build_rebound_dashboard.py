# -*- coding: utf-8 -*-
"""弱市反弹 —— 独立策略的看板数据生成脚本。

2026-12-04 从 build_daily_model_dashboard.py 拆出：反弹不再是「每日精选」内嵌分支，
而是一条独立策略，拥有独立的信号表与看板下拉项。

输入  output/弱市反弹_信号.csv      （由 scripts/build_weak_rebound.py 生成，
                                      含 2R 止盈 / 结构止损 / 10 日的完整退出计算）
输出  output/弱市反弹_最终.csv
      dashboard/data/signals_rebound.js
      dashboard/data/dist_rebound.js
      dashboard/data/capital_rebound.js

出场规则（与趋势策略的 4×ATR/2×ATR 完全不同，不要混用）：
  止损 = 信号日最低价 − 0.3×ATR（至少留 3% 空间）
  止盈 = 入场价 + 2×止损距离，单笔硬顶 +8%
  到期 = 持有 10 个交易日
全部退出价 / 退出日 / 退出方式已由 build_weak_rebound.py 算好，本脚本只做复权换算与打包。

用法: python scripts/build_rebound_dashboard.py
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
from lib import engine  # noqa: E402
from lib.paths import mdirs  # noqa: E402
import path_stats  # noqa: E402

XMIN, XMAX, NBIN = -20.0, 20.0, 160
HS = list(range(31))
UNIT = 10000.0


def main():
    d = mdirs("美股", create=True)
    DD = os.path.join(d.base, "dashboard", "data")
    src = os.path.join(d.output, "弱市反弹_信号.csv")
    if not os.path.exists(src):
        print("缺少 output/弱市反弹_信号.csv，请先跑 scripts/build_weak_rebound.py")
        return
    reb = pd.read_csv(src, dtype={"code": str})
    reb["date"] = reb["date"].astype(str)
    reb["entry_date"] = reb["entry_date"].astype(str)
    print(f"弱市反弹独立信号 {len(reb)} 条，覆盖 {reb['date'].nunique()} 天")

    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"], univ["name"].fillna("")))

    rows, paths = [], []
    for code, g in reb.groupby("code"):
        b = engine.load_bars(d.bars, code)
        if b is None:
            continue
        ratio = (b["adjclose"] / b["close"]).to_numpy(float)
        O = b["open"].to_numpy(float) * ratio
        C = b["adjclose"].to_numpy(float)
        dates = b["date"].astype(str).to_numpy()
        n = len(C)
        idx = {dt: i for i, dt in enumerate(dates)}
        for r in g.itertuples():
            j0 = idx.get(str(r.entry_date))
            if j0 is None:
                continue
            en = float(r.entry)
            raw_en = en / ratio[j0] if ratio[j0] > 0 else en
            rec = {
                "code": code, "name": names.get(code, code), "date": str(r.date),
                "entry_date": str(r.entry_date), "close": round(float(r.close), 2),
                "entry": round(raw_en, 3), "score": round(float(r.score) * 100, 1),
                "rn": round(float(C[j0] / en - 1) * 100, 2), "hd": int(n - 1 - j0),
                "exit_ret": round(float(r.exit_ret), 2), "exit_day": int(r.exit_day),
                "exit_way": str(r.exit_way), "exit_date": str(r.exit_date),
                "tp_pct": round(float(r.tp_pct), 2), "sl_pct": round(float(r.sl_pct), 2),
                "tp_price": round(float(r.tp) / (ratio[j0] if ratio[j0] > 0 else 1), 3),
                "sl_price": round(float(r.sl) / (ratio[j0] if ratio[j0] > 0 else 1), 3),
                "strat": "rebound", "tp": "弱市反弹",
                "pc": round(float(en / float(r.close) - 1) * 100, 2),
                "at": round(float(r.atr), 2), "vr": round(float(r.vr), 2),
                "dm": round(float(r.dma200), 2), "g6": 0.0,
            }
            for h in HS:
                rec[f"r{h}"] = round(float(C[j0 + h] / en - 1) * 100, 2) if h <= n - 1 - j0 else None
            rows.append(rec)
            paths.append((code, str(r.date), round(raw_en, 3),
                          round(float(r.exit_ret), 2), int(r.exit_day)))

    out = pd.DataFrame(rows).sort_values(["date", "score"], ascending=[True, False])
    out.to_csv(os.path.join(d.output, "弱市反弹_最终.csv"), index=False, encoding="utf-8-sig")
    done = out[out["exit_ret"].notna()]
    v = done["exit_ret"]
    print(f"定稿 {len(out)} 条；已完成 {len(done)}；胜率 {(v > 0).mean()*100:.2f}% "
          f"均值 {v.mean():+.3f}% 持有 {done['exit_day'].mean():.1f} 天")

    def nn(x):
        return None if x is None or pd.isna(x) else float(x)

    arr = [{"c": r.code, "n": r.name, "b": "", "d": r.date, "e": r.entry_date,
            "cl": nn(r.close), "en": nn(r.entry),
            **{f"r{h}": nn(getattr(r, f"r{h}", None)) for h in HS},
            "rn": nn(r.rn), "hd": int(r.hd), "ex": nn(r.exit_ret),
            "exd": nn(r.exit_day), "exw": r.exit_way, "exdt": r.exit_date,
            "tpp": nn(r.tp_pct), "slp": nn(r.sl_pct),
            "tpx": nn(r.tp_price), "slx": nn(r.sl_price),
            "stg": "rebound", "s": int(round(r.score)), "p": r.tp, "pa": r.tp,
            "pc": nn(r.pc), "vr": nn(r.vr), "at": nn(r.at), "ad": 0,
            "dm": nn(r.dm), "g6": nn(r.g6), "tp": r.tp} for r in out.itertuples()]
    with io.open(os.path.join(DD, "signals_rebound.js"), "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_REBOUND=")
        json.dump(arr, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 30 日内收盘路径的最大涨 / 跌幅分布（口径：收盘价，与 daily 的高低价口径不同，独立面板）
    cl = np.array([[nn(getattr(r, f"r{h}", None)) or 0.0 for h in HS
                    if getattr(r, f"r{h}", None) is not None and not pd.isna(getattr(r, f"r{h}", None))]
                   for r in out.itertuples()], dtype=object)
    gain = np.array([max(p) for p in cl if len(p)]) if len(cl) else np.array([0.0])
    dd_ = np.array([min(p) for p in cl if len(p)]) if len(cl) else np.array([0.0])
    edges = np.linspace(XMIN, XMAX, NBIN + 1)
    centers = (edges[:-1] + edges[1:]) / 2

    def pack(x, key):
        bw = (XMAX - XMIN) / NBIN
        hist = np.histogram(np.clip(x, XMIN, XMAX), edges)[0] / (len(x) * bw)
        mu, sd = float(np.mean(x)), float(np.std(x)) or 1.0
        pdf = np.exp(-0.5 * ((centers - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
        return {"hist": [round(float(z), 5) for z in hist], "mu": round(mu, 2),
                "median": round(float(np.median(x)), 2), "sd": round(sd, 2),
                "norm": [round(float(y), 5) for y in pdf],
                key: round(float((x > 0).mean() * 100 if key == "pos_share" else (x < 0).mean() * 100), 1)}

    with io.open(os.path.join(DD, "dist_rebound.js"), "w", encoding="utf-8") as f:
        f.write("window.__DIST_REBOUND=")
        json.dump({"n": int(len(out)), "xmin": XMIN, "xmax": XMAX,
                   "centers": [round(float(x), 2) for x in centers],
                   "gain": pack(gain, "pos_share"), "dd": pack(dd_, "neg_share")},
                  f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 持仓路径分位数（2026-12-06 补齐：此前 pathstats_rebound.js 是孤儿文件，
    # 停在拆分前的 1,688 条旧数据，且无任何脚本会重建）。口径与 dist_rebound 一致：
    # 逐日「收盘价」路径的最大涨/跌幅（与 daily 用高低价口径不同，独立面板）。
    QS = path_stats.QS
    q = pd.DataFrame({"分位": [f"{x}%" for x in QS],
                      "最大涨幅%": [round(float(np.percentile(gain, x)), 2) for x in QS],
                      "最大跌幅%": [round(float(np.percentile(dd_, x)), 2) for x in QS]})
    q = pd.concat([q, pd.DataFrame({"分位": ["平均", "中位", "最大", "最小"],
                                    "最大涨幅%": [round(gain.mean(), 2), round(np.median(gain), 2),
                                              round(gain.max(), 2), round(gain.min(), 2)],
                                    "最大跌幅%": [round(dd_.mean(), 2), round(np.median(dd_), 2),
                                              round(dd_.max(), 2), round(dd_.min(), 2)]})], ignore_index=True)

    # 规则表：用实际出场口径汇总（2R 止盈 / 结构止损 / 10 日到期），
    # 再用逐日路径模拟几种止盈档位作对照，与 daily 面板结构一致。
    rules = []
    er = pd.to_numeric(out["exit_ret"], errors="coerce").dropna()
    ew = out.loc[er.index, "exit_way"].astype(str) if "exit_way" in out else pd.Series([], dtype=str)
    ed = pd.to_numeric(out.loc[er.index, "exit_day"], errors="coerce") if "exit_day" in out else pd.Series([0] * len(er))
    def _summ(name, r, w, dy):
        r = pd.Series(r).dropna()
        if not len(r):
            return {"规则": name, "平均收益%": 0, "中位%": 0, "胜率%": 0, "最大%": 0, "最小%": 0,
                    "平均持有日": 0, "止盈占比%": 0, "止损占比%": 0, "动能占比%": 0, "到期占比%": 0}
        w = pd.Series(w).astype(str).reindex(r.index).fillna("")
        dy = pd.Series(dy).reindex(r.index).fillna(0)
        return {"规则": name, "平均收益%": round(float(r.mean()), 2), "中位%": round(float(r.median()), 2),
                "胜率%": round(float((r > 0).mean() * 100), 1), "最大%": round(float(r.max()), 2),
                "最小%": round(float(r.min()), 2), "平均持有日": round(float(pd.to_numeric(dy).mean()), 1),
                "止盈占比%": round(float((w.str.contains("止盈")).mean() * 100), 1),
                "止损占比%": round(float((w.str.contains("止损")).mean() * 100), 1),
                "动能占比%": round(float((w.str.contains("动能")).mean() * 100), 1),
                "到期占比%": round(float((w.str.contains("到期")).mean() * 100), 1)}
    rules.append(_summ("生产：2R 止盈 / 结构止损 / 10 日", er.values, ew.values, ed.values))
    # 用收盘路径模拟：持满 10 日、以及按分位止盈两种对照
    paths_cl = [list(p) for p in cl if len(p)]
    hold10 = [p[min(9, len(p) - 1)] for p in paths_cl]
    rules.append(_summ("对照：持满 10 日（收盘）", hold10, ["到期"] * len(hold10), [10] * len(hold10)))
    for pct in (50, 80):
        tp = round(float(np.percentile(gain, pct)), 2)
        sim = [next((v for v in p if v >= tp), p[-1]) for p in paths_cl]
        ways = ["止盈" if any(v >= tp for v in p) else "到期" for p in paths_cl]
        rules.append(_summ(f"对照：止盈 +{tp:.2f}%（p{pct}）", sim, ways, [10] * len(sim)))
    with io.open(os.path.join(DD, "pathstats_rebound.js"), "w", encoding="utf-8") as f:
        f.write("window.__PATHSTATS_REBOUND=")
        json.dump({"q": q.to_dict(orient="records"), "rules": rules}, f,
                  ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 独立资金数据：每笔等额 $10,000，按信号日次日起占用、退出日回款
    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    add = np.zeros(len(cal) + 1); sub = np.zeros(len(cal) + 1)
    pnl, cnt_m = {}, {}
    for code, date, entry, xret, xday in paths:
        i0 = pos.get(str(date))
        if i0 is None:
            continue
        i_in = min(i0 + 1, len(cal) - 1)
        i1 = min(i0 + int(xday), len(cal) - 1)
        add[i_in] += UNIT; sub[i1] += UNIT
        m = cal[i1][:7]
        pnl[m] = pnl.get(m, 0.0) + UNIT * xret / 100.0
        cnt_m[m] = cnt_m.get(m, 0) + 1
    cap = np.cumsum(add - sub)[:len(cal)]
    df = pd.DataFrame({"date": cal, "cap": cap})
    df["ym"] = df["date"].str[:7]
    g = df.groupby("ym").agg(avg_cap=("cap", "mean"))
    g["pnl"] = [pnl.get(m, 0.0) for m in g.index]
    g["ret"] = np.where(g["avg_cap"] > 0, g["pnl"] / g["avg_cap"] * 100, np.nan)
    months = [{"月份": ym, "平均在持仓位数": 0.0, "月均在持本金_1股": round(float(r["avg_cap"]), 0),
               "当月平仓笔数": int(cnt_m.get(ym, 0)), "当月盈亏_1股": round(float(r["pnl"]), 2),
               "月度收益率%": None if pd.isna(r["ret"]) else round(float(r["ret"]), 2)}
              for ym, r in g.iterrows()]
    valid = [m["月度收益率%"] for m in months if m["月度收益率%"] is not None]
    overall = {
        "n": len(paths), "days": len(cal), "months": len(valid), "all_months": len(months),
        "unit": UNIT, "sizing": f"每笔等额 ${UNIT:,.0f}",
        "avg_month_capital_1": round(float(np.mean([m["月均在持本金_1股"] for m in months
                                                     if m["月度收益率%"] is not None])) if valid else 0.0, 0),
        "avg_month_new_1": 0, "avg_positions": 0.0,
        "avg_month_pnl_1": round(sum(pnl.values()) / len(valid), 2) if valid else 0.0,
        "avg_month_ret": round(float(np.mean(valid)), 2) if valid else 0.0,
        "annual_ret": round(((1 + np.mean(valid) / 100) ** 12 - 1) * 100, 2) if valid else 0.0,
        "simple_annual": round(float(np.mean(valid)) * 12, 2) if valid else 0.0,
        "annual_irr": round(((1 + np.mean(valid) / 100) ** 12 - 1) * 100, 2) if valid else 0.0,
        "peak_capital_1": round(float(cap.max()), 0), "peak_date": cal[int(np.argmax(cap))],
        "win_months": int(sum(1 for x in valid if x > 0)), "valid_months": len(valid),
    }
    with io.open(os.path.join(DD, "capital_rebound.js"), "w", encoding="utf-8") as f:
        f.write("window.__CAPITAL_REBOUND=")
        json.dump({"months": months, "overall": overall}, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"-> signals_rebound.js / dist_rebound.js / capital_rebound.js / pathstats_rebound.js  ({len(arr)} 条)")


if __name__ == "__main__":
    main()
