# -*- coding: utf-8 -*-
"""把「模型版每日精选」写进看板数据（4×ATR/2×ATR 动态出场，止盈 8% 硬顶，30 日口径）。

输入 output/每日精选_模型_信号.csv（code/date/p，已是每天前 3、walk-forward 样本外）
输出 每日精选_最终.csv、signals_daily.js、capital_daily.js、dist_daily.js、pathstats_daily.js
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

TP, SL, HOLD = 8.0, -15.0, 30   # 仅用于规则对比与展示；撮合用下面的 ATR 动态参数
# 出场改成 ATR 动态：止盈 = 4×ATR20，止损 = -2×ATR20（盈亏比 2:1）
# 2026-12-04 实测（10,153 条，逐笔 + 资金模拟）：
#   固定 6%/-15%      胜率 70.3%  均值 +0.751%  盈亏比 0.51  年化 9.30%  回撤 -26.54%
#   4ATR/2ATR         胜率 42.0%  均值 +0.922%  盈亏比 1.67  年化 9.38%  回撤 -21.74%
#   12%/-6%（固定）   胜率 39.4%  均值 +0.620%  盈亏比 1.79  年化 8.78%  回撤 -16.76%
# 选 4ATR/2ATR：年化持平、回撤少 4.8pp、盈亏比从 0.51 提到 1.67（亏损不再 3 倍于盈利）
# 2026-12-04 追加硬约束：单笔止盈上限 8%（用户定的口径，之前放到 30% 是错的，
#   导致 98.7% 的信号止盈位在 8% 以上、中位 15.4%，一笔赚 12% 很常见）
#   现在 TP = min(4×ATR, 8%)，下限 4%：只有 ATR<2% 的低波动票才会低于 8%
#   加 8% 硬顶后的生产口径：每日精选合计 11,841 条，清仓胜率 51.88% / 均值 +0.6719%
TP_ATR, TP_MIN, TP_MAX = 4.0, 4.0, 8.0
SL_ATR, SL_MIN, SL_MAX = 2.0, 2.5, 12.0
# 弱市每天出几只：0 = 空仓等。2026-12-04 起改为「弱市用反弹策略」（见 build_weak_rebound.py）
# 弱市照做趋势策略：信号均值 -0.08%、破 -15% 概率 30.1%，亏损年里弱市占比 31.2%（盈利年仅 3.1%）
WEAK_N = 0
XMIN, XMAX, NBIN = -20.0, 20.0, 160


def main():
    d = mdirs("美股", create=True)
    DD = os.path.join(d.base, "dashboard", "data")
    # 市场交易日历（用 SPY 的日线；缺 SPY 时退回等权基准日期）
    cal = []
    spy = engine.load_bars(d.bars, "SPY")
    if spy is not None:
        cal = sorted(str(x) for x in spy["date"].astype(str))
    else:
        bf = pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"), dtype={"date": str})
        cal = sorted(bf["date"].unique())
    if cal:
        last = pd.Timestamp(cal[-1])
        nxt = last
        while len(cal) < 1 or nxt <= last:
            nxt = nxt + pd.Timedelta(days=1)
            if nxt.weekday() < 5:
                cal.append(str(nxt.date()))
                break
    print(f"交易日历 {len(cal)} 天，最新 {cal[-1] if cal else '—'}")
    picks = pd.read_csv(os.path.join(d.output, "每日精选_模型_信号.csv"), dtype={"code": str})
    picks["date"] = picks["date"].astype(str)
    # 市场分档：强市前 3、弱市按 WEAK_N（默认 0 = 空仓）
    ew = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    ok = dict(zip(ew["date"], ew["ok"].astype(bool)))
    keep = []
    for dt, g in picks.groupby("date"):
        n = 3 if ok.get(dt, False) else WEAK_N
        if n <= 0:
            continue
        keep.append(g.sort_values("p", ascending=False).head(n))
    picks = pd.concat(keep).reset_index(drop=True) if keep else picks.iloc[:0]
    picks["strat"] = "daily"
    # 弱市反弹：指数 < MA200 时改用逆势短打（scripts/build_weak_rebound.py）
    # 与趋势策略完全独立的一套规则：深跌 + 止跌 K 线 + 大盘企稳，止损=信号日低点-0.3ATR
    reb_path = os.path.join(d.output, "弱市反弹_信号.csv")
    n_reb = 0
    if os.path.exists(reb_path):
        reb = pd.read_csv(reb_path, dtype={"code": str})
        reb["date"] = reb["date"].astype(str)
        weak_days = {dt for dt, v in ok.items() if not v}
        reb = reb[reb["date"].isin(weak_days)].copy()
        if len(reb):
            reb["strat"] = "rebound"
            reb["p"] = reb["score"]
            reb = reb.rename(columns={"atr": "atrv", "dma200": "dmv"})
            picks = pd.concat([picks, reb], ignore_index=True)
            n_reb = len(reb)
            print(f"弱市反弹并入 {n_reb} 条，覆盖 {reb['date'].nunique()} 天")
    # 实时信号并入（有数据就按已有天数算，不等待 30 天）
    live_path = os.path.join(d.output, "每日精选_最新.csv")
    if os.path.exists(live_path):
        lv = pd.read_csv(live_path, dtype={"code": str})
        lv["date"] = lv["date"].astype(str)
        lv = lv[~lv.set_index(["code", "date"]).index.isin(picks.set_index(["code", "date"]).index)]
        lv["weak"] = lv["weak"].astype(bool)
        if WEAK_N <= 0:
            lv = lv[~lv["weak"]]
        picks = pd.concat([picks, lv[["code", "date", "p"]]], ignore_index=True)
    print(f"分档 + 实时共 {len(picks)} 条（强 3 / 弱 {WEAK_N}）")
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    names = dict(zip(univ["symbol"], univ["name"].fillna("")))

    HS = list(range(31))
    rows, paths = [], []
    for code, g in picks.groupby("code"):
        b = engine.load_bars(d.bars, code)
        if b is None:
            continue
        ratio = (b["adjclose"] / b["close"]).to_numpy(float)
        O = b["open"].to_numpy(float) * ratio
        H = b["high"].to_numpy(float) * ratio
        L = b["low"].to_numpy(float) * ratio
        C = b["adjclose"].to_numpy(float)
        V = b["volume"].to_numpy(float)
        rawO = b["open"].to_numpy(float)
        rawC = b["close"].to_numpy(float)
        dates = b["date"].astype(str).to_numpy()
        n = len(C)
        idx = {dt: i for i, dt in enumerate(dates)}
        vma5 = pd.Series(V).rolling(5).mean().to_numpy()
        ma60 = pd.Series(C).rolling(60).mean().to_numpy()
        tr = np.maximum(H - L, np.maximum(np.abs(H - np.roll(C, 1)), np.abs(L - np.roll(C, 1))))
        atr20 = pd.Series(tr).rolling(20).mean().to_numpy()
        for r in g.itertuples():
            i = idx.get(r.date)
            if i is None:
                continue
            rec = {"code": code, "name": names.get(code, code), "date": r.date,
                   "entry_date": None, "close": round(float(rawC[i]), 2), "entry": None,
                   "score": round(float(r.p) * 100, 1), "rn": None, "hd": 0,
                   "exit_ret": None, "exit_day": None, "exit_way": "待入场",
                   "exit_date": None, "tp_pct": None, "sl_pct": None,
                   "tp_price": None, "sl_price": None,
                   "strat": getattr(r, "strat", "daily"),
                   "pc": round(float(C[i] / C[i - 1] - 1) * 100, 2) if i > 0 else 0.0,
                   "at": round(float(atr20[i] / C[i] * 100), 2) if np.isfinite(atr20[i]) and C[i] > 0 else 0.0,
                   "dm": round(float(C[i] / ma60[i] - 1) * 100, 2) if np.isfinite(ma60[i]) and ma60[i] > 0 else 0.0,
                   "g6": round(float(C[i] / C[i - 60] - 1) * 100, 2) if i >= 60 else 0.0,
                   "tp": "每日精选",
                   "vr": round(float(V[i] / vma5[i]), 2) if np.isfinite(vma5[i]) and vma5[i] > 0 else 0.0}
            for h in HS:
                rec[f"r{h}"] = None
            # ---- 弱市反弹：出场已由 build_weak_rebound.py 按「信号日低点-0.3ATR」算好 ----
            if getattr(r, "strat", "daily") == "rebound":
                ed = str(r.entry_date)
                j0 = idx.get(ed)
                if j0 is None:
                    continue
                en = float(r.entry)
                raw_en = en / ratio[j0] if ratio[j0] > 0 else en
                rec.update({
                    "entry_date": ed, "entry": round(raw_en, 3), "strat": "rebound",
                    "tp": "弱市反弹", "hd": int(n - 1 - j0),
                    "at": round(float(r.atrv), 2) if pd.notna(r.atrv) else 0.0,
                    "dm": round(float(r.dmv), 2) if pd.notna(r.dmv) else 0.0,
                    "tp_pct": round(float(r.tp_pct), 2), "sl_pct": round(float(r.sl_pct), 2),
                    "tp_price": round(float(r.tp) / (ratio[j0] if ratio[j0] > 0 else 1), 3),
                    "sl_price": round(float(r.sl) / (ratio[j0] if ratio[j0] > 0 else 1), 3),
                    "exit_ret": round(float(r.exit_ret), 2), "exit_day": int(r.exit_day),
                    "exit_way": str(r.exit_way), "exit_date": str(r.exit_date),
                    "rn": round(float(C[j0] / en - 1) * 100, 2) if j0 < n else None,
                })
                for h in HS:
                    if h <= n - 1 - j0:
                        rec[f"r{h}"] = round(float(C[j0 + h] / en - 1) * 100, 2)
                paths.append((code, r.date, round(raw_en, 3),
                              round(float(r.exit_ret), 2), int(r.exit_day)))
                rows.append(rec)
                continue
            # 建仓日 = 信号日之后的「下一个交易日」（按市场交易日历，不是次日）
            nxt = None
            for x in cal:
                if x > r.date:
                    nxt = x
                    break
            if nxt is None:
                rows.append(rec)
                continue
            rec["entry_date"] = nxt
            j = idx.get(nxt)
            if j is None:
                rows.append(rec)          # 交易日历有、但该股当天没数据（停牌/未更新）→ 待入场
                continue
            gap = O[j] / C[i] - 1
            if gap >= 0.01:                      # 次日高开 ≥1% 放弃
                continue
            entry = O[j]
            if entry <= 0:
                continue
            avail = n - 1 - j                     # 已可用的持有交易日数
            rec["entry_date"] = str(dates[j])
            rec["entry"] = round(float(rawO[j]), 3)
            rec["hd"] = int(avail + 1)
            for h in HS:
                if h <= avail:
                    rec[f"r{h}"] = round(float(C[j + h] / entry - 1) * 100, 2)
            rec["rn"] = round(float(C[-1] / entry - 1) * 100, 2)
            # ATR 动态出场：波动大的票给更宽的止损，波动小的收紧
            _atr = float(atr20[i] / C[i] * 100) if np.isfinite(atr20[i]) and C[i] > 0 else 4.0
            tp_pct = min(max(TP_ATR * _atr, TP_MIN), TP_MAX)
            sl_pct = -min(max(SL_ATR * _atr, SL_MIN), SL_MAX)
            rec["tp_pct"] = round(tp_pct, 2)
            rec["sl_pct"] = round(sl_pct, 2)
            rec["tp_price"] = round(float(entry * (1 + tp_pct / 100)), 3)
            rec["sl_price"] = round(float(entry * (1 + sl_pct / 100)), 3)
            ret, days, way, exdate = None, None, "持有中", None
            for m in range(j, min(j + HOLD, n)):
                d_ = m - j + 1
                if L[m] <= entry * (1 + sl_pct / 100):
                    ret = sl_pct / 100 if O[m] >= entry * (1 + sl_pct / 100) else O[m] / entry - 1
                    days, way, exdate = d_, "止损", str(dates[m])
                    break
                if H[m] >= entry * (1 + tp_pct / 100):
                    ret = tp_pct / 100 if O[m] <= entry * (1 + tp_pct / 100) else O[m] / entry - 1
                    days, way, exdate = d_, "止盈", str(dates[m])
                    break
            if ret is None and avail >= HOLD - 1:
                ret, days, way = C[j + HOLD - 1] / entry - 1, HOLD, "到期"
                exdate = str(dates[j + HOLD - 1])
            if ret is not None:
                rec["exit_ret"] = round(ret * 100, 2)
                rec["exit_day"] = int(days)
                rec["exit_way"] = way
                rec["exit_date"] = exdate
                # 与写入 CSV 的值保持完全一致（round 过），否则本脚本的资金模拟
                # 会和 capital_plan.py 读 CSV 算出来的结果差几百美元。
                paths.append((code, r.date, round(float(rawO[j]), 3), round(ret * 100, 2), int(days)))
            else:
                rec["exit_way"] = "持有中"
            rows.append(rec)
    out = pd.DataFrame(rows).sort_values(["date", "score"], ascending=[True, False])
    out.to_csv(os.path.join(d.output, "每日精选_最终.csv"), index=False, encoding="utf-8-sig")
    done = out[out["exit_ret"].notna()]
    v = done["exit_ret"]
    print(f"定稿 {len(out)} 条，覆盖 {out['date'].nunique()} 天；已完成 {len(done)}，持有中 {len(out)-len(done)}")
    print(f"胜率 {(v>0).mean()*100:.2f}%  均值 {v.mean():+.3f}%  中位 {v.median():+.2f}%  持有 {done['exit_day'].mean():.1f} 天")

    def nn(x):
        return None if x is None or pd.isna(x) else float(x)
    arr = [{"c": r.code, "n": r.name, "b": "", "d": r.date,
            "e": r.entry_date if isinstance(r.entry_date, str) else None,
            "cl": nn(r.close), "en": nn(r.entry),
            **{f"r{h}": nn(getattr(r, f"r{h}", None)) for h in HS},
            "rn": nn(r.rn), "hd": int(r.hd),
            "ex": nn(r.exit_ret), "exd": nn(r.exit_day), "exw": r.exit_way,
            "exdt": r.exit_date if isinstance(r.exit_date, str) else None,
            "tpp": nn(r.tp_pct), "slp": nn(r.sl_pct),
            "tpx": nn(r.tp_price), "slx": nn(r.sl_price),
            "stg": getattr(r, "strat", "daily"),
            "s": int(round(r.score)), "p": r.tp, "pa": r.tp,
            "pc": nn(r.pc), "vr": r.vr, "at": nn(r.at), "ad": 0,
            "dm": nn(r.dm), "g6": nn(r.g6), "tp": r.tp} for r in out.itertuples()]
    with io.open(os.path.join(DD, "signals_daily.js"), "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_DAILY=")
        json.dump(arr, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 路径分位 + 规则 + 分布 + 资金（只用已完成退出的）
    sig2 = out[out["exit_ret"].notna()][["code", "date", "entry_date", "entry"]].copy()
    sig2["stop_adj"] = np.nan
    pth, path_arrays = path_stats.build_paths(d, sig2)
    pth.to_csv(os.path.join(d.output, "每日精选_持仓路径.csv"), index=False, encoding="utf-8-sig")
    gain = pth["max_gain"].to_numpy(); dd_ = pth["max_dd"].to_numpy()
    edges = np.linspace(XMIN, XMAX, NBIN + 1); centers = (edges[:-1] + edges[1:]) / 2

    def pack(x, key):
        # 与 V3 的 dist.js 同口径：hist/norm 都输出「概率密度」，纵轴才叫得对
        bw = (XMAX - XMIN) / NBIN
        hist = np.histogram(np.clip(x, XMIN, XMAX), edges)[0] / (len(x) * bw)
        mu, sd = float(np.mean(x)), float(np.std(x))
        pdf = np.exp(-0.5 * ((centers - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
        return {"hist": [round(float(v), 5) for v in hist],
                "mu": round(mu, 2), "median": round(float(np.median(x)), 2),
                "sd": round(sd, 2), "norm": [round(float(y), 5) for y in pdf],
                key: round(float((x > 0).mean() * 100 if key == "pos_share" else (x < 0).mean() * 100), 1)}
    with io.open(os.path.join(DD, "dist_daily.js"), "w", encoding="utf-8") as f:
        f.write("window.__DIST_DAILY=")
        json.dump({"n": int(len(pth)), "xmin": XMIN, "xmax": XMAX,
                   "centers": [round(float(x), 2) for x in centers],
                   "gain": pack(gain, "pos_share"), "dd": pack(dd_, "neg_share")},
                  f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    QS = path_stats.QS
    q = pd.DataFrame({"分位": [f"{x}%" for x in QS],
                      "最大涨幅%": [round(float(np.percentile(gain, x)), 2) for x in QS],
                      "最大跌幅%": [round(float(np.percentile(dd_, x)), 2) for x in QS]})
    q = pd.concat([q, pd.DataFrame({"分位": ["平均", "中位", "最大", "最小"],
                                    "最大涨幅%": [round(gain.mean(), 2), round(np.median(gain), 2),
                                              round(gain.max(), 2), round(gain.min(), 2)],
                                    "最大跌幅%": [round(dd_.mean(), 2), round(np.median(dd_), 2),
                                              round(dd_.max(), 2), round(dd_.min(), 2)]})], ignore_index=True)
    rules = []
    r, w, dy = path_stats.simulate(path_arrays, None, None)
    rules.append(path_stats.summarize("基线：持满 30 日", r, w, dy))
    r, w, dy = path_stats.simulate(path_arrays, 8.0, -15.0)
    rules.append(path_stats.summarize("模型精选：8% 止盈 / -15% 止损 / 30 日", r, w, dy))
    for pct in QS:
        tp = round(float(np.percentile(gain, pct)), 2)
        r, w, dy = path_stats.simulate(path_arrays, tp, None)
        rules.append(path_stats.summarize(f"止盈 = p{pct} (+{tp:.2f}%)", r, w, dy))
    with io.open(os.path.join(DD, "pathstats_daily.js"), "w", encoding="utf-8") as f:
        f.write("window.__PATHSTATS_DAILY=")
        json.dump({"q": q.to_dict(orient="records"), "rules": rules}, f,
                  ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    cal = sorted(pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"),
                             dtype={"date": str}).query("horizon == 1")["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    # 资金口径：每笔等额 UNIT 美元。
    # 原来的「1 股/笔」会被复权后的高价票放大（SCO 复权价 $3,000+、ZSL $4,000+），
    # 一笔顶几十笔，月度收益率能到 -75%，完全不能当组合收益看。
    UNIT = 10000.0
    add = np.zeros(len(cal) + 1); sub = np.zeros(len(cal) + 1)
    ev = np.zeros(len(cal) + 1); ev2 = np.zeros(len(cal) + 1)
    pnl, cnt_m = {}, {}
    for code, date, entry, xret, xday in paths:
        i0 = pos.get(str(date))
        if i0 is None:
            continue
        i_in = min(i0 + 1, len(cal) - 1)          # 资金占用从建仓日开始，不是信号日
        i1 = min(i0 + int(xday), len(cal) - 1)
        add[i_in] += UNIT; sub[i1] += UNIT; ev[i_in] += 1; ev2[i1] += 1
        m = cal[i1][:7]
        pnl[m] = pnl.get(m, 0.0) + UNIT * xret / 100.0
        cnt_m[m] = cnt_m.get(m, 0) + 1
    cap = np.cumsum(add - sub)[:len(cal)]; cnt = np.cumsum(ev - ev2)[:len(cal)]
    df = pd.DataFrame({"date": cal, "cap": cap, "cnt": cnt}); df["ym"] = df["date"].str[:7]
    g = df.groupby("ym").agg(avg_cap=("cap", "mean"), avg_cnt=("cnt", "mean"))
    g["pnl"] = [pnl.get(m, 0.0) for m in g.index]
    g["ret"] = np.where(g["avg_cap"] > 0, g["pnl"] / g["avg_cap"] * 100, np.nan)
    months = [{"月份": ym, "平均在持仓位数": round(float(r["avg_cnt"]), 1),
               "月均在持本金_1股": round(float(r["avg_cap"]), 0),
               "当月平仓笔数": int(cnt_m.get(ym, 0)),
               "当月盈亏_1股": round(float(r["pnl"]), 2),
               "月度收益率%": None if pd.isna(r["ret"]) else round(float(r["ret"]), 2)}
              for ym, r in g.iterrows()]
    total = sum(pnl.values())
    valid = [m["月度收益率%"] for m in months if m["月度收益率%"] is not None]
    # 分母只能是「真正有持仓的月份」：原口径用全部自然月（含 2010 年前的空月份），
    # 会把月均盈亏和月均收益率摊薄 20% 以上。
    act = len(valid)
    avg_cap = float(np.mean([m["月均在持本金_1股"] for m in months if m["月度收益率%"] is not None])) if act else 0.0
    avg_pnl = total / act if act else 0.0
    avg_ret = float(np.mean(valid)) if valid else 0.0
    peak = int(np.argmax(cap))

    # ================= 真实资金模拟 =================
    # 上面那套「每笔等额 $10,000」是无限资金假设：10975 条全成交、不复利。
    # 这里改成能执行的版本：固定本金 INIT，每笔 = 上一日净值 × pct（pct=1/槽位），
    # 逐日盯市（现金 + 持仓按 d1..d30 收盘价估值），现金不足就跳过该信号。
    # 槽位由信号频率推导，与 scripts/capital_plan.py 同口径，两者结果应一致。
    INIT = 100000.0
    # 压力测试用：--fee=0.3 表示每笔双边佣金+滑点合计 0.3%（回测默认零成本，是乐观的）
    FEE = 0.0
    for _a in sys.argv[1:]:
        if _a.startswith("--fee="):
            FEE = float(_a.split("=", 1)[1])
    hold_avg = float(np.mean([p[4] for p in paths])) if paths else 20.0
    conc = max(1.0, (len(paths) / (len(cal) / 21.0)) * hold_avg / 21.0)
    slots = round(max(3.0, min(conc, 40.0)), 2)
    pct = 1.0 / slots
    pth_idx = {}
    for r in pth.itertuples():
        pth_idx[(r.code, str(r.date))] = np.array(
            [getattr(r, f"d{k}", np.nan) for k in range(1, 31)], dtype=float)

    pos_i = {dt: i for i, dt in enumerate(cal)}
    by_entry = {}
    for code, date, entry, xret, xday in paths:
        i0 = pos_i.get(str(date))
        if i0 is None or not np.isfinite(entry) or entry <= 0:
            continue
        i_in = min(i0 + 1, len(cal) - 1)
        by_entry.setdefault(i_in, []).append((code, str(date), float(entry), float(xret) - FEE, int(xday)))

    cash = INIT
    opens, last_eq = [], INIT
    eqc = np.zeros(len(cal)); usedc = np.zeros(len(cal))
    n_taken = n_skip = 0
    for t in range(len(cal)):
        keep = []
        for o in opens:
            if o["xi"] <= t:
                cash += o["shares"] * o["entry"] * (1 + o["xret"] / 100.0)
            else:
                keep.append(o)
        opens = keep
        for code, date, entry, xret, xday in by_entry.get(t, []):
            budget = last_eq * pct
            if cash < budget:
                n_skip += 1
                continue
            shares = int(budget // entry)
            if shares <= 0:
                n_skip += 1
                continue
            cost = shares * entry
            cash -= cost
            p = pth_idx.get((code, date))
            opens.append({"t0": t, "xi": min(t + xday, len(cal) - 1), "shares": shares,
                          "entry": entry, "xret": xret, "path": p, "cost": cost})
            n_taken += 1
        val = 0.0
        cst = 0.0
        for o in opens:
            k = min(t - o["t0"], 29)
            d = o["path"][k] if (o["path"] is not None and 0 <= k < 30) else np.nan
            val += o["shares"] * o["entry"] * (1 + (0.0 if not np.isfinite(d) else d) / 100.0)
            cst += o["cost"]
        eqc[t] = cash + val
        usedc[t] = cst
        last_eq = eqc[t]
    pk = np.maximum.accumulate(eqc)
    dd = (eqc / pk - 1) * 100
    yrs = len(cal) / 252.0
    cagr = (eqc[-1] / INIT) ** (1 / yrs) - 1 if eqc[-1] > 0 else -1.0
    print(f"真实资金：本金 ${INIT:,.0f}  槽位 {slots}  每笔 {pct*100:.2f}%  "
          f"成交 {n_taken} / 跳过 {n_skip}（{n_skip/max(n_taken+n_skip,1)*100:.1f}%）  "
          f"期末 ${eqc[-1]:,.0f}  年化 {cagr*100:.2f}%  回撤 {dd.min():.2f}%")

    # 当前市场状态（弱市空仓时页面上会出现大段空白，必须显式说明）
    _ew = ew.sort_values("date").iloc[-1]
    _idx = float(_ew["index"]) if pd.notna(_ew["index"]) else None
    _ma = float(_ew["ma200"]) if pd.notna(_ew["ma200"]) else None
    regime = {"ok": bool(_ew["ok"]), "date": str(_ew["date"]),
              "index": _idx, "ma200": _ma,
              "gap": round((_idx / _ma - 1) * 100, 2) if (_idx and _ma) else None,
              "weak_n": WEAK_N, "tp": TP, "sl": SL, "hold": HOLD}

    overall = {"n": len(paths), "days": len(cal), "months": act,
               "all_months": len(months), "unit": UNIT,
               "sizing": f"每笔等额 ${UNIT:,.0f}",
               "avg_month_capital_1": round(avg_cap, 0), "avg_month_new_1": 0,
               "avg_positions": round(float(g["avg_cnt"].mean()), 1),
               "avg_month_pnl_1": round(avg_pnl, 2), "avg_month_ret": round(avg_ret, 2),
               "annual_ret": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "simple_annual": round(avg_ret * 12, 2),
               "annual_irr": round(((1 + avg_ret / 100) ** 12 - 1) * 100, 2),
               "peak_capital_1": round(float(cap[peak]), 0), "peak_date": cal[peak],
               "win_months": int(sum(1 for x in valid if x > 0)), "valid_months": act,
               # 可执行口径（资金约束 + 复利 + 逐日盯市）
               "real_init": INIT, "real_end": round(float(eqc[-1]), 0),
               "real_total": round((eqc[-1] / INIT - 1) * 100, 2),
               "real_annual": round(cagr * 100, 2),
               "real_max_dd": round(float(dd.min()), 2),
               "real_avg_used": round(float(usedc.mean()), 0),
               "real_peak_used": round(float(usedc.max()), 0),
               "real_slots": slots, "real_pct": round(pct * 100, 2),
               "taken": n_taken, "skipped": n_skip,
               "skip_rate": round(n_skip / max(n_taken + n_skip, 1) * 100, 1),
               "regime": regime}
    with io.open(os.path.join(DD, "capital_daily.js"), "w", encoding="utf-8") as f:
        f.write("window.__CAPITAL_DAILY=")
        json.dump({"months": months, "overall": overall}, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("signals/panel 数据已更新")


if __name__ == "__main__":
    main()
