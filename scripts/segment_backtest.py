# -*- coding: utf-8 -*-
"""分版本 × 分区间回测：V0 / V2 / V3 在 5 年段、逐年、全样本上的表现。

三种口径并列（同一份信号、同一天进场，只差资金怎么放）：
  【单笔】每条信号当一笔独立交易，算术平均 → 反映选股本身的期望
  【前5·档位】每日股单最多 5 只，每只固定占 1/5 资金，没票就留现金 → 产品实际用法
  【前5·全仓】当日若出票就把资金等权铺满 → 稀疏日会变成单票重仓（压力测试）

调仓：5 个交易日一块，块内持有到期，块间复利，未扣交易成本。
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

VERSIONS = [("V0 改造前", "signals_v0.csv"), ("V2 默认", "signals.csv"),
            ("V3 精选", "signals_v3.csv")]
SEGMENTS = [("2005-2009", 2005, 2009), ("2010-2014", 2010, 2014),
            ("2015-2019", 2015, 2019), ("2020-2024", 2020, 2024),
            ("2025-2026", 2025, 2026)]
BLOCK = 5
TOP_N, MIN_SCORE = 5, 60


def attach_bench(df, path):
    if not os.path.exists(path):
        return df
    b = pd.read_csv(path, dtype={"date": str})
    bm = {(r["date"], int(r["horizon"])): r["median"] for _, r in b.iterrows()}
    for h in (1, 5, 30):
        df[f"b{h}"] = [bm.get(x, np.nan) for x in df["date"]]
        df[f"e{h}"] = (pd.to_numeric(df[f"r{h}"], errors="coerce") - df[f"b{h}"]).round(2)
    return df


def rank_top(df):
    d = df[df["score"] >= MIN_SCORE].copy()
    d = d.sort_values(["date", "score", "vr"], ascending=[True, False, True])
    d["rank"] = d.groupby("date").cumcount() + 1
    return d[d["rank"] <= TOP_N]


def block_series(d, block_ids, sizing):
    """区间内每个 5 日块的投资收益率（缺块=空仓 0）。"""
    d = d.dropna(subset=["r5", "entry_pos"]).copy()
    if d.empty or not block_ids:
        return pd.Series(dtype=float)
    d["block"] = (d["entry_pos"] // BLOCK).astype(int)
    g = d.groupby("block")["r5"]
    if sizing == "slot":          # 每只 1/5 资金
        s = g.sum() / TOP_N
    else:                          # 当期等权满仓
        s = g.mean()
    return (s / 100.0).reindex(range(int(block_ids[0]), int(block_ids[-1]) + 1)).fillna(0.0)


def equity_metrics(rets, n_days):
    if len(rets) == 0:
        return dict(区间收益=np.nan, 年化=np.nan, 最大回撤=np.nan, 块胜率=np.nan)
    eq = np.concatenate([[1.0], np.cumprod(1 + rets.values)])
    cum = eq[-1] - 1
    years = n_days / 252.0
    ann = (1 + cum) ** (1 / years) - 1 if years > 0 and cum > -1 else np.nan
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    return dict(区间收益=round(cum * 100, 1), 年化=round(ann * 100, 1),
                最大回撤=round(dd * 100, 1), 块胜率=round((rets > 0).mean() * 100, 1))


def wr(s):
    s = pd.to_numeric(s, errors="coerce").dropna()
    return round((s > 0).mean() * 100, 1) if len(s) else np.nan


def main():
    d = mdirs("美股", create=True)
    b = pd.read_csv(d.benchmark, dtype={"date": str})
    cal = sorted(b[b["horizon"] == 1]["date"].unique())
    pos = {x: i for i, x in enumerate(cal)}
    ALLB = list(range(0, len(cal) // BLOCK + 1))

    cond = pd.DataFrame([
        ("基础池", "上市满 N 根 K 线", "60 根", "60 根", "60 根"),
        ("基础池", "停牌 / 一字涨停 / 无成交", "剔除", "剔除", "剔除"),
        ("基础池", "看跌形态剔除：E1 高位大阴线 / E2 三只乌鸦 / E3 看跌吞没 / E4 乌云盖顶 / E5 长上影",
         "剔除", "剔除", "剔除"),
        ("基础池", "事件冷却：单日涨跌≥8% 或跳空≥5% 之后", "3 日不开新仓", "3 日不开新仓", "3 日不开新仓"),
        ("基础池", "60 日涨幅上限（过热剔除）", "80%", "80%", "◆ 40%"),
        ("趋势", "T1 收盘 > MA20 > MA60", "必须", "必须", "必须"),
        ("趋势", "T2 MA20 向上、MA60 不向下", "必须", "必须", "必须"),
        ("趋势", "T3 均线多头排列 MA5>MA10>MA20>MA60", "必须", "必须", "必须"),
        ("趋势", "T4 距 MA60 偏离上限", "20%", "20%", "◆ 10%"),
        ("动能", "M1 DIF > DEA 且 DIF > -0.05", "必须", "必须", "必须"),
        ("动能", "M2 MACD 红柱放大", "必须", "必须", "必须"),
        ("动能", "M3 DIF 上翘", "必须", "必须", "必须"),
        ("量能", "V1 量比 1.5~5.0", "必须", "必须", "必须"),
        ("触发（任一）", "K1 大阳线：涨幅≥max(3%, 1.5×ATR20) 且实体>60% 振幅", "可用", "可用", "可用"),
        ("触发（任一）", "K2 看涨吞没", "可用", "可用", "可用"),
        ("触发（任一）", "K3 红三兵", "可用", "可用", "可用"),
        ("触发（任一）", "K4 一阳穿多线（实体>2%）", "可用", "可用", "可用"),
        ("准入", "股价下限", "3 美元", "3 美元", "3 美元"),
        ("准入", "20 日日均成交额下限", "500 万", "◆ 2000 万", "2000 万"),
        ("准入", "ATR20 波动率上限", "不限", "◆ 4%", "4%"),
        ("入场", "建仓价", "次日开盘", "次日开盘", "次日开盘"),
        ("入场", "次日高开 ≥3%", "放弃", "放弃", "放弃"),
        ("入场", "次日停牌 / 一字板", "放弃", "放弃", "放弃"),
        ("打分", "总分 = 趋势35 + 动能30 + 形态25 + 量能10", "100 分制", "100 分制", "100 分制"),
        ("股单", "每日取总分前 N 只", "5", "5", "5"),
    ], columns=["分组", "规则", "V0 改造前", "V2 默认", "V3 精选"])

    data_rows, seg_rows, year_rows = [], [], []
    for label, fn in VERSIONS:
        fp = os.path.join(d.output, fn)
        if not os.path.exists(fp):
            print(f"跳过 {label}: 缺 {fn}")
            continue
        df = pd.read_csv(fp, dtype={"code": str, "symbol": str})
        df["date"] = df["date"].astype(str)
        df = attach_bench(df, d.benchmark)
        df["entry_pos"] = df["entry_date"].astype(str).map(pos)
        df["年份"] = df["date"].str[:4].astype(int)
        top = rank_top(df)

        for mode, dd in [("全部信号", df), ("每日前5", top)]:
            per_day = dd.groupby("date").size()
            yc = dd.groupby("年份").size()
            row = {
                "版本": label, "口径": mode,
                "区间": f"{dd['date'].min()} ~ {dd['date'].max()}",
                "笔数": len(dd), "有信号天数": int(per_day.size),
                "覆盖率%": round(per_day.size / len(cal) * 100, 1),
                "日均笔数(全交易日)": round(len(dd) / len(cal), 2),
                "日均笔数(有信号日)": round(len(dd) / per_day.size, 2),
                "年均笔数": round(len(dd) / len(yc), 0),
                "最多的一年": f"{yc.idxmax()}({yc.max()})",
                "最少的一年": f"{yc.idxmin()}({yc.min()})",
            }
            if mode == "每日前5":
                m1 = equity_metrics(block_series(dd, ALLB, "equal"), len(cal))
                row.update({"组合_区间收益%": m1["区间收益"], "组合_年化%": m1["年化"],
                            "组合_最大回撤%": m1["最大回撤"], "组合_块胜率%": m1["块胜率"]})
            m2 = equity_metrics(block_series(dd, ALLB, "equal"), len(cal))
            row.update({"组合_区间收益%": m2["区间收益"], "组合_年化%": m2["年化"],
                        "组合_最大回撤%": m2["最大回撤"]})
            data_rows.append(row)

            for name, y0, y1 in SEGMENTS:
                sub = dd[(dd["年份"] >= y0) & (dd["年份"] <= y1)]
                if sub.empty:
                    continue
                sp = [p for p in range(len(cal)) if y0 <= int(cal[p][:4]) <= y1]
                bids = [p // BLOCK for p in sp]
                base = {"版本": label, "口径": mode, "区间": name, "笔数": len(sub),
                        "有信号天数": int(sub["date"].nunique()),
                        "1日胜率%": wr(sub["r1"]), "5日胜率%": wr(sub["r5"]),
                        "30日胜率%": wr(sub["r30"]),
                        "5日均值%": round(pd.to_numeric(sub["r5"], errors="coerce").mean(), 2),
                        "30日均值%": round(pd.to_numeric(sub["r30"], errors="coerce").mean(), 2),
                        "30日超额中位%": round(pd.to_numeric(sub["e30"], errors="coerce").median(), 2)}
                if mode == "每日前5":
                    m1 = equity_metrics(block_series(sub, bids, "equal"), len(sp))
                    base.update({"组合_区间收益%": m1["区间收益"], "组合_年化%": m1["年化"],
                                 "组合_最大回撤%": m1["最大回撤"]})
                m2 = equity_metrics(block_series(sub, bids, "equal"), len(sp))
                base.update({"组合_区间收益%": m2["区间收益"], "组合_年化%": m2["年化"]})
                seg_rows.append(base)

            for y, sub in dd.groupby("年份"):
                sp = [p for p in range(len(cal)) if int(cal[p][:4]) == y]
                bids = [p // BLOCK for p in sp]
                r = {"版本": label, "口径": mode, "年份": int(y), "笔数": len(sub),
                     "有信号天数": int(sub["date"].nunique()),
                     "5日胜率%": wr(sub["r5"]), "30日胜率%": wr(sub["r30"]),
                     "5日均值%": round(pd.to_numeric(sub["r5"], errors="coerce").mean(), 2),
                     "30日均值%": round(pd.to_numeric(sub["r30"], errors="coerce").mean(), 2)}
                if mode == "每日前5":
                    m1 = equity_metrics(block_series(sub, bids, "equal"), len(sp))
                    r.update({"组合_年化%": m1["年化"], "组合_区间收益%": m1["区间收益"]})
                m2 = equity_metrics(block_series(sub, bids, "equal"), len(sp))
                r.update({"组合_年化%": m2["年化"], "组合_区间收益%": m2["区间收益"]})
                year_rows.append(r)

    data, seg, year = pd.DataFrame(data_rows), pd.DataFrame(seg_rows), pd.DataFrame(year_rows)
    for nm, t in [("版本数据情况.csv", data), ("分区回测_五年段.csv", seg),
                  ("分区回测_年度.csv", year), ("版本筛选条件.csv", cond)]:
        t.to_csv(os.path.join(d.output, nm), index=False, encoding="utf-8-sig")

    xl = os.path.join(d.output, "分区回测.xlsx")
    with pd.ExcelWriter(xl, engine="openpyxl") as w:
        data.to_excel(w, sheet_name="版本数据情况", index=False)
        seg.to_excel(w, sheet_name="五年段分区", index=False)
        year.to_excel(w, sheet_name="年度分区", index=False)
        cond.to_excel(w, sheet_name="筛选条件对照", index=False)
        for ws in w.book.worksheets:
            for col in ws.columns:
                cells = list(col)[:400]
                width = max((len(str(c.value)) for c in cells if c.value is not None), default=8)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width * 1.5), 44)
            ws.freeze_panes = "A2"

    def md(t):
        cols = [str(c) for c in t.columns]
        out = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
        for _, r in t.iterrows():
            out.append("| " + " | ".join("" if isinstance(r[c], float) and np.isnan(r[c])
                                         else str(r[c]) for c in t.columns) + " |")
        return "\n".join(out)

    lines = ["# 美股选股条件 版本对比报告（V0 / V2 / V3）\n",
             "- 数据区间：2005-04-06 ~ 2026-11-23（V3 到 2026-11-18）",
             "- 建仓：信号日次日开盘买入；次日高开≥3%、停牌、一字板放弃",
             "- 【单笔】每条信号一笔独立交易，算术平均",
             "- 【组合】资金按周（5 个交易日）等权铺在当期股单上、持有到周末，块间复利；"
             "只出 1~2 只的日子里相当于重仓单票，风险是真实的",
             "- 未扣交易成本与滑点\n",
             "## 一、筛选条件对照（◆ = 与 V0 不同的地方）\n", md(cond), "",
             "## 二、各版本数据情况\n", md(data), "",
             "## 三、五年段分区回测\n", md(seg), "",
             "## 四、年度分区回测\n", md(year), ""]
    with open(os.path.join(d.output, "版本对比报告.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("=== 数据情况（前5 口径）===")
    print(data[data["口径"] == "每日前5"][
        ["版本", "笔数", "有信号天数", "覆盖率%", "日均笔数(全交易日)",
         "组合_区间收益%", "组合_年化%", "组合_最大回撤%", "组合_块胜率%"]].to_string(index=False))
    print("\n=== 数据情况（全部信号）===")
    print(data[data["口径"] == "全部信号"][
        ["版本", "笔数", "日均笔数(全交易日)", "组合_区间收益%", "组合_年化%",
         "组合_最大回撤%"]].to_string(index=False))
    for mode in ["每日前5", "全部信号"]:
        s = seg[seg["口径"] == mode]
        for col in ["组合_年化%", "组合_区间收益%", "30日胜率%", "30日均值%"]:
            if col not in s.columns or s[col].isna().all():
                continue
            print(f"\n=== 五年段 · {mode} · {col} ===")
            print(s.pivot_table(index="区间", columns="版本", values=col, sort=False).to_string())
    print(f"\n-> {xl}")


if __name__ == "__main__":
    main()
