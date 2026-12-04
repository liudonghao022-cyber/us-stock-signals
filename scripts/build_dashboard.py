# -*- coding: utf-8 -*-
"""生成 V3 精选信号看板：表格数据 + 每只股票一段 K 线（覆盖该股全部信号）+ 前端页面。

每只股票一个 K 线文件：从「最早信号 -120 根」到「最新信号 +120 根」，
这样拖动/缩放能在这只股票的整个信号区间里移动，不会因为窗口太小看不到别的信号。

用法: python scripts/build_dashboard.py
输出: dashboard/data/signals.js、dashboard/data/bars/<代码>.js
"""
import gzip
import io
import json
import os
import re
import shutil
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

PAD = 120         # 最早/最晚信号前后各留多少根


def load_bars(path):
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


def main():
    SKIP_BARS = "--skip-bars" in sys.argv      # 只刷信号表/面板，不动 K 线文件
    d = mdirs("美股", create=True)
    dash = os.path.join(d.base, "dashboard")
    dd = os.path.join(dash, "data")
    dbars = os.path.join(dd, "bars")
    # 不再整目录删除重建（会触发批量删除保护）；直接原地覆盖。
    # 只有「当前信号表里的股票」会被读取，旧股票文件留着不影响正确性。
    os.makedirs(dbars, exist_ok=True)

    sig = pd.read_csv(os.path.join(d.output, "signals_v3.csv"),
                      dtype={"code": str, "symbol": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    for c in ["close", "entry", "r1", "r5", "r15", "r30", "r_now", "hold_days", "score", "pct",
              "vr", "atr20", "adv20", "dist_ma60", "gain60", "max30", "min30"]:
        sig[c] = pd.to_numeric(sig[c], errors="coerce")
    sig = sig.sort_values(["date", "score"], ascending=[True, False]).reset_index(drop=True)

    # 合并 -15% 止损的退出结果
    ef = os.path.join(d.output, "信号退出明细.csv")
    if os.path.exists(ef):
        ex = pd.read_csv(ef, dtype={"code": str})
        ex["date"] = ex["date"].astype(str)
        ex = ex[["code", "date", "exit_ret", "exit_day", "exit_way"]]
        sig = sig.merge(ex, on=["code", "date"], how="left")
        print(f"已合并退出明细 {sig['exit_ret'].notna().sum()} 条")

    rows = []
    for r in sig.itertuples():
        rows.append({
            "c": r.code, "n": r.name, "b": r.board, "d": r.date, "e": r.entry_date,
            "cl": None if pd.isna(r.close) else round(float(r.close), 2),
            "en": None if pd.isna(r.entry) else round(float(r.entry), 3),
            "r1": None if pd.isna(r.r1) else round(float(r.r1), 2),
            "r5": None if pd.isna(r.r5) else round(float(r.r5), 2),
            "r15": None if pd.isna(r.r15) else round(float(r.r15), 2),
            "r30": None if pd.isna(r.r30) else round(float(r.r30), 2),
            "rn": None if pd.isna(r.r_now) else round(float(r.r_now), 2),
            "hd": None if pd.isna(r.hold_days) else int(r.hold_days),
            "ex": None if pd.isna(getattr(r, "exit_ret", None)) else round(float(r.exit_ret), 2),
            "exd": None if pd.isna(getattr(r, "exit_day", None)) else int(r.exit_day),
            "exw": None if pd.isna(getattr(r, "exit_way", None)) else str(r.exit_way),
            "s": int(r.score), "p": r.pattern, "pa": r.pattern_all,
            "pc": round(float(r.pct), 2), "vr": round(float(r.vr), 2),
            "at": round(float(r.atr20), 2), "ad": int(r.adv20),
            "dm": round(float(r.dist_ma60), 2), "g6": round(float(r.gain60), 2),
        })
    with open(os.path.join(dd, "signals.js"), "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS=")
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"信号 {len(rows)} 条 -> data/signals.js")

    # ---------------- 第二条策略：早晨之星（独立数据文件） ----------------
    k6_path = os.path.join(d.output, "早晨之星", "signals_k6.csv")
    k6_rows = []
    if os.path.exists(k6_path):
        k6 = pd.read_csv(k6_path, dtype={"code": str})
        k6["date"] = k6["date"].astype(str)
        k6["entry_date"] = k6["entry_date"].astype(str)
        for r in k6.itertuples():
            k6_rows.append({
                "c": r.code, "n": r.name, "b": "", "d": r.date, "e": r.entry_date,
                "cl": None if pd.isna(r.close) else round(float(r.close), 2),
                "en": None if pd.isna(r.entry) else round(float(r.entry), 3),
                "r1": None if pd.isna(r.r1) else round(float(r.r1), 2),
                "r5": None if pd.isna(r.r5) else round(float(r.r5), 2),
                "r15": None if pd.isna(r.r15) else round(float(r.r15), 2),
                "r30": None if pd.isna(r.r30) else round(float(r.r30), 2),
                "rn": None, "hd": None,
                "ex": None if pd.isna(r.exit_ret) else round(float(r.exit_ret), 2),
                "exd": None if pd.isna(r.exit_day) else int(r.exit_day),
                "exw": str(r.exit_way),
                "s": None, "p": "早晨之星", "pa": "早晨之星",
                "pc": round(float(r.pct), 2), "vr": round(float(r.vr), 2),
                "at": round(float(r.atr20), 2), "ad": 0,
                "dm": round(float(r.dist_ma60), 2), "g6": round(float(r.gain60), 2),
            })
        with open(os.path.join(dd, "signals_k6.js"), "w", encoding="utf-8") as f:
            f.write("window.__SIGNALS_K6=")
            json.dump(k6_rows, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print(f"早晨之星 {len(k6_rows)} 条 -> data/signals_k6.js")

    # ---------------- 每只股票一段 K 线（V3 + 早晨之星 + D1 取并集） ----------------
    frames = [sig.assign(st="v3")[["code", "date", "entry_date", "pattern", "pct", "vr", "score", "name", "st"]]]
    if k6_rows:
        k6f = pd.DataFrame(k6_rows)
        k6f = k6f.assign(entry_date=k6f["e"], pattern="早晨之星", pct=0.0, vr=0.0,
                         score=0, name=k6f["n"], code=k6f["c"], date=k6f["d"], st="k6")
        frames.append(k6f[["code", "date", "entry_date", "pattern", "pct", "vr", "score", "name", "st"]])
    d1_path = os.path.join(d.output, "D1_MA60回踩_信号.csv")
    if os.path.exists(d1_path):
        d1 = pd.read_csv(d1_path, dtype={"code": str})
        d1["date"] = d1["date"].astype(str)
        d1["entry_date"] = d1["entry_date"].astype(str)
        d1["name"] = d1["code"]
        d1["pattern"] = "MA60回踩"
        d1["pct"] = 0.0
        d1["vr"] = 0.0
        d1["score"] = 0
        d1["st"] = "d1"
        frames.append(d1[["code", "date", "entry_date", "pattern", "pct", "vr", "score", "name", "st"]])
    dl_path = os.path.join(d.output, "每日精选_最终.csv")
    if os.path.exists(dl_path):
        dl = pd.read_csv(dl_path, dtype={"code": str})
        dl["date"] = dl["date"].astype(str)
        dl["entry_date"] = dl["entry_date"].astype(str)
        # 弱市反弹与趋势策略共用这张表，用 strat 区分（st 决定前端按哪个策略显示）
        if "strat" not in dl.columns:
            dl["strat"] = "daily"
        dl["st"] = dl["strat"].map(lambda x: "rebound" if x == "rebound" else "daily")
        dl["pattern"] = dl["st"].map(lambda x: "弱市反弹" if x == "rebound" else "每日精选")
        dl["pct"] = 0.0
        dl["vr"] = 0.0
        frames.append(dl[["code", "date", "entry_date", "pattern", "pct", "vr", "score", "name", "st"]])
    # 同一只票同一天可能同时命中多个策略/形态，这里按 (code,date,pattern) 去重，
    # 保留多条，前端再按当前策略挑一条；否则每日精选的标记会被 V3 同名日期吞掉。
    allsig = pd.concat(frames, ignore_index=True).drop_duplicates(["code", "date", "pattern"])

    done, missing, total_bars = 0, 0, 0
    for code, g in ([] if SKIP_BARS else allsig.groupby("code")):
        fp = os.path.join(d.bars, code.replace("/", "_") + ".csv.gz")
        if not os.path.exists(fp):
            missing += 1
            continue
        try:
            bars = load_bars(fp)
        except Exception:  # noqa: BLE001
            missing += 1
            continue
        pos = {x: i for i, x in enumerate(bars["date"].tolist())}
        idxs = [pos[x] for x in g["date"] if x in pos]
        if not idxs:
            missing += 1
            continue
        lo = max(0, min(idxs) - PAD)
        hi = min(len(bars), max(idxs) + PAD + 1)
        sel = bars.iloc[lo:hi]
        bl = [[x.date, round(x.o, 2), round(x.h, 2), round(x.l, 2), round(x.c, 2), int(x.v)]
              for x in sel.itertuples()]
        keep = {b[0] for b in bl}
        marks = []
        for rr in g.itertuples():
            if rr.date not in keep:
                continue
            st = str(getattr(rr, "st", ""))
            pat = str(rr.pattern)
            sc = 0 if pd.isna(rr.score) else int(rr.score)
            if st == "v3":
                lbl = f"{pat} · {sc}分"
            elif st == "daily":
                lbl = f"每日精选 · {sc}分"
            else:
                lbl = pat            # 早晨之星 / MA60回踩：没有真实评分，不编造分数
            marks.append({"t": rr.date, "x": lbl, "lbl": lbl, "st": st,
                          "s": sc, "en": rr.entry_date})
        marks.sort(key=lambda z: z["t"])
        payload = {"k": code, "n": str(g["name"].iloc[0]), "bars": bl, "m": marks}
        with open(os.path.join(dbars, code.replace("/", "_") + ".js"), "w", encoding="utf-8") as f:
            f.write("window.__BARPAYLOAD=")
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        done += 1
        total_bars += len(bl)

    files = os.listdir(dbars)
    size = sum(os.path.getsize(os.path.join(dbars, x)) for x in files)
    if SKIP_BARS:
        done = len(files)
        print(f"K 线文件已存在 {len(files)} 个（本次跳过重写，{size/1e6:.1f} MB）")
    else:
        print(f"K 线文件 {len(files)} 个（股票 {done}，缺失 {missing}），"
              f"共 {total_bars:,} 根，{size/1e6:.1f} MB")

    # ---------------- 路径分位数 + 止盈止损回测面板 ----------------
    qf = os.path.join(d.output, "路径分位数.csv")
    rf = os.path.join(d.output, "止盈止损回测.csv")
    payload = {}
    if os.path.exists(qf):
        q = pd.read_csv(qf)
        payload["q"] = q.to_dict(orient="records")
    if os.path.exists(rf):
        r = pd.read_csv(rf)
        payload["rules"] = r.to_dict(orient="records")
    if payload:
        with open(os.path.join(dd, "pathstats.js"), "w", encoding="utf-8") as f:
            f.write("window.__PATHSTATS=")
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print("路径面板 -> data/pathstats.js")

    print(f"看板目录: {dash}")

    # ---------------- 构建版本戳 + 静态脚本缓存失效 ----------------
    # 每次构建把 index.html 里 data/*.js 的 ?v= 换成新时间戳，
    # 否则浏览器会继续用旧缓存（历史上「列表里有已经不该出现的信号」就是这么来的）。
    ver = time.strftime("%Y%m%d%H%M%S")
    info = {
        "version": ver,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "v3": {"n": len(rows), "first": min([r["d"] for r in rows], default=None),
               "last": max([r["d"] for r in rows], default=None)},
        "k6": {"n": len(k6_rows), "first": min([r["d"] for r in k6_rows], default=None),
               "last": max([r["d"] for r in k6_rows], default=None)},
        "bars": {"files": len(files), "stocks": done, "missing": missing},
    }
    dlf = os.path.join(d.output, "每日精选_最终.csv")
    if os.path.exists(dlf):
        dl = pd.read_csv(dlf, dtype={"code": str, "date": str})
        info["daily"] = {"n": int(len(dl)), "first": dl["date"].min(), "last": dl["date"].max(),
                         "file_mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                                                     time.localtime(os.path.getmtime(dlf)))}
    with open(os.path.join(dd, "build_info.js"), "w", encoding="utf-8") as f:
        f.write("window.__BUILD=")
        json.dump(info, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    idx = os.path.join(dash, "index.html")
    if os.path.exists(idx):
        s = io.open(idx, encoding="utf-8").read()
        s2 = re.sub(r'src="data/([^"?]+)(\?[^"]*)?"', r'src="data/\1?v=%s"' % ver, s)
        if s2 != s:
            io.open(idx, "w", encoding="utf-8").write(s2)
        print(f"缓存版本 v={ver}（index.html 已刷新 {s2.count('?v=' + ver)} 处引用）")


if __name__ == "__main__":
    main()
