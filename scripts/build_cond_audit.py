# -*- coding: utf-8 -*-
"""把「每条信号为什么被选中」落成前端可用的条件快照（全 8 策略）。

**不重跑回测**，只读取已经落盘的信号与指标字段：
  V3 / K7   dashboard/data/signals.js        通用字段 cl/ad/at/dm/g6/vr/s/pa/pc/en
  K6        dashboard/data/signals_k6.js  + output/早晨之星/signals_k6.csv（entry_way）
  D1        dashboard/data/signals_d1.js
  D2        dashboard/data/signals_d2.js  + output/D2_MA60缠绕_信号.csv（dev/hug_days/r60/slope/score）
  每日精选  output/每日精选_模型_信号.csv  （mcd/cand/hot/rank）
  弱市反弹  output/弱市反弹_信号.csv       （mkt_ew/mkt_spy/idx_d1/… 13 项）
  高胜率组合 不单独存表，前端按 stg 路由到来源策略的表

输出 dashboard/data/cond_<key>.js（按需加载，每个文件挂到 window.__COND[key]）：
  { title, groups:[{n,rng}], items:[{t,thr,f,src}], rows:{ "代码|日期": {v:[...], k:"110..."} } }
  src="v" 实测值判定（表格里给出该股当天的真实数）/ "b" 布尔筛选（回测时判定，显示「已通过」）

用法: python scripts/build_cond_audit.py
"""
import io
import json
import os
import re

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "output")
DD = os.path.join(BASE, "dashboard", "data")

# 从大 js 里只保留这些字段，避免把 70MB 全文塞进内存
KEEP = ["c", "d", "cl", "en", "pc", "vr", "at", "ad", "dm", "g6", "s",
        "p", "pa", "tp", "ex", "exw", "tpp", "slp", "tpx", "slx", "stg", "src",
        # 2026-12-06 K6 低点替代通道：al=通道标记，lw2/lw1/lw0=三根最低价，gl2/gl0=星线相对左右低多少 %
        "al", "lw2", "lw1", "lw0", "gl2", "gl0"]


def rnd(v, n=2):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    try:
        return round(float(v), n)
    except (TypeError, ValueError):
        return None


def read_js(fname):
    p = os.path.join(DD, fname)
    if not os.path.exists(p):
        return []
    s = io.open(p, encoding="utf-8").read()
    m = re.search(r"=\s*(\[[\s\S]*\]);?\s*$", s)
    if not m:
        return []
    data = json.loads(m.group(1))
    return [{k: r.get(k) for k in KEEP} for r in data]


def I(t, thr, f, vfn=None, ok=None, src="v"):
    """一条条件。vfn 取实际值；ok 判定通过(1)/不通过(0)；src=v 实测 / b 回测布尔判定。"""
    return {"t": t, "thr": thr, "f": f,
            "v": vfn if vfn is not None else (lambda r: None),
            "ok": ok if ok is not None else (lambda r: 1),
            "src": src}


def J(t, thr):
    """布尔筛选：回测时判定，前端显示「已通过 · 回测判定」。"""
    return I(t, thr, "judge", lambda r: None, lambda r: 1, "b")


def pack(title, items, groups, recs, keyfn=None):
    rows = {}
    for r in recs:
        vals, ks = [], []
        for it in items:
            vals.append(it["v"](r))
            ks.append("1" if it["ok"](r) else "0")
        k = keyfn(r) if keyfn else "%s|%s" % (r.get("c"), r.get("d"))
        rows[k] = {"v": vals, "k": "".join(ks)}
    return {"title": title, "groups": groups,
            "items": [{"t": it["t"], "thr": it["thr"], "f": it["f"], "src": it["src"]}
                      for it in items],
            "rows": rows}


def gap(r):
    """次日开盘相对信号日收盘的高开 %。"""
    cl, en = r.get("cl"), r.get("en")
    if cl and en and cl > 0:
        return rnd((en / cl - 1) * 100, 2)
    return None


# ──────────────────────────────────────────────────────────────
# V3 / K7：共用 signals.js，按 pattern_all 是否含「突破回踩」拆分
# ──────────────────────────────────────────────────────────────
def build_v3_k7():
    recs = read_js("signals.js")
    is_k7 = [("突破回踩" in (str(r.get("tp") or "") + str(r.get("pa") or "")))
             for r in recs]
    v3 = [r for r, k in zip(recs, is_k7) if not k]
    k7 = [r for r, k in zip(recs, is_k7) if k]

    v3_items = [
        I("股价", "3 ~ 1000 美元", "usd", lambda r: rnd(r.get("cl")),
          lambda r: 1 if 3 <= (r.get("cl") or 0) <= 1000 else 0),
        I("20 日均额", "≥ 2,000 万美元", "wan", lambda r: rnd(r.get("ad"), 0),
          lambda r: 1 if (r.get("ad") or 0) >= 2000 else 0),
        I("ATR20（振幅）", "≤ 4%（落盘值为 ATR20，回测另用振幅口径，以回测判定为准）", "pct2",
          lambda r: rnd(r.get("at")), lambda r: 1),
        I("60 日涨幅", "≤ 40%", "pct2", lambda r: rnd(r.get("g6")),
          lambda r: 1 if (r.get("g6") if r.get("g6") is not None else 99) <= 40 else 0),
        I("距 MA60", "≤ 10%", "pct2", lambda r: rnd(r.get("dm")),
          lambda r: 1 if abs(r.get("dm") if r.get("dm") is not None else 99) <= 10 else 0),
        J("干净排除 E1~E5", "高位大阴线 / 三只乌鸦 / 看跌吞没 / 乌云盖顶 / 长上影，命中任一即剔除"),
        J("近 3 日无大跌 / 跳空", "无 ≥8% 大跌、无 ≥5% 跳空；非 ST / 权证 / ETN / 优先股"),
        J("趋势多头排列", "C>MA20>MA60；MA20>MA20[−5] 且 MA60≥MA60[−5]；MA5>MA10>MA20>MA60；C/MA60<1.10"),
        J("动能 MACD", "DIF>DEA 且 DIF>−0.05；红柱>0 且比前一日大；DIF>DIF[−1]"),
        I("量能", "1.5×VMA5 < V < 5×VMA5", "vr", lambda r: rnd(r.get("vr")),
          # 同理：vr 落盘 round 2 位，1.50 在回测里可能是 1.5004（>1.5）而通过
          lambda r: 1 if 1.4 <= (r.get("vr") or 0) <= 5.2 else 0),
        I("触发形态", "大阳线 / 看涨吞没 / 红三兵 / 一阳穿多线，四选一", "txt",
          lambda r: r.get("pa") or r.get("p") or ""),
        I("总分（不参与入选）", "100 分制，只用于排序与展示；实测分越高反而越差", "score",
          lambda r: rnd(r.get("s"), 0)),
        I("次日高开", "≥ 3% 放弃（此处为实测高开）", "pct2", gap, lambda r: 1),
    ]
    v3_groups = [
        {"n": "基础门槛（5 项）", "rng": [0, 5]},
        {"n": "干净排除（2 项）", "rng": [5, 7]},
        {"n": "趋势 / 动能（2 项布尔筛选）", "rng": [7, 9]},
        {"n": "量能 / 触发形态（2 项）", "rng": [9, 11]},
        {"n": "评分 / 买入执行（2 项）", "rng": [11, 13]},
    ]

    k7_items = [
        J("基础门槛", "同 V3（股价 / 均额 / ATR / gain60 / 干净排除），另需 bar_no ≥ 252"),
        J("箱高 hgt", "(top−bot)/bot ≤ 12%，top/bot 取 MA5 收盘近 40 根的最高/最低"),
        J("上沿波峰", "MA5 局部极大且 base ≥ top×0.99 的个数 ≥ 2"),
        J("40 日漂移", "近 40 根价格净漂移 ≤ 10%"),
        J("通道 A / B", "A：下沿波谷≥2；B：箱体下部 30% ≥2 次且总分 ≥70（二选一）"),
        J("突破日", "top×1.02 < C ≤ top×1.03（冲破太多不算）"),
        J("回踩到位", "突破后第 1~5 根内 L ≤ 箱顶×1.015"),
        J("确认日 · 收阳", "收阳且涨幅 ≥ 1%"),
        I("确认日 · 位置与量能", "C≥箱顶、C≥MA60×1.045、量比 ≤ 2.0", "vr",
          lambda r: rnd(r.get("vr")), lambda r: 1),
        J("冷却", "同一只股票 5 个交易日内不重复出信号"),
        I("总分（通道 B 门槛）", "通道 B 需 ≥70 分；通道 A 不看分数；实测中位正好 70", "score",
          lambda r: rnd(r.get("s"), 0)),
        I("次日高开", "≥ 3% 放弃（此处为实测高开）", "pct2", gap, lambda r: 1),
    ]
    k7_groups = [
        {"n": "基础门槛", "rng": [0, 1]},
        {"n": "箱体识别（4 项）", "rng": [1, 5]},
        {"n": "通道与突破（2 项）", "rng": [5, 7]},
        {"n": "确认日（2 项）", "rng": [7, 9]},
        {"n": "冷却 / 评分 / 执行（3 项）", "rng": [9, 12]},
    ]
    return {
        "v3": pack("V3 多头策略（路径 A）", v3_items, v3_groups, v3),
        "k7": pack("K7 箱体突破回踩（路径 B）", k7_items, k7_groups, k7),
    }


# ──────────────────────────────────────────────────────────────
# K6 早晨之星：13 条形态 + 双通道判定，逐条列出
#   2026-12-06 用户放开：⑤⑦⑩ 三条「影线比例」不再一刀切，
#   只要中间星线最低价严格低于左右两根最低价，就走「低点替代通道」豁免这三条。
# ──────────────────────────────────────────────────────────────
def _k6_alt(r):
    return int(r.get("al") or 0) == 1


def _k6_chan(r):
    return ("低点替代通道（星线最低比左右两根都低 ≥2%，豁免 ⑤⑦⑩）"
            if _k6_alt(r) else "标准影线通道（⑤⑦⑩ 三条比例全中）")


def _k6_exempt(r):
    return ("豁免 · 低点替代通道（见「★ 触发通道」，只看星线最低价是否明显探底）"
            if _k6_alt(r) else "已通过 · 回测判定")


def _k6_lows(r):
    a, b, c = r.get("lw2"), r.get("lw1"), r.get("lw0")
    if a is None or b is None or c is None:
        return "—"
    g2, g0 = r.get("gl2"), r.get("gl0")
    s2 = f"{abs(g2):.2f}%" if g2 is not None else "—"
    s0 = f"{abs(g0):.2f}%" if g0 is not None else "—"
    tail = ("· 替代通道判定：星线最低比左右两根都低 ≥2%（两个差值都要 ≤−2%）"
            if _k6_alt(r)
            else "· 标准通道：此条仅展示实测低点，判定仍看 ⑤⑦⑩")
    return f"T−2 ${a} / 星线 ${b} / T ${c} · 星线低于左 {s2} / 低于右 {s0} {tail}"


def build_k6():
    recs = read_js("signals_k6.js")
    way = {}
    p = os.path.join(OUT, "早晨之星", "signals_k6.csv")
    if os.path.exists(p):
        k = pd.read_csv(p, dtype={"code": str, "date": str}, usecols=["code", "date", "entry_way"])
        way = {(r.code, r.date): r.entry_way for r in k.itertuples()}

    items = [
        I("基础门槛", "bar_no≥60 / 股价 3~1000 / 均额≥2000万 / gain60≤40%；不检查 E1~E5、ATR、距MA60", "g6pair",
          lambda r: [rnd(r.get("cl")), rnd(r.get("g6"))], lambda r: 1),
        I("★ 触发通道", "两条通道二选一：标准影线通道（⑤⑦⑩ 全中）或 低点替代通道（星线最低比左右两根都低 ≥2%，豁免 ⑤⑦⑩）",
          "txt", _k6_chan, lambda r: 1),
        I("★ 三根最低价实测", "复权价口径；替代通道要求星线最低价 ≤ 左/右最低价 ×0.98（即比两边都至少低 2%，k6_low_alt_eps=0.02）",
          "txt", _k6_lows, lambda r: 1),
        J("① T−2 阴线", "实体 ≥2%（相对 T−3 收盘，k6_body1=0.02）"),
        J("② T−1 开盘", "落在 T−2 收盘 ±1% 以内（k6_open_gap=0.01）"),
        J("③ T−1 开盘 ≥ 当日最低", "k6_open_low=0"),
        J("④ T−1 最低", "≤ 近 20 日最低 ×1.05（k6_low_band=0.05）"),
        I("⑤ T−2 与 T 的最低价", "标准通道：都 ≥ T−1 最低 + 0.75×(T−1 开盘 − T−1 最低)；低点替代通道豁免此条",
          "txt", _k6_exempt, lambda r: 1),
        J("⑥ T 收阳且穿透", "C ≥ T−2 收盘 + 0.667×(T−2 开盘 − T−2 收盘)（k6_pierce）"),
        I("⑦ T−1 下影（倍数口径）", "标准通道：≥ 2×T−1 实体（k6_shadow_mult=2.0）；低点替代通道豁免此条",
          "txt", _k6_exempt, lambda r: 1),
        J("⑧ T−1 MACD 柱", "MCD<0 且 MCD(T) > MCD(T−1)（绿柱缩短 / 翻红）"),
        J("⑨ 实体比", "|T实体| / |T−2实体| ∈ [0.60, 1.20]"),
        I("⑩ T−1 下影（比例口径）", "标准通道：≥ 0.70×max(T实体, T−2实体)（k6_shadow_mode=ratio）；低点替代通道豁免此条",
          "txt", _k6_exempt, lambda r: 1),
        I("⑪ T 日量比", "≥ 0.9（k6_min_vr）", "vr", lambda r: rnd(r.get("vr")),
          lambda r: 1 if (r.get("vr") or 0) >= 0.9 else 0),
        I("⑫ T 日涨幅", "k6_min_gain=0 —— 代码里是关闭的，不参与判定（等于不限）；若开启，判的是实体涨幅 C/O−1 ≥ 阈值，不是相对前收的当日涨幅", "off",
          lambda r: "未启用", lambda r: 1, "b"),
        I("⑬ 价格带 ±5%", "k6_use_price_band=False —— 代码里是关闭的，不参与判定", "off",
          lambda r: "未启用", lambda r: 1, "b"),
        I("买入路径", "A：次日高开<3% → 次日开盘买；B：高开≥3% → 3 日内收盘≤信号日收盘×1.01 则收盘买", "txt",
          lambda r: way.get((r.get("c"), r.get("d"))) or "次日开盘"),
        I("评分", "本策略无评分，s 恒为 null；只看形态条件是否全中（双通道二选一）", "off",
          lambda r: "无评分", lambda r: 1),
    ]
    groups = [
        {"n": "基础门槛", "rng": [0, 1]},
        {"n": "★ 影线 / 低点：两条通道二选一", "rng": [1, 3]},
        {"n": "形态主体 ① ~ ④", "rng": [3, 7]},
        {"n": "影线 / 收阳 / 动能 ⑤ ~ ⑩", "rng": [7, 13]},
        {"n": "量能 / 涨幅 / 价格带 ⑪ ~ ⑬", "rng": [13, 16]},
        {"n": "买入 / 评分", "rng": [16, 18]},
    ]
    return pack("K6 早晨之星（双通道）", items, groups, recs)


# ──────────────────────────────────────────────────────────────
# D1：8 条硬条件 AND，恒不打分
# ──────────────────────────────────────────────────────────────
def build_d1():
    recs = read_js("signals_d1.js")
    items = [
        I("基础门槛", "bar_no≥252 / gain60≤40% / 非一字停牌 / 无看跌形态；**没有**股价、均额、ATR、市值门槛", "g6pair",
          lambda r: [rnd(r.get("cl")), rnd(r.get("g6"))],
          lambda r: 1 if (r.get("g6") if r.get("g6") is not None else 99) <= 40 else 0),
        J("① 上穿", "近 30 日内出现过「收盘>MA60 且前一日收盘≤MA60」"),
        J("② 守住", "上穿之后每一天 C/MA60−1 > −3%（从未深跌破 MA60）"),
        I("③ 首次回踩", "最低 ≤ MA60×1.02 且 收盘 ≥ MA60×0.99，且是首次触碰", "dm2",
          lambda r: rnd(r.get("dm")), lambda r: 1),
        I("④ 缩量", "0.5 ≤ 量比 ≤ 1.5，且上穿以来至少有一天量比 <0.8", "vr",
          lambda r: rnd(r.get("vr")), lambda r: 1 if 0.5 <= (r.get("vr") or 0) <= 1.5 else 0),
        I("⑤ 形态", "阳线 / 下影≥1.5×实体 / 大阳线 / 看涨吞没，四选一", "txt",
          lambda r: r.get("p") or ""),
        J("⑥ 位置", "C ≥ 近 120 日最高价 ×0.80（不能离高点太远）"),
        J("⑦ 干净", "无 E1~E5 五种看跌形态"),
        J("⑧ 多头", "C > MA60 > MA120"),
        J("冷却", "同一只股票 10 个交易日内不重复"),
        I("市场过滤", "无 MA200 过滤、无非普通股过滤", "off", lambda r: "无", lambda r: 1),
        I("评分", "D1 没有评分，s 恒为 0（不是缺失、不是漏算）", "score",
          lambda r: rnd(r.get("s"), 0)),
        I("次日高开", "≥ 3% 放弃；无成交量跳过（此处为实测高开）", "pct2", gap, lambda r: 1),
    ]
    groups = [
        {"n": "基础门槛", "rng": [0, 1]},
        {"n": "八条硬条件（全部 AND）", "rng": [1, 9]},
        {"n": "冷却 / 市场过滤", "rng": [9, 11]},
        {"n": "评分 / 买入执行", "rng": [11, 13]},
    ]
    return pack("D1 · MA60 突破回踩", items, groups, recs)


# ──────────────────────────────────────────────────────────────
# D2：唯一「分数决定入选」的策略 —— 五项评分逐项实测，合计精确等于 score
# CSV 的 dev / slope 均为百分数，故评分分母用 3 / 5（而非 0.03 / 0.05）
# ──────────────────────────────────────────────────────────────
def build_d2():
    recs = read_js("signals_d2.js")
    p = os.path.join(OUT, "D2_MA60缠绕_信号.csv")
    extra = {}
    if os.path.exists(p):
        d = pd.read_csv(p, dtype={"code": str, "date": str})
        d["rank"] = (d.sort_values(["date", "score"], ascending=[True, False])
                       .groupby("date", sort=False).cumcount() + 1)
        for r in d.itertuples():
            dev, hug, slope, vr, sc = r.dev, r.hug_days, r.slope, r.vr, r.score
            dev = float(dev) if pd.notna(dev) else 0.0
            hug = float(hug) if pd.notna(hug) else 0.0
            slope = float(slope) if pd.notna(slope) else 0.0
            vr = float(vr) if pd.notna(vr) else 0.0
            sc = float(sc) if pd.notna(sc) else 0.0
            s1 = 30 * min(hug / 10, 1)
            s2 = 25 * max(0, 1 - abs(dev) / 3)
            s3 = 15 * max(0, 1 - min(vr, 2) / 2)
            s4 = 15 * max(0, 1 - abs(dev) / 5)
            s5 = 15 * min(max(slope / 5, 0), 1)
            extra[(r.code, r.date)] = {
                "dev": dev, "hug": hug, "slope": slope, "vr0": vr,
                "s1": s1, "s2": s2, "s3": s3, "s4": s4, "s5": s5,
                "score": sc, "rank": int(r.rank), "r60": r.r60,
            }

    def ex(r, k, default=None):
        return extra.get((r.get("c"), r.get("d")), {}).get(k, default)

    items = [
        I("基础门槛", "r60≤40% / 股价≥$5 / 均额≥2000万 / bar_no≥252 / 当天涨跌幅<30%；无 ATR 与 MA200 过滤", "g6pair",
          lambda r: [rnd(r.get("cl")), rnd(ex(r, "r60", r.get("g6")))], lambda r: 1),
        I("① 缠绕天数", "近 10 日中 |C/MA60−1|≤3% 的天数 ≥ 7 天", "days",
          lambda r: [rnd(ex(r, "hug"), 0), 10],
          lambda r: 1 if (ex(r, "hug") or 0) >= 7 else 0),
        I("② 站上 MA60", "最近 2 日 C>MA60（下表为信号日 dev = C/MA60−1）", "pct2",
          lambda r: rnd(ex(r, "dev", r.get("dm"))), lambda r: 1),
        I("③ 不追高", "最近 2 日 C/MA60−1 ≤ 5%", "pct2",
          lambda r: rnd(ex(r, "dev", r.get("dm"))),
          lambda r: 1 if (ex(r, "dev", r.get("dm")) if ex(r, "dev", r.get("dm")) is not None else 99) <= 5 else 0),
        J("④ 多头排列", "C > MA60 > MA120"),
        I("评分① 缠绕天数", "30 × min(cnt/10, 1) —— 贴满 10 天满分", "sc",
          lambda r: [rnd(ex(r, "s1"), 2), 30], lambda r: 1),
        I("评分② 贴线度", "25 × max(0, 1−|dev|/3) —— dev 越小越高", "sc",
          lambda r: [rnd(ex(r, "s2"), 2), 25], lambda r: 1),
        I("评分③ 量能", "15 × max(0, 1−min(vr,2)/2) —— 量比越小越高，≥2 归零", "sc",
          lambda r: [rnd(ex(r, "s3"), 2), 15], lambda r: 1),
        I("评分④ 位置", "15 × max(0, 1−|dev|/5) —— dev 被用第二次", "sc",
          lambda r: [rnd(ex(r, "s4"), 2), 15], lambda r: 1),
        I("评分⑤ MA60 斜率", "15 × min(max(slope/5, 0), 1) —— 十日涨 5% 拿满", "sc",
          lambda r: [rnd(ex(r, "s5"), 2), 15], lambda r: 1),
        I("合计得分", "五项相加 = score（值域 23.6~87.8，中位 71）；**分数决定入选**", "sc",
          lambda r: [rnd(ex(r, "score", r.get("s")), 1), 100], lambda r: 1),
        I("当日排名", "按日期、分数降序，每天最多取 5 只（TOP_N=5）", "rank",
          lambda r: ex(r, "rank"), lambda r: 1 if (ex(r, "rank") or 99) <= 5 else 0),
        I("次日高开", "≥ 3% 放弃（此处为实测高开）", "pct2", gap, lambda r: 1),
        I("止盈 / 止损", "生产档 TP +8% / SL −15%", "tpair",
          lambda r: [rnd(r.get("tpp"), 1), rnd(r.get("slp"), 1)], lambda r: 1),
    ]
    groups = [
        {"n": "基础门槛", "rng": [0, 1]},
        {"n": "四条形态条件（① ~ ④）", "rng": [1, 5]},
        {"n": "五项评分逐项实测（合计 = score）", "rng": [5, 11]},
        {"n": "排序 / 买入 / 出场", "rng": [11, 14]},
    ]
    return pack("D2 · MA60 缠绕突破", items, groups, recs)


# ──────────────────────────────────────────────────────────────
# 每日精选 / 弱市反弹：沿用上一版从回测 CSV 落库的条件快照
# ──────────────────────────────────────────────────────────────
def build_daily():
    p = os.path.join(OUT, "每日精选_模型_信号.csv")
    if not os.path.exists(p):
        return None
    d = pd.read_csv(p, dtype={"code": str, "date": str})
    if "mcd" not in d.columns:
        return None
    items = [
        J("候选池", "建模阶段已过滤：价≥5 / 20日均额≥2000万 / ATR20≤5% / C>MA60 / 60日涨幅≤40%"),
        I("MACD 能量柱", "红柱且放大（走弱即剔除）", "bool", lambda r: int(r.mcd), lambda r: int(r.mcd)),
        I("K 线形态", "非十字星 / 非小实体 / 无 ≥0.5% 缺口", "bool", lambda r: int(r.cand), lambda r: int(r.cand)),
        I("过热排除", "近 5 日涨幅 ≤15% 且 距 MA60 ≤25%", "bool", lambda r: int(r.hot), lambda r: int(r.hot)),
        I("量能确认", "量比 >1.1（MACD柱变好但没放量 → 剔除）", "bool",
          lambda r: int(getattr(r, "vol", 1)), lambda r: int(getattr(r, "vol", 1))),
        J("同股冷却", "6 个交易日内不重复"),
        I("当日排名", "按模型概率降序，≤ 每天上限（8 只）", "rank", lambda r: int(r.rank),
          lambda r: 1 if r.rank <= 8 else 0),
    ]
    groups = [{"n": "候选池", "rng": [0, 1]}, {"n": "四道过滤 + 量能确认 + 排名", "rng": [1, 7]}]
    obj = pack("每日精选（模型版）", items, groups, [r for r in d.itertuples()],
               keyfn=lambda r: "%s|%s" % (r.code, r.date))

    # 实时补档信号（output/每日精选_最新.csv，2026-10 起约 82 条）：
    # predict_live.py 用的是同一套 MCD / candle_filter / hot_filter 四道过滤，
    # 只是没有把每条的判定值落库，故这里标 live=1，前端改成「实时补档」说明。
    live = read_js("signals_daily.js")
    have = set(obj["rows"])
    byday = {}
    for r in live:
        k = "%s|%s" % (r.get("c"), r.get("d"))
        if k not in have:
            byday.setdefault(r.get("d"), []).append((k, r.get("s") or 0))
    n_live = 0
    for dt, g in byday.items():
        g.sort(key=lambda x: -x[1])
        for i, (k, _) in enumerate(g, 1):
            # 7 项对齐 items：候选池 / mcd / cand / hot / vol / 冷却 / 排名
            # 实时补档没有逐条 vol 落库，按通过记 1（predict_live 同源四道过滤 + 量能）
            obj["rows"][k] = {"v": [None, 1, 1, 1, 1, None, i], "k": "1111111", "live": 1}
            n_live += 1
    print("  每日精选实时补档 %d 条（四道过滤同源，逐条数值未落库）" % n_live)
    return obj


def build_rebound():
    p = os.path.join(OUT, "弱市反弹_信号.csv")
    if not os.path.exists(p):
        return None
    d = pd.read_csv(p, dtype={"code": str, "date": str})
    items = [
        I("市场弱势", "等权<MA200 或 SPY<MA200", "mkt",
          lambda r: [int(r.mkt_ew), int(r.mkt_spy)], lambda r: 1 if (r.mkt_ew or r.mkt_spy) else 0),
        I("当日不接飞刀", "等权当日跌幅 > −1%", "pct1", lambda r: rnd(r.idx_d1),
          lambda r: 1 if r.idx_d1 is not None and np.isfinite(r.idx_d1) and r.idx_d1 > -1 else 0),
        I("股价", "≥ $5", "usd", lambda r: rnd(r.px), lambda r: 1 if r.px >= 5 else 0),
        I("20 日均额", "≥ $2,000 万", "wan", lambda r: rnd(r.adv20 / 1e4, 0),
          lambda r: 1 if r.adv20 >= 2e7 else 0),
        I("历史长度", "≥ 120 根（策略另要求 ≥140）", "int", lambda r: int(r.bno),
          lambda r: 1 if r.bno >= 120 else 0),
        I("距 MA200", "≤ −20%", "pct2", lambda r: rnd(r.dma200),
          lambda r: 1 if r.dma200 <= -20 else 0),
        I("20 日跌幅 / RSI14", "跌 ≤ −12% 或 RSI ≤ 30", "pair",
          lambda r: [rnd(r.r20), rnd(r.rsi, 1)],
          lambda r: 1 if (r.r20 <= -12 or r.rsi <= 30) else 0),
        I("当日 K 线", "收盘 > 开盘（收阳）", "bool", lambda r: int(r.yang), lambda r: int(r.yang)),
        I("止跌形态", "下影≥0.4×振幅 / 看涨吞没 / 站回布林下轨", "form",
          lambda r: [rnd(r.lsh), int(r.eng), int(r.bkn)],
          lambda r: 1 if (r.lsh >= 0.4 or r.eng == 1 or r.bkn == 1) else 0),
        I("量能", "量比≥1.2 或 前一日量比≤0.6", "vol",
          lambda r: [rnd(r.vr0), rnd(r.vr1)],
          lambda r: 1 if (r.vr0 >= 1.2 or (r.vr1 is not None and np.isfinite(r.vr1) and r.vr1 <= 0.6)) else 0),
        I("个股当日跌幅", "> −8%", "pct2", lambda r: rnd(r.pct), lambda r: 1 if r.pct > -8 else 0),
        I("ATR（TR 口径）", "≤ 6%", "pct2", lambda r: rnd(r.atr), lambda r: 1 if r.atr <= 6 else 0),
    ]
    groups = [
        {"n": "市场层 · 弱势市场", "rng": [0, 2]},
        {"n": "个股层 · 个股弱势", "rng": [2, 7]},
        {"n": "个股层 · 止跌形态", "rng": [7, 11]},
        {"n": "个股层 · 风险排除", "rng": [11, 12]},
    ]
    return pack("弱市反弹", items, groups, [r for r in d.itertuples()],
                keyfn=lambda r: "%s|%s" % (r.code, r.date))


def main():
    data = {}
    data.update(build_v3_k7())
    for key, fn in (("k6", build_k6), ("d1", build_d1), ("d2", build_d2),
                    ("daily", build_daily), ("rebound", build_rebound)):
        obj = fn()
        if obj is None:
            print("跳过", key)
            continue
        data[key] = obj

    os.makedirs(DD, exist_ok=True)
    total = 0
    for key, obj in data.items():
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        p = os.path.join(DD, "cond_%s.js" % key)
        with io.open(p, "w", encoding="utf-8") as f:
            f.write("window.__COND=window.__COND||{};window.__COND[%s]=%s;\n"
                    % (json.dumps(key), body))
        total += len(body)
        print("%-9s %6d 条 × %2d 条件  %6.2f MB"
              % (key, len(obj["rows"]), len(obj["items"]), len(body) / 1024 / 1024))

    # 旧的单文件入口保留为兼容空壳，避免旧缓存引用报错
    shim = os.path.join(DD, "cond_audit.js")
    with io.open(shim, "w", encoding="utf-8") as f:
        f.write("/* 已拆分为 cond_<key>.js，按需加载；此文件仅为兼容旧引用 */\n"
                "window.__COND=window.__COND||{};\n")
    print("合计 %.2f MB，已写入 dashboard/data/cond_*.js" % (total / 1024 / 1024))


if __name__ == "__main__":
    main()
