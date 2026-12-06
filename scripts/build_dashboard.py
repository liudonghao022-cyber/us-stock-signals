# -*- coding: utf-8 -*-
"""生成 V3 精选信号看板：表格数据 + 每只股票一段 K 线（覆盖该股全部信号）+ 前端页面。

每只股票一个 K 线文件：从「最早信号 -120 根」到「最新信号 +120 根」，
这样拖动/缩放能在这只股票的整个信号区间里移动，不会因为窗口太小看不到别的信号。

用法: python scripts/build_dashboard.py
输出: dashboard/data/signals.js、dashboard/data/bars/<代码>.js
"""
import io
import json
import os
import re
import sys
import time

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402
from lib import barfeed  # noqa: E402


def _build_one(args):
    """子进程：读一只股票的 csv.gz -> 写一个 data/bars/<code>.js。"""
    code, entry, bars_dir, dbars = args
    p = barfeed.payload(code, bars_dir, entry)
    if p is None:
        return code, 0, "missing"
    with open(os.path.join(dbars, code.replace("/", "_") + ".js"), "w", encoding="utf-8") as f:
        f.write("window.__BARPAYLOAD=")
        json.dump(p, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    return code, len(p["bars"]), "ok"


def main():
    # K 线默认不预生成：看板走 serve.py 的 /api/bars 按需读（本机每写一个文件约 1.6s，
    # 4,903 只 = 2 小时）。加 --bars 才重建静态兜底文件（file:// 打开时用）。
    WRITE_BARS = "--bars" in sys.argv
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
        # 2026-12-06 低点替代通道新增字段；兼容旧 CSV（缺列时按「标准通道」处理）
        for _c in ("alt", "low2", "low1", "low0", "gap2", "gap0"):
            if _c not in k6.columns:
                k6[_c] = 0 if _c == "alt" else None
        k6["alt"] = pd.to_numeric(k6["alt"], errors="coerce").fillna(0).astype(int)

        def _f2(v):
            return None if v is None or pd.isna(v) else round(float(v), 2)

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
                "al": int(r.alt),
                "lw2": _f2(r.low2), "lw1": _f2(r.low1), "lw0": _f2(r.low0),
                "gl2": _f2(r.gap2), "gl0": _f2(r.gap0),
            })
        with open(os.path.join(dd, "signals_k6.js"), "w", encoding="utf-8") as f:
            f.write("window.__SIGNALS_K6=")
            json.dump(k6_rows, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print(f"早晨之星 {len(k6_rows)} 条 -> data/signals_k6.js")

    # ---------------- 每只股票一段 K 线（V3 + 早晨之星 + D1 + 每日精选 取并集） ----------------
    # 标记索引与窗口口径统一在 lib/barfeed.py，服务端 /api/bars 用的是同一份逻辑。
    idx = barfeed.build_marks_index(d)
    print(f"K 线标记索引 {len(idx)} 只股票")

    done, missing, total_bars = 0, 0, 0
    if WRITE_BARS and idx:
        from concurrent.futures import ProcessPoolExecutor
        jobs = [(code, ent, d.bars, dbars) for code, ent in idx.items()]
        with ProcessPoolExecutor(max_workers=16) as ex:
            for n, (code, nb, st) in enumerate(ex.map(_build_one, jobs, chunksize=8), 1):
                if st == "ok":
                    done += 1
                    total_bars += nb
                else:
                    missing += 1
                if n % 500 == 0:
                    print(f"  K 线 {n}/{len(jobs)} …", flush=True)

    files = os.listdir(dbars)
    size = sum(os.path.getsize(os.path.join(dbars, x)) for x in files)
    if not WRITE_BARS:
        done = len(idx)
        print(f"K 线改为按需供给（serve.py /api/bars），跳过预生成；"
              f"静态兜底文件保留 {len(files)} 个（{size/1e6:.1f} MB，可能不是最新）")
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

    # 2026-12-06 加守卫：重建信号表会冲掉 enrich_signals.py / patch_dynamic_stops.py
    # 补的 r0~r30 与 tpx/slx。流水线里顺序是对的，手动单跑本脚本就会漏，
    # 结果是看板 0日%~30日% 整片空白。这里缺了就自动补跑并校验。
    from _ensure_enriched import ensure
    ensure()


if __name__ == "__main__":
    main()
