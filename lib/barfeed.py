# -*- coding: utf-8 -*-
"""K 线数据供给：读 data/bars/*.csv.gz、按信号窗口切片、组装看板 payload。

build_dashboard.py（预生成静态 js）和 dashboard/serve.py（/api/bars 按需返回）
共用这一份逻辑，避免两边口径漂移。

为什么要按需：本机每创建一个文件约 1.6 秒（杀毒/过滤驱动拦 open），
4,903 只股票 = 2 小时；改成服务端按需读 csv.gz 只要 ~20ms/次，
构建时间从 2 小时降到 0（不再写 K 线文件）。
"""
import gzip
import io
import os

import numpy as np
import pandas as pd

PAD = 120          # 最早/最晚信号前后各留多少根


def load_bars(path):
    """读原始 csv.gz，按 adjclose/close 比例复权 O/H/L，返回精简 DataFrame。"""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        df = pd.read_csv(io.StringIO(f.read()))
    df = df.dropna(subset=["close"])
    df = df[df["close"] > 0].sort_values("date").drop_duplicates("date", keep="last")
    if "adjclose" not in df or df["adjclose"].isna().all():
        df["adjclose"] = df["close"]
    df["adjclose"] = df["adjclose"].fillna(df["close"])
    f = (df["adjclose"] / df["close"]).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    return pd.DataFrame({
        "date": df["date"].astype(str).values,
        "o": (df["open"].astype(float) * f).values,
        "h": (df["high"].astype(float) * f).values,
        "l": (df["low"].astype(float) * f).values,
        "c": df["adjclose"].astype(float).values,
        "v": df["volume"].fillna(0).astype(float).values,
    })


def bar_path(bars_dir, code):
    return os.path.join(bars_dir, str(code).replace("/", "_") + ".csv.gz")


def window(bars, dates, pad=PAD):
    """把整段历史裁到「最早信号-pad ~ 最新信号+pad」。dates 全不在窗口内返回 None。"""
    pos = {x: i for i, x in enumerate(bars["date"].tolist())}
    idxs = [pos[x] for x in dates if x in pos]
    if not idxs:
        return None
    lo = max(0, min(idxs) - pad)
    hi = min(len(bars), max(idxs) + pad + 1)
    return bars.iloc[lo:hi]


def to_bars_list(sel):
    """DataFrame -> 前端用的紧凑数组 [date, o, h, l, c, v]。"""
    return [[x.date, round(x.o, 2), round(x.h, 2), round(x.l, 2), round(x.c, 2), int(x.v)]
            for x in sel.itertuples()]


def _lbl(st, pat, score):
    """信号标记文案。早晨之星 / MA60回踩 没有真实评分，不编造分数。"""
    sc = 0 if pd.isna(score) else int(score)
    if st == "v3":
        return f"{pat} · {sc}分", sc
    if st == "daily":
        return f"每日精选 · {sc}分", sc
    if st == "d2":
        return f"D2缠绕 · {sc}分", sc
    return pat, sc


def build_marks_index(d):
    """{code: {"n": 名称, "m": [标记...]}}，覆盖 V3 / 早晨之星 / D1 / 每日精选（含弱市反弹）。

    标记 = 该股票在这几条策略里命中的所有信号日，前端按当前策略再筛一次。
    """
    frames = []

    p = os.path.join(d.output, "signals_v3.csv")
    if os.path.exists(p):
        sig = pd.read_csv(p, dtype={"code": str, "symbol": str})
        sig["date"] = sig["date"].astype(str)
        sig["entry_date"] = sig["entry_date"].astype(str)
        frames.append(sig.assign(st="v3")[
            ["code", "date", "entry_date", "pattern", "score", "name", "st"]])

    p = os.path.join(d.output, "早晨之星", "signals_k6.csv")
    if os.path.exists(p):
        k6 = pd.read_csv(p, dtype={"code": str})
        k6["date"] = k6["date"].astype(str)
        k6["entry_date"] = k6["entry_date"].astype(str)
        frames.append(k6.assign(st="k6", pattern="早晨之星", score=0, name=k6["code"])[
            ["code", "date", "entry_date", "pattern", "score", "name", "st"]])

    p = os.path.join(d.output, "D1_MA60回踩_信号.csv")
    if os.path.exists(p):
        d1 = pd.read_csv(p, dtype={"code": str})
        d1["date"] = d1["date"].astype(str)
        d1["entry_date"] = d1["entry_date"].astype(str)
        frames.append(d1.assign(st="d1", pattern="MA60回踩", score=0, name=d1["code"])[
            ["code", "date", "entry_date", "pattern", "score", "name", "st"]])

    p = os.path.join(d.output, "每日精选_最终.csv")
    if os.path.exists(p):
        dl = pd.read_csv(p, dtype={"code": str})
        dl["date"] = dl["date"].astype(str)
        dl["entry_date"] = dl["entry_date"].astype(str)
        if "strat" not in dl.columns:
            dl["strat"] = "daily"
        # 弱市反弹与趋势策略共用这张表，用 st 区分（前端按策略显示）
        dl["st"] = dl["strat"].map(lambda x: "rebound" if x == "rebound" else "daily")
        dl["pattern"] = dl["st"].map(lambda x: "弱市反弹" if x == "rebound" else "每日精选")
        frames.append(dl[["code", "date", "entry_date", "pattern", "score", "name", "st"]])

    p = os.path.join(d.output, "D2_MA60缠绕_信号.csv")
    if os.path.exists(p):
        d2 = pd.read_csv(p, dtype={"code": str})
        d2["date"] = d2["date"].astype(str)
        d2["entry_date"] = d2["entry_date"].astype(str)
        frames.append(d2.assign(st="d2", pattern="D2缠绕", name=d2["code"])[
            ["code", "date", "entry_date", "pattern", "score", "name", "st"]])

    if not frames:
        return {}

    allsig = pd.concat(frames, ignore_index=True).drop_duplicates(["code", "date", "pattern"])
    out = {}
    for code, g in allsig.groupby("code"):
        marks = []
        for rr in g.itertuples():
            st = str(rr.st)
            lbl, sc = _lbl(st, str(rr.pattern), rr.score)
            marks.append({"t": rr.date, "x": lbl, "lbl": lbl, "st": st,
                          "s": sc, "en": rr.entry_date})
        marks.sort(key=lambda z: z["t"])
        out[code] = {"n": str(g["name"].iloc[0]), "m": marks}
    return out


def payload(code, bars_dir, entry):
    """组装前端 __BARPAYLOAD：{k, n, bars, m}。股票不存在/无数据返回 None。"""
    fp = bar_path(bars_dir, code)
    if not os.path.exists(fp):
        return None
    try:
        bars = load_bars(fp)
    except Exception:  # noqa: BLE001
        return None
    marks = entry.get("m") or []
    sel = window(bars, [m["t"] for m in marks])
    if sel is None:
        return None
    bl = to_bars_list(sel)
    keep = {b[0] for b in bl}
    ms = [m for m in marks if m["t"] in keep]
    return {"k": code, "n": entry.get("n", code), "bars": bl, "m": ms}
