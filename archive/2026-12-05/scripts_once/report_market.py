# -*- coding: utf-8 -*-
"""单市场报告：<市场>/output/ 下的 Excel + CSV + Markdown

用法: python scripts/report_market.py --market A股|美股
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import dailystats  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HORIZONS = [1, 3, 5, 7, 15, 30]
HNAME = {1: "1日", 3: "3日", 5: "5日", 7: "7日", 15: "15日", 30: "30日", "now": "至今"}
TOP_N, MIN_SCORE = 5, 60


def attach_bench(df, path):
    if not os.path.exists(path):
        return df
    b = pd.read_csv(path, dtype={"date": str})
    bm = {(r["date"], int(r["horizon"])): r["median"] for _, r in b.iterrows()}
    df = df.copy()
    for h in HORIZONS:
        df[f"b{h}"] = [bm.get((d, h), np.nan) for d in df["date"]]
        df[f"e{h}"] = (pd.to_numeric(df[f"r{h}"], errors="coerce") - df[f"b{h}"]).round(2)
    df["b_now"] = [bm.get((d, 0), np.nan) for d in df["date"]]
    df["e_now"] = (pd.to_numeric(df["r_now"], errors="coerce") - df["b_now"]).round(2)
    return df


def rank_top(df):
    d = df[df["score"] >= MIN_SCORE].copy()
    d = d.sort_values(["date", "score", "vr"], ascending=[True, False, True])
    d["rank"] = d.groupby("date").cumcount() + 1
    return d[d["rank"] <= TOP_N]


def stats(df, label):
    rows, total = [], len(df)
    for h in HORIZONS + ["now"]:
        col = "r_now" if h == "now" else f"r{h}"
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        if s.empty:
            continue
        row = {"分组": label, "持有期": HNAME[h], "样本数": len(s), "缺失": total - len(s),
               "平均收益%": round(s.mean(), 2), "中位数%": round(s.median(), 2),
               "胜率%": round((s > 0).mean() * 100, 1),
               "最大%": round(s.max(), 2), "最小%": round(s.min(), 2),
               "标准差%": round(s.std(), 2)}
        ec = "e_now" if h == "now" else f"e{h}"
        if ec in df.columns:
            e = pd.to_numeric(df[ec], errors="coerce").dropna()
            row["超额中位数%"] = round(e.median(), 2)
            row["超额胜率%"] = round((e > 0).mean() * 100, 1)
        rows.append(row)
    return pd.DataFrame(rows)


def compare_entry(df):
    rows = []
    for h in [5, 30]:
        a = pd.to_numeric(df[f"r{h}"], errors="coerce").dropna()
        b = pd.to_numeric(df[f"rc{h}"], errors="coerce").dropna()
        rows.append({"持有期": f"{h}日", "样本数": len(b),
                     "信号日收盘建仓 平均%": round(b.mean(), 2),
                     "收盘建仓 胜率%": round((b > 0).mean() * 100, 1),
                     "次日开盘建仓 平均%": round(a.mean(), 2),
                     "次日开盘 胜率%": round((a > 0).mean() * 100, 1),
                     "T+1 差异pp": round(a.mean() - b.mean(), 2)})
    return pd.DataFrame(rows)


def profile_table():
    from lib.profiles import PROFILE

    def fmt(attr, v):
        if attr == "min_price":
            return "不限" if not v else f"{v:g}"
        if attr == "min_adv":
            return "不单独卡" if not v else f"{v/1e4:.0f} 万"
        if attr in ("min_float_cap", "max_float_cap"):
            return "不限" if not v else f"{v:g} 亿"
        if attr in ("big_yang_pct", "pierce_body_pct", "dist_ma60_max", "gain60_max", "gap_skip"):
            return f"{v*100:g}%"
        if attr == "atr_max":
            return "不限" if not v else f"{v*100:g}%"
        if attr == "cooldown_days":
            return "不设冷却" if not v else f"事件后 {v} 日"
        if attr == "entry":
            return "次日开盘（T+1）" if v == "next_open" else "信号日收盘"
        if attr == "exclude_st":
            return "是" if v else "否"
        if attr == "limit_skip":
            return "放弃" if v else "不适用"
        if attr == "min_bars":
            return f"{v} 根"
        return f"{v:g}" if isinstance(v, float) else str(v)

    fields = [("股价下限", "min_price"), ("20日日均成交额", "min_adv"),
              ("流通市值下限", "min_float_cap"), ("流通市值上限", "max_float_cap"),
              ("剔除 ST/退市整理", "exclude_st"), ("上市最少 K 线", "min_bars"),
              ("大阳线基础阈值", "big_yang_pct"), ("大阳线 ATR 倍率（取大）", "big_yang_atr_mult"),
              ("一阳穿多线实体要求", "pierce_body_pct"),
              ("量比下限", "vol_ratio_lo"), ("量比上限", "vol_ratio_hi"),
              ("距 MA60 上限", "dist_ma60_max"), ("60 日涨幅过热线", "gain60_max"),
              ("ATR20 上限（高波动排除）", "atr_max"),
              ("财报/事件冷却", "cooldown_days"), ("入场口径", "entry"),
              ("次日高开放弃线", "gap_skip"), ("次日一字板", "limit_skip")]
    rows = [{"参数": label, "美股": fmt(a, getattr(PROFILE, a))} for label, a in fields]
    return pd.DataFrame(rows)


def md_table(df):
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
    for _, r in df.iterrows():
        cells = ["" if isinstance(r[c], float) and np.isnan(r[c]) else str(r[c]) for c in df.columns]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", default="美股", choices=["美股"])
    ap.add_argument("--signals", default=None, help="信号 CSV 路径（默认 output/signals.csv）")
    ap.add_argument("--profile", default=None, help="参数档名，如 美股-V3（用于参数表）")
    ap.add_argument("--suffix", default="", help="输出文件后缀，如 _V3")
    args = ap.parse_args()
    mk = args.market
    d = mdirs(mk, create=True)
    if args.profile:
        import lib.profiles as _pf
        _pf.PROFILE = _pf.get(args.profile)
        globals()["PROFILE"] = _pf.PROFILE

    sig_path = args.signals or d.signals
    df = pd.read_csv(sig_path, dtype={"code": str, "symbol": str})
    df["date"] = df["date"].astype(str)
    df = attach_bench(df, d.benchmark)
    top = rank_top(df)
    print(f"[{mk}] 信号 {len(df)}，前5股单 {len(top)}")

    rename = {"date": "信号日", "entry_date": "建仓日", "market": "市场", "rank": "当日排名",
              "code": "代码", "name": "名称", "board": "板块", "score": "总分", "pattern": "形态",
              "close": "信号日收盘", "entry": "建仓价(次日开盘)", "pct": "当日涨幅%", "vr": "量比",
              "atr20": "ATR20%", "adv20": "20日均额(万,本币)", "dist_ma60": "距MA60%",
              "gain60": "60日涨幅%", "gap_next": "次日跳空%",
              "r1": "1日%", "r3": "3日%", "r5": "5日%", "r7": "7日%", "r15": "15日%",
              "r30": "30日%", "r_now": "至今%", "max30": "30日内最大涨%", "min30": "30日内最大跌%",
              "hold_days": "至今持有交易日", "e5": "超额5日%", "e30": "超额30日%", "e_now": "超额至今%"}
    keep = ["date", "entry_date", "market", "rank", "code", "name", "board", "score", "pattern",
            "close", "entry", "pct", "vr", "atr20", "adv20", "dist_ma60", "gain60", "gap_next",
            "r1", "r3", "r5", "r7", "r15", "r30", "r_now", "max30", "min30", "hold_days",
            "e5", "e30", "e_now"]
    top_out = top[keep].rename(columns=rename)
    all_out = df[[c for c in keep if c != "rank"]].rename(columns=rename)

    st_all = stats(df, "全部信号")
    st_top = stats(top, "每日前5")
    cmp_entry = compare_entry(df)
    prof = profile_table()

    daily = (top.groupby("date").agg(入选数=("code", "size"),
                                     代码=("code", lambda s: " ".join(s)),
                                     平均分=("score", "mean")).reset_index())
    daily["平均分"] = daily["平均分"].round(1)
    daily.columns = ["日期", "入选数", "代码", "平均分"]

    # ---------------- 每日维度统计 ----------------
    day_detail = dailystats.daily_detail(df)
    cnt_summary, cnt_dist = dailystats.count_distribution(day_detail)
    per_day = dailystats.per_day_distribution(day_detail)
    by_count = dailystats.bucket_table(df)
    hot = dailystats.crowding(df, top=10)
    by_score = dailystats.score_table(df)
    by_pattern = dailystats.pattern_table(df)

    y = df.copy()
    y["年份"] = y["date"].str[:4]
    year = (y.groupby("年份").agg(**{
        "信号数": ("code", "size"), "平均5日": ("r5", "mean"), "平均30日": ("r30", "mean"),
        "30日胜率": ("r30", lambda s: (pd.to_numeric(s, errors="coerce") > 0).mean() * 100),
        "超额30日中位": ("e30", "median")}).reset_index())
    year.columns = ["年份", "信号数", "平均5日%", "平均30日%", "30日胜率%", "超额30日中位%"]
    for c in ["平均5日%", "平均30日%", "30日胜率%", "超额30日中位%"]:
        year[c] = year[c].round(2)

    idx_path = os.path.join(d.output, "市场基准.csv")
    bench = pd.read_csv(idx_path) if os.path.exists(idx_path) else None
    uni_year = None
    uyp = os.path.join(d.output, "universe_by_year.csv")
    if os.path.exists(uyp):
        uni_year = pd.read_csv(uyp, dtype=str)

    recent_dates = sorted(top_out["信号日"].unique())[-20:]
    recent = top_out[top_out["信号日"].isin(recent_dates)]

    excel = os.path.join(d.output, f"回测结果{args.suffix}.xlsx")
    with pd.ExcelWriter(excel, engine="openpyxl") as w:
        top_out.to_excel(w, sheet_name="每日股单(前5)", index=False)
        recent.to_excel(w, sheet_name="最近20日股单", index=False)
        all_out.to_excel(w, sheet_name="全部信号", index=False)
        daily.to_excel(w, sheet_name="每日汇总", index=False)
        day_detail.to_excel(w, sheet_name="每日明细(信号数与胜率)", index=False)
        cnt_dist.to_excel(w, sheet_name="每日信号数分布", index=False)
        per_day.to_excel(w, sheet_name="每日胜率收益分布", index=False)
        by_count.to_excel(w, sheet_name="按信号数分档", index=False)
        hot.to_excel(w, sheet_name="最拥挤交易日", index=False)
        by_score.to_excel(w, sheet_name="总分分档", index=False)
        by_pattern.to_excel(w, sheet_name="形态分档", index=False)
        st_all.to_excel(w, sheet_name="收益统计-全部信号", index=False)
        st_top.to_excel(w, sheet_name="收益统计-每日前5", index=False)
        cmp_entry.to_excel(w, sheet_name="口径对比(T+1)", index=False)
        year.to_excel(w, sheet_name="按年统计", index=False)
        if uni_year is not None:
            uni_year.to_excel(w, sheet_name="年度股票数", index=False)
        if bench is not None:
            bench.to_excel(w, sheet_name="市场基准", index=False)
        prof.to_excel(w, sheet_name="市场参数档", index=False)
        for ws in w.book.worksheets:
            for col in ws.columns:
                cells = list(col)[:400]
                width = max((len(str(c.value)) for c in cells if c.value is not None), default=8)
                ws.column_dimensions[col[0].column_letter].width = min(max(9, width * 1.5), 26)
            ws.freeze_panes = "A2"
    out_dir = d.output
    top_out.to_csv(os.path.join(out_dir, f"每日股单_前5{args.suffix}.csv"), index=False, encoding="utf-8-sig")
    all_out.to_csv(os.path.join(out_dir, f"全部信号{args.suffix}.csv"), index=False, encoding="utf-8-sig")
    day_detail.to_csv(os.path.join(out_dir, f"每日明细{args.suffix}.csv"), index=False, encoding="utf-8-sig")
    print(f"Excel -> {excel}")

    r = cnt_summary.iloc[0]
    lines = [f"# {mk} 选股条件回测报告\n",
             f"- 信号区间：{df['date'].min()} ~ {df['date'].max()}",
             f"- 全部信号 {len(df)} 条；每日前5股单 {len(top)} 条；有信号交易日 {len(day_detail)} 天",
             "- 建仓价 = **信号日次日开盘价**（T+1 口径），次日高开>3% 放弃、次日一字板放弃\n"]
    if bench is not None:
        lines += ["## 〇、同期市场基准\n", md_table(bench), ""]
    if uni_year is not None:
        lines += ["## 〇之二、年度有效股票数（幸存者偏差诊断）\n", md_table(uni_year), ""]
    lines += ["## 一、收益统计（全部信号）\n", md_table(st_all), "",
              "## 二、收益统计（每日前5）\n", md_table(st_top), "",
              "## 三、口径对比：信号日收盘 vs 次日开盘\n", md_table(cmp_entry), "",
              "## 四、按年统计\n", md_table(year), ""]

    def iv(k):
        return str(int(r[k]))

    lines += ["## 五、每日信号数分布（全部信号）\n",
              f"每个有信号的交易日平均出 **{r['平均每日信号数']:.2f}** 只，中位 **{iv('中位数')}** 只，"
              f"P95 为 {iv('P95')} 只，最多一天 {iv('最多')} 只；"
              f"信号 ≤3 只的“淡日”占 {r['≤3个的占比%']}%。\n",
              "| 交易日数 | 信号总数 | 平均/日 | 中位数 | 最少 | 最多 | P5 | P25 | P75 | P95 | 标准差 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
              f"| {iv('交易日数')} | {iv('信号总数')} | {r['平均每日信号数']:.2f} | {iv('中位数')} | "
              f"{iv('最少')} | {iv('最多')} | {iv('P5')} | {iv('P25')} | {iv('P75')} | {iv('P95')} | "
              f"{r['标准差']:.2f} |",
              "", md_table(cnt_dist), ""]

    lines += ["## 六、每日维度的胜率与收益分布\n",
              "把“每一个交易日”当成一个样本：先算当天所有信号的等权平均收益与胜率，再看这些日度值的分布。\n",
              md_table(per_day), "",
              "> 「收益为正的天数占比」= 当天这批股票整体赚钱的交易日占比；"
              "「每日胜率」= 当天涨幅 >0 的个股占比。\n"]

    lines += ["## 七、按当日信号数分档（拥挤度是否影响胜率）\n", md_table(by_count), "",
              "## 八、最拥挤的 10 个交易日\n", md_table(hot), ""]

    lines += ["## 九、每日明细\n",
              f"全部 {len(day_detail)} 个有信号交易日的信号数、各持有期平均收益/胜率/最好最差，"
              "见 `output/每日明细.csv` 与 `回测结果.xlsx` 的「每日明细(信号数与胜率)」页。\n",
              "## 十、诊断：总分与形态有没有区分度\n",
              "产品按总分排序取前 5，所以分数必须“越高越赚”，否则选出来的前 5 只是随机的。\n",
              md_table(by_score), "",
              md_table(by_pattern), ""]

    # ---------- 条件归因与排除方案（可选，需先跑 attribution.py / exclusion_test.py）----------
    def _r(name):
        fp = os.path.join(d.output, name)
        return pd.read_csv(fp) if os.path.exists(fp) else None

    attr = _r("条件归因.csv")
    pairs = _r("条件组合归因.csv")
    base_tbl = _r("归因基线.csv")
    ex_single = _r("排除方案_单条件.csv")
    ex_greedy = _r("排除方案_贪心.csv")
    ex_variants = _r("排除方案_组合.csv")
    ex_cmp = _r("排除前后对比.csv")

    if attr is not None:
        b = base_tbl.set_index("持有期") if base_tbl is not None else None
        head = ("## 十一、单条件归因（全市场可交易样本）\n")
        intro = ("样本 = 全市场所有可交易 bar（上市满 60 根、股价≥3、20 日均额≥500 万），"
                 "信号日收盘出条件、次日开盘买入、持有 N 个交易日收盘卖出。")
        if b is not None:
            intro += (f" 同期基线：30 日胜率 **{b.loc['30日', '胜率%']}%**、"
                      f"均值 {b.loc['30日', '平均收益%']}%、"
                      f"超额 {b.loc['30日', '超额均值%']}%。")
        ac = ["条件", "说明", "样本占比%", "1日胜率%", "5日胜率%", "30日胜率%",
              "30日胜率差pp", "30日平均%", "30日超额%"]
        lines += [head, intro + "\n", md_table(attr[ac]), ""]

    if pairs is not None:
        pc = ["条件A", "条件B", "样本数", "5日胜率%", "30日平均%", "30日胜率%"]
        low = pairs.sort_values("30日胜率%").head(12)[pc]
        high = pairs.sort_values("30日胜率%").tail(12).iloc[::-1][pc]
        lines += ["## 十二、两条件组合（30 日胜率）\n",
                  "两个条件同时出现时的表现，用来判断“组合起来是不是更差”。\n",
                  "**最差的 12 组**\n", md_table(low), "",
                  "**最好的 12 组**\n", md_table(high), ""]

    if ex_single is not None:
        ec = ["剔除条件", "说明", "命中占比%", "训练留存%", "训练胜率提升pp", "测试胜率提升pp",
              "训练均值提升pp"]
        lines += ["## 十三、排除方案实验（在现有信号集上）\n",
                  "做法：把命中某条件的信号从备选池里剔掉，看剩下信号的 30 日胜率/收益变化。"
                  "训练集 = 2016 年前，测试集 = 2016 年后。\n",
                  "**单条件剔除（按训练集提升排序，前 10）**\n", md_table(ex_single.head(10)[ec]), ""]
        if ex_variants is not None:
            vc = ["方案", "说明", "信号数", "留存%", "训练30日胜率%", "测试30日胜率%",
                  "全样本30日胜率%", "全样本30日均值%", "平均每日信号", "≥5只的天数%"]
            lines += ["**组合方案（阈值式，推荐）**\n", md_table(ex_variants[vc]), ""]
        if ex_greedy is not None:
            gc = ["步骤", "新增剔除", "说明", "训练信号数", "训练留存%", "训练30日胜率%",
                  "测试信号数", "测试留存%", "测试30日胜率%"]
            lines += ["**贪心叠加（纯数据挖掘，供参考）**\n", md_table(ex_greedy[gc]), ""]
        if ex_cmp is not None:
            lines += ["**剔除前后总体对比**\n", md_table(ex_cmp), ""]

    ver = _r("版本对比.csv")
    ver_d = _r("版本对比_分持有期.csv")
    if ver is not None:
        lines += ["## 十四、版本对比（V0 改造前 / V2 默认 / V3 精选）\n",
                  "改造点 = 流动性门槛 500 万→2000 万美元 + 剔除 ATR20>4% 的高波动票（V2）；"
                  "V3 再要求距 MA60≤10%、60 日涨幅≤40%。\n",
                  md_table(ver), ""]
        if ver_d is not None:
            lines += ["**分持有期明细**\n", md_table(ver_d), ""]

    lines += ["## 十五、美股 参数档\n", md_table(prof)]
    with open(os.path.join(d.output, f"回测报告{args.suffix}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Markdown -> {os.path.join(d.output, '回测报告' + args.suffix + '.md')}")


if __name__ == "__main__":
    main()
