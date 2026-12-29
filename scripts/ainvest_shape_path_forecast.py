# -*- coding: utf-8 -*-
"""形态匹配 → 预测选中信号未来 30 交易日的走势 / 终点收益 / 最高涨幅 / 最大跌幅。

口径（与 ainvest_shape_study.ret30 一致）：
- 入场 = 信号次日(entryDate)开盘，持有 30 个交易日（入场日起第 30 根 K 线收盘卖出），
  路径与极值都相对入场日开盘价，价格用复权 OHLC。
- 匹配：与 ainvest_shape_predict 相同（25 根收盘路径相关，严格早于信号日，top200，相似度平方加权）。

用法：
  python scripts/ainvest_shape_path_forecast.py --date 2026-11-04 --tick MTSI
  python scripts/ainvest_shape_path_forecast.py --validate 2026   # 全样本校准检验
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
sys.path.insert(0, BASE)

from scripts.ainvest_shape_kline import build_paths  # noqa: E402

K = 200
N_BARS = 25
HOLD = 30


def load_bars(tick, cache={}):
    if tick in cache:
        return cache[tick]
    p = "data/bars/%s.csv.gz" % tick
    if not os.path.exists(p):
        cache[tick] = None
        return None
    b = pd.read_csv(p, usecols=["date", "open", "high", "low", "close", "adjclose"])
    b["date"] = b["date"].astype(str)
    b = b.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    f = (b["adjclose"] / b["close"]).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    o = (b["open"] * f).values.astype(np.float64)
    h = (b["high"] * f).values.astype(np.float64)
    l = (b["low"] * f).values.astype(np.float64)
    c = b["adjclose"].values.astype(np.float64)
    res = dict(dates=b["date"].values, pos={d: i for i, d in enumerate(b["date"].values)}, o=o, h=h, l=l, c=c)
    cache[tick] = res
    return res


def fwd_of(tick, entry_date):
    """返回入场日开盘起 30 日：逐日收盘路径 pc[30]、累计最高 ph[30]、累计最低 pl[30]。不满 30 日为 None。"""
    bb = load_bars(tick)
    if bb is None:
        return None
    j = bb["pos"].get(str(entry_date))
    if j is None or j + HOLD - 1 >= len(bb["c"]):
        return None
    base = bb["o"][j]
    if not base > 0:
        return None
    c = bb["c"][j:j + HOLD] / base - 1
    h = bb["h"][j:j + HOLD] / base - 1
    l = bb["l"][j:j + HOLD] / base - 1
    return c, np.maximum.accumulate(h), np.minimum.accumulate(l)


def prep_df():
    df = pd.read_csv("output/ainvest_es_shape.csv")
    df = df[df.ret30.notna()].reset_index(drop=True)
    df = df.iloc[np.argsort(df.signalDate.values, kind="stable")].reset_index(drop=True)
    return df


def neighbour_set(df, date, tick, P, okm, k=K):
    hit = df[(df.signalDate == date) & (df.tick == tick)]
    if hit.empty:
        raise SystemExit("未找到该信号: %s %s" % (date, tick))
    qi = hit.index.values[0]
    sp = int((df.signalDate < date).values.sum())
    S = P[:sp] @ P[qi]
    S = np.where(okm[:sp], S, -np.inf)
    kk = min(k, sp)
    part = np.argpartition(-S, kk - 1)[:kk]
    order = part[np.argsort(-S[part])]
    sims = S[order].astype(np.float64)
    pool = df.iloc[order].copy()
    pool["sim"] = sims * 100
    return qi, pool, sims


def summarize(pool, sims, qh=None):
    """pool 邻居 + 相似度 → 预期路径分位、终点/极值分位。"""
    pc, ph, pl = [], [], []
    keep = []
    for i, r in enumerate(pool.itertuples(index=False)):
        fw = fwd_of(r.tick, r.entryDate)
        if fw is None:
            continue
        keep.append(i)
        pc.append(fw[0]); ph.append(fw[1]); pl.append(fw[2])
    pc, ph, pl = np.array(pc), np.array(ph), np.array(pl)
    w = np.clip(sims[keep], 0, None) ** 2
    w = w / w.sum() if w.sum() > 0 else np.ones(len(keep)) / len(keep)
    out = dict(n=len(keep))
    out["end"] = dict(med=np.median(pc[:, -1]), mean=pc[:, -1].mean(), wmean=(pc[:, -1] * w).sum(),
                      p10=np.quantile(pc[:, -1], .10), p25=np.quantile(pc[:, -1], .25),
                      p75=np.quantile(pc[:, -1], .75), p90=np.quantile(pc[:, -1], .90),
                      win=float((pc[:, -1] > 0).mean()))
    out["gain"] = dict(med=np.median(ph[:, -1]), mean=ph[:, -1].mean(), p25=np.quantile(ph[:, -1], .25),
                       p75=np.quantile(ph[:, -1], .75), p90=np.quantile(ph[:, -1], .90))
    out["dd"] = dict(med=np.median(pl[:, -1]), mean=pl[:, -1].mean(), p25=np.quantile(pl[:, -1], .25),
                     p75=np.quantile(pl[:, -1], .75), p10=np.quantile(pl[:, -1], .10))
    out["path"] = dict(
        med=np.median(pc, axis=0) * 100, mean=pc.mean(axis=0) * 100,
        p25=np.quantile(pc, .25, axis=0) * 100, p75=np.quantile(pc, .75, axis=0) * 100,
        p10=np.quantile(pc, .10, axis=0) * 100, p90=np.quantile(pc, .90, axis=0) * 100,
        wmean=(pc * w[:, None]).sum(0) * 100,
        gmed=np.median(ph, axis=0) * 100, dmed=np.median(pl, axis=0) * 100)
    out["detail"] = pd.DataFrame(dict(
        tick=pool.tick.values[keep], signalDate=pool.signalDate.values[keep],
        entryDate=pool.entryDate.values[keep], strategy=pool.strategyCode.values[keep],
        sim=pool.sim.values[keep], weight=w,
        end_ret=pc[:, -1] * 100, max_gain=ph[:, -1] * 100, max_dd=pl[:, -1] * 100,
        actual_ret30=pool.ret30.values[keep]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--tick")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--validate", default="", help="年份，如 2026；做全样本校准检验")
    ap.add_argument("--no-plot", action="store_true")
    args = ap.parse_args()

    df = prep_df()
    paths, ok = build_paths(df, [N_BARS])
    P, okm = paths[N_BARS], ok[N_BARS]

    if args.validate:
        run_validate(df, P, okm, args.validate)
        return

    if not (args.date and args.tick):
        raise SystemExit("需要 --date 与 --tick，或用 --validate 年份")

    qi, pool, sims = neighbour_set(df, args.date, args.tick, P, okm)
    sel = df.iloc[qi]
    sm = summarize(pool, sims)
    d = sm["detail"]

    print("==== 选中信号 ====")
    print("%s 信号日=%s 入场日=%s 策略=%s/%s 市场=%s" % (
        sel.tick, sel.signalDate, sel.entryDate, sel.strategyCode, sel.source, sel.marketState))
    print("形态匹配池：日期 < %s 的历史信号，top%d 邻居中 %d 条有完整 30 日行情" % (args.date, K, sm["n"]))
    print("（入场=信号次日开盘，价格复权；路径为相对入场开盘的累计收益）")

    fw = fwd_of(sel.tick, sel.entryDate)
    print("\n==== 预期（等权，括号内为 25%~75% 分位）====")
    e, g, dd = sm["end"], sm["gain"], sm["dd"]
    print("30日后收盘收益: 中位 %+.2f%% (%.2f%% ~ %.2f%%)  均值 %+.2f%%  相似加权 %+.2f%%" % (
        e["med"] * 100, e["p25"] * 100, e["p75"] * 100, e["mean"] * 100, e["wmean"] * 100))
    print("  分位: P10 %+.1f%% / P25 %+.1f%% / P50 %+.1f%% / P75 %+.1f%% / P90 %+.1f%%  上涨概率 %.1f%%" % (
        e["p10"] * 100, e["p25"] * 100, e["med"] * 100, e["p75"] * 100, e["p90"] * 100, e["win"] * 100))
    print("30日内最高涨幅: 中位 %+.2f%% (%.2f%% ~ %.2f%%)  均值 %+.2f%%  P90 %+.2f%%" % (
        g["med"] * 100, g["p25"] * 100, g["p75"] * 100, g["mean"] * 100, g["p90"] * 100))
    print("30日内最大跌幅: 中位 %+.2f%% (%.2f%% ~ %.2f%%)  均值 %+.2f%%  P10 %+.2f%%" % (
        dd["med"] * 100, dd["p25"] * 100, dd["p75"] * 100, dd["mean"] * 100, dd["p10"] * 100))
    print("逐日预期路径（中位，相对入场开盘）：")
    pm = sm["path"]["med"]
    print("  " + "  ".join("D%d:%+.1f%%" % (i + 1, pm[i]) for i in range(0, HOLD)))

    if fw is not None:
        pc, ph, pl = fw
        print("\n==== 实际（已满 30 日）====")
        print("30日后收盘收益: %+.2f%%   30日内最高涨幅: %+.2f%%   最大跌幅: %+.2f%%" % (
            pc[-1] * 100, ph[-1] * 100, pl[-1] * 100))
        print("  vs 预测中位偏差: 终点 %+.2fpp   最高 %+.2fpp   最大跌幅 %+.2fpp" % (
            (pc[-1] - e["med"]) * 100, (ph[-1] - g["med"]) * 100, (pl[-1] - dd["med"]) * 100))
        print("  实际路径: " + " ".join("%.1f" % (x * 100) for x in pc))

    print("\n---- 最像的 %d 条及各自未来 30 日表现 ----" % args.top)
    print("%3s %-10s %-5s %-7s %9s %8s %8s %8s %8s" % ("#", "信号日", "tick", "策略", "相似度", "终点", "最高涨", "最大跌", "原ret30"))
    for i, r in d.head(args.top).iterrows():
        print("%3d %-10s %-5s %-7s %9.2f %+7.1f%% %+7.1f%% %+7.1f%% %+7.1f%%" % (
            i + 1, r.signalDate, r.tick, r.strategy[:7], r.sim, r.end_ret, r.max_gain, r.max_dd, r.actual_ret30))

    fp = "output/ainvest_shape_forecast_%s_%s.csv" % (sel.tick, args.date)
    d.to_csv(fp, index=False, encoding="utf-8-sig")
    print("\n邻居明细: " + fp)

    if not args.no_plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
        plt.rcParams["axes.unicode_minus"] = False
        fig, ax = plt.subplots(figsize=(9.5, 5), dpi=130)
        x = np.arange(1, HOLD + 1)
        p = sm["path"]
        ax.fill_between(x, p["p10"], p["p90"], color="#4a90d9", alpha=.12, label="历史邻居 P10~P90")
        ax.fill_between(x, p["p25"], p["p75"], color="#4a90d9", alpha=.25, label="P25~P75")
        ax.plot(x, p["med"], color="#1f6feb", lw=2.6, label="历史邻居中位路径")
        ax.plot(x, p["gmed"], color="#2ca02c", lw=1.3, ls="--", label="中位最高涨幅（累计）")
        ax.plot(x, p["dmed"], color="#d62728", lw=1.3, ls="--", label="中位最大跌幅（累计）")
        if fw is not None:
            ax.plot(x, fw[0] * 100, color="#111", lw=2.8, label="实际路径（%s 入场）" % sel.entryDate)
            ax.scatter([30], [fw[0][-1] * 100], color="#111", zorder=5)
        ax.axhline(0, color="#888", lw=.8)
        ax.set_xlabel("入场后交易日（1 = 入场日）"); ax.set_ylabel("相对入场开盘收益 %")
        ax.set_title("%s %s 形态匹配预测未来 30 日走势（历史 top%d 邻居中位）" % (sel.tick, sel.signalDate, sm["n"]))
        ax.legend(fontsize=8, loc="best"); ax.grid(alpha=.3)
        fig.tight_layout()
        png = "output/ainvest_shape_forecast_%s_%s.png" % (sel.tick, args.date)
        fig.savefig(png); plt.close(fig)
        print("图: " + png)


def run_validate(df, P, okm, year):
    """全样本校准：每天 walk-forward，对每条信号取 top200 邻居的 forward 指标中位数作为预测，与实际比。"""
    import time
    t0 = time.time()
    # 预取每条信号的 forward（含 top200 邻居所需 → 全量）
    n = len(df)
    fwd_c = np.full((n, HOLD), np.nan, np.float32)
    fwd_h = np.full((n, HOLD), np.nan, np.float32)
    fwd_l = np.full((n, HOLD), np.nan, np.float32)
    for i, r in enumerate(df.itertuples(index=False)):
        fw = fwd_of(r.tick, r.entryDate)
        if fw is not None:
            fwd_c[i], fwd_h[i], fwd_l[i] = fw
    okf = ~np.isnan(fwd_c[:, -1])
    print("forward 有效 %d / %d, %.0fs" % (okf.sum(), n, time.time() - t0), flush=True)

    end_ret = df.ret30.values.astype(np.float64) / 100
    actual_gain = fwd_h[:, -1].astype(np.float64)
    actual_dd = fwd_l[:, -1].astype(np.float64)

    dates = df.signalDate.values
    end_pos = df.groupby("signalDate", sort=True).size().cumsum().values
    day_dates = df.groupby("signalDate", sort=True).size().index.values
    res = dict(date=[], tick=[], pred_end=[], pred_gain=[], pred_dd=[], pred_gain_p75=[], pred_dd_p25=[],
               end=[], gain=[], dd=[])
    sp = 0
    for d, ep in zip(day_dates, end_pos):
        if d < year + "-01-01" or d > year + "-12-31":
            sp = ep
            continue
        rows = np.arange(sp, ep)
        H = np.arange(sp)
        S = P[rows] @ P[:sp].T
        S = np.where(okm[:sp], S, -np.inf)
        kk = min(K, sp)
        for ii, qi in enumerate(rows):
            if not (okm[qi] and okf[qi]):
                continue
            s = S[ii]
            part = np.argpartition(-s, kk - 1)[:kk]
            nb = part[okf[part]]
            if len(nb) < 30:
                continue
            res["date"].append(d); res["tick"].append(df.tick.values[qi])
            res["pred_end"].append(np.median(end_ret[nb]))
            res["pred_gain"].append(np.median(actual_gain[nb]))
            res["pred_dd"].append(np.median(actual_dd[nb]))
            res["pred_gain_p75"].append(np.quantile(actual_gain[nb], .75))
            res["pred_dd_p25"].append(np.quantile(actual_dd[nb], .25))
            res["end"].append(end_ret[qi]); res["gain"].append(actual_gain[qi]); res["dd"].append(actual_dd[qi])
        sp = ep
    r = pd.DataFrame(res)
    print("验证样本 %d 条, %.0fs" % (len(r), time.time() - t0))
    for name, pcol, acol in [("终点30日收益", "pred_end", "end"), ("30日内最高涨幅", "pred_gain", "gain"),
                             ("30日内最大跌幅", "pred_dd", "dd")]:
        pr = r[pcol].values * 100; ac = r[acol].values * 100
        print("%s: 预测中位均值 %+.2f%%  实际均值 %+.2f%%  MAE %.2fpp  偏差 %+.2fpp  Spearman %.3f" % (
            name, np.median(pr), ac.mean(), np.mean(np.abs(pr - ac)), np.mean(pr - ac), spearmanr(pr, ac).statistic))
    pr, ac = r.pred_end.values * 100, r.end.values * 100
    print("终点收益方向命中率: %.1f%%" % ((np.sign(pr) == np.sign(ac)).mean() * 100))
    r.to_csv("output/ainvest_shape_forecast_validate_%s.csv" % year, index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
