# -*- coding: utf-8 -*-
"""市场状态（MA200 过滤）：等权全市场指数 与 SPY 同时在其 200 日均线上方，才允许开新仓。

指数构造：用 benchmark_forward.csv 的日度等权收益复利（同池同期，无外部数据依赖）。
SPY：data/bars/SPY.csv.gz 的复权收盘。
输出：output/市场状态.csv、output/市场状态_spy.csv（date, index, ma200, ok）
"""
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

FILE = "市场状态.csv"
FILE_SPY = "市场状态_spy.csv"


def build(d, ma=200, src="ew"):
    if src == "spy":
        from lib import engine
        b = engine.load_bars(d.bars, "SPY")
        s2 = b.set_index(b["date"].astype(str))["adjclose"].astype(float).rename("index")
        idx = s2
    else:
        b = pd.read_csv(os.path.join(d.output, "benchmark_forward.csv"), dtype={"date": str})
        b = b[b["horizon"] == 1].sort_values("date")
        ret = b.set_index("date")["mean"].astype(float) / 100.0
        idx = (100000 * (1 + ret).cumprod()).rename("index")
    ma_s = idx.rolling(ma).mean().rename("ma200")
    out = pd.concat([idx, ma_s], axis=1).reset_index().rename(columns={"date": "date"})
    out = out.rename(columns={"index": "index_raw"})
    out["ok"] = (out["index_raw"] > out["ma200"]).fillna(False)
    out = out.rename(columns={"index_raw": "index"})
    fname = "市场状态.csv" if src == "ew" else f"市场状态_{src}.csv"
    path = os.path.join(d.output, fname)
    out.round(2).to_csv(path, index=False, encoding="utf-8-sig")
    return out


def load_ok(d, require_spy=False):
    """返回 {date: True/False}；文件不存在则全部放行。

    require_spy=True 时，要求「等权指数」与「SPY」同时在其 MA200 上方；
    任一表缺日期一律按 False（保守，避免熊市漏信号）。
    """
    path = os.path.join(d.output, FILE)
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path, dtype={"date": str})
    ok = dict(zip(df["date"], df["ok"].astype(bool)))
    if require_spy:
        p2 = os.path.join(d.output, FILE_SPY)
        if not os.path.exists(p2):
            print(f"[market_state] 缺少 {FILE_SPY}，回退为等权口径", flush=True)
            return ok
        d2 = pd.read_csv(p2, dtype={"date": str})
        spy = dict(zip(d2["date"], d2["ok"].astype(bool)))
        ok = {k: bool(v and spy.get(k, False)) for k, v in ok.items()}
    return ok


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="ew", choices=["ew", "spy"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    d = mdirs("美股", create=True)
    out = build(d, src=a.src)
    if a.out:
        out.round(2).to_csv(os.path.join(d.output, a.out), index=False, encoding="utf-8-sig")
        print("->", a.out)
    ok = out["ok"].mean() * 100
    print(f"市场状态：{len(out)} 个交易日，处于 MA200 之上的比例 {ok:.1f}%")
    last = out.iloc[-1]
    print(f"最新 {last['date']}：指数 {last['index']:,.0f}  MA200 {last['ma200']:,.0f}  "
          f"{'✅ 可开仓' if last['ok'] else '⛔ 停止开仓'}")


if __name__ == "__main__":
    main()
