# -*- coding: utf-8 -*-
"""K6 早晨之星「低点替代通道」放开前后 / 多档对比（离线，不重跑回测）。

原理：回测结果只由信号 (code, date) 决定，与「走哪条判定通道」无关；
所以各档位直接从「放开后全量信号表」里筛子集统计即可，不用重新扫描全市场。

档位
----
  A   现状           = 放开前旧信号表（⑤⑦⑩ 三条影线比例全中）
  B   保留⑤         = ⑤「前后不破低」仍要满足，只豁免 ⑦⑩ 两条下影线长度，
                       再加「星线最低 < 左右两根最低」——最贴近「在因为下影线不符合的里面找」
  C   全豁免         = 放开后全量：核心 ①②③④⑥⑧⑨⑪⑫⑬ 全中 + 星线最低 < 左右两根最低
                       （豁免 ⑤ 前后不破低、⑦ 下影≥2×实体、⑩ 下影≥0.70×两边实体）
  B/C + 05/10/20   = 再加「星线最低比左右两根至少低 0.5% / 1% / 2%」的最小探底幅度，
                       用来过滤「两边低点跟星线几乎一样低」的下跌中继噪声

净口径 = exit_ret − 0.3%（双边成本），与看板一致。

输出
----
  output/早晨之星_放开对比.csv        各档总览
  output/早晨之星_放开对比_分年.csv   各档分年
  output/早晨之星_放开对比.md         可直接贴进报告的摘要

用法: python scripts/k6_relax_compare.py
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "output")
K6 = os.path.join(OUT, "早晨之星")
OLD = os.path.join(K6, "_before_relax", "signals_k6.csv")
# 母集：用 k6_low_alt_mode=full / eps=0 跑出来的 4606 条全量候选（含 ⑤⑦⑩ 逐条判定值）
NEW = os.path.join(K6, "_variants", "signals_k6_C_full.csv")
# 正式落地档：按 profiles.py 当前参数重跑出来的 signals_k6.csv
LIVE = os.path.join(K6, "signals_k6.csv")

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass


def load(p):
    d = pd.read_csv(p, dtype={"code": str, "date": str})
    d["exit_ret"] = pd.to_numeric(d["exit_ret"], errors="coerce")
    d["exit_day"] = pd.to_numeric(d["exit_day"], errors="coerce")
    return d


def stat(df, label, note=""):
    x = df["exit_ret"].dropna()
    nx = x - 0.3
    w = df["exit_way"].value_counts() if "exit_way" in df else pd.Series(dtype=int)
    return {
        "档位": label, "说明": note, "信号数": len(df),
        "毛胜率%": round((x > 0).mean() * 100, 2) if len(x) else np.nan,
        "净胜率%": round((nx > 0).mean() * 100, 2) if len(x) else np.nan,
        "毛均值%": round(x.mean(), 3) if len(x) else np.nan,
        "净均值%": round(nx.mean(), 3) if len(x) else np.nan,
        "净中位%": round(nx.median(), 3) if len(x) else np.nan,
        "平均持有天": round(df["exit_day"].mean(), 1) if len(df) else np.nan,
        "止盈": int(w.get("止盈", 0)), "结构止损": int(w.get("结构止损", 0)),
        "到期": int(w.get("到期", 0)),
    }


def by_year(df, label):
    s = df.copy()
    s["年"] = s["date"].astype(str).str[:4]
    g = s.groupby("年").agg(
        信号数=("exit_ret", "count"),
        净胜率=("exit_ret", lambda v: round(((v - 0.3) > 0).mean() * 100, 1)),
        净均值=("exit_ret", lambda v: round((v - 0.3).mean(), 2)),
    ).reset_index()
    g.insert(0, "档位", label)
    return g


def main():
    if not (os.path.exists(OLD) and os.path.exists(NEW)):
        raise SystemExit(f"缺文件：{OLD} 或 {NEW}")
    old, new = load(OLD), load(NEW)

    # 旧信号的 (code,date) 集合；新表里这些行仍存在（OR 通道，不会丢旧信号）
    oldkey = set(zip(old["code"], old["date"]))
    newkey = list(zip(new["code"], new["date"]))
    added = new[[k not in oldkey for k in newkey]].copy()

    g2 = pd.to_numeric(new.get("gap2"), errors="coerce")
    g0 = pd.to_numeric(new.get("gap0"), errors="coerce")
    k5 = pd.to_numeric(new.get("k5_ok"), errors="coerce").fillna(0).astype(int) == 1

    def minlow(eps):
        # gap 为负：星线最低比旁边低多少 %；两边都要低够 eps 才算「明显探底」
        return (g2 <= -eps) & (g0 <= -eps)

    b = new[k5] if k5.any() else new.iloc[0:0]
    bg2, bg0 = g2.reindex(b.index), g0.reindex(b.index)

    def bmin(eps):
        return (bg2 <= -eps) & (bg0 <= -eps)

    variants = [
        ("A 现状（放开前）", old, "⑤⑦⑩ 三条影线比例全中"),
        ("B 保留⑤，只放下影长度", b, "⑤ 前后不破低仍要满足；豁免 ⑦⑩；星线最低 < 左右两根"),
        ("B05 + 探底≥0.5%", b[bmin(0.5)], "B + 星线比左右两根都至少低 0.5%"),
        ("B10 + 探底≥1%", b[bmin(1.0)], "B + 星线比左右两根都至少低 1%"),
        ("B20 + 探底≥2%", b[bmin(2.0)], "B + 星线比左右两根都至少低 2%"),
        ("C 全豁免（用户字面）", new, "核心条件全中 + 星线最低 < 左右两根最低"),
        ("C05 探底≥0.5%", new[minlow(0.5)], "C + 星线比左右两根都至少低 0.5%"),
        ("C10 探底≥1%", new[minlow(1.0)], "C + 星线比左右两根都至少低 1%"),
        ("C20 探底≥2%", new[minlow(2.0)], "C + 星线比左右两根都至少低 2%"),
        ("新增部分（C−A）", added, "放开后新捞回的信号，单独看质量"),
    ]
    if os.path.exists(LIVE):
        live = load(LIVE)
        variants.insert(1, ("★ 正式落地档", live,
                            "profiles.py 当前参数重跑的正式 signals_k6.csv（应与 C20 一致）"))

    st = pd.DataFrame([stat(df, lab, note) for lab, df, note in variants])
    st.to_csv(os.path.join(OUT, "早晨之星_放开对比.csv"), index=False, encoding="utf-8-sig")

    yrs = pd.concat([by_year(df, lab) for lab, df, _ in variants
                     if lab.startswith(("A ", "B 保留", "C 全", "C20", "★"))], ignore_index=True)
    yrs.to_csv(os.path.join(OUT, "早晨之星_放开对比_分年.csv"), index=False, encoding="utf-8-sig")

    def md(df):
        cols = list(df.columns)
        out = ["| " + " | ".join(cols) + " |",
               "| " + " | ".join("---" for _ in cols) + " |"]
        for _, r in df.iterrows():
            out.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
        return "\n".join(out)

    lines = [
        "# 早晨之星 低点替代通道 · 放开对比\n",
        "- 净口径 = 清仓收益 − 0.3%（双边成本），与看板一致",
        "- 回测结果只由信号 (股票, 日期) 决定，各档从放开后全量表筛子集统计，无需重跑回测",
        f"- 放开前 {len(old)} 条 → 放开后 {len(new)} 条，新捞回 {len(added)} 条\n",
        "## 各档总览\n",
        md(st),
        "\n## 分年（净口径）\n",
        md(yrs),
    ]
    with open(os.path.join(OUT, "早晨之星_放开对比.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(st.to_string(index=False))
    print(f"\n对比文件 -> {OUT}")
    print(f"放开前 {len(old)} 条 · 放开后 {len(new)} 条 · 新增 {len(added)} 条")


if __name__ == "__main__":
    main()
