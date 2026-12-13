# -*- coding: utf-8 -*-
"""按市场 Profile 跑回测（指标共用 + 参数分市场 + T+1 入场）

用法:
  python scripts/run_backtest.py --market A股
  python scripts/run_backtest.py --market 美股 --start 2015-01-01
输出: <市场>/output/signals.csv, 日志写 <市场>/logs/
"""
import argparse
import os
import sys
import time

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from lib import engine, market_state, profiles  # noqa: E402
from lib.paths import mdirs  # noqa: E402


def non_common_filter(univ):
    """美股剔除非普通股（优先股/权证/SPAC/票据）。"""
    import re
    name_re = re.compile(
        r"acquisition|\bspac\b|\bunits?\b|warrants?|\betn\b|exchange traded note|notes? due|depositary|preferred|%",
        re.I)
    base_set = set(univ["symbol"].astype(str))
    names = dict(zip(univ["symbol"].astype(str), univ["name"].fillna("")))

    def bad(sym, nm):
        s = str(sym).upper()
        if s == "GOOGL":
            return False
        if re.match(r"^[A-Z]{1,5}-P[A-Z]?$", s):
            return True
        if name_re.search(str(nm)):
            return True
        if len(s) == 5 and s[-1] in "LZWUP":
            if s[-1] == "P":
                return True
            q = s[:4]
            if q in base_set and str(names.get(q, "")).strip().lower() == str(nm).strip().lower():
                return True
        return False

    keep = [s for s in univ["symbol"] if not bad(s, names.get(s, ""))]
    return univ[univ["symbol"].isin(keep)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", default="美股", choices=["美股"])
    ap.add_argument("--profile", default="美股",
                    help="参数档：美股(默认,V2) / 美股-V0(改造前) / 美股-V3(精选)")
    ap.add_argument("--start", default="2005-04-01")
    # end 默认取行情最新交易日（SPY 末行），不再写死——否则行情更新后回测仍停在旧日期。
    # 2026-12-13 修复：原先写死 2026-11-26，导致 V3/K7 信号比行情晚 11 个交易日。
    ap.add_argument("--end", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只（排查用）")
    ap.add_argument("--no-ma", action="store_true", help="关闭市场 MA200 过滤")
    args = ap.parse_args()

    p = profiles.get(args.profile)
    d = mdirs(args.market, create=True)

    if not args.end:
        # 从 SPY 行情末行取最新交易日作为默认 end
        import gzip as _gzip
        _spy = os.path.join(d.bars, "SPY.csv.gz")
        try:
            with _gzip.open(_spy, "rt", encoding="utf-8") as _f:
                _lines = [ln for ln in _f.read().strip().split("\n") if ln.strip()]
            args.end = _lines[-1].split(",")[0]
        except Exception:  # noqa: BLE001
            args.end = "2030-12-31"   # 兜底：不截断（正常不会走到）
        print(f"回测截止日：{args.end}（取自行情最新交易日）", flush=True)

    univ = pd.read_csv(d.universe, dtype=str)
    univ = univ[univ["symbol"].notna() & (univ["symbol"].str.strip() != "")]
    if args.market == "美股":
        before = len(univ)
        univ = non_common_filter(univ)
        print(f"美股普通股 {len(univ)} 只（原始 {before}）", flush=True)

    caps = {}
    if os.path.exists(d.float_cap):
        cdf = pd.read_csv(d.float_cap, dtype={"ticker": str})
        caps = {r["ticker"]: float(r["nmc_wan"]) for _, r in cdf.iterrows()}

    info = {r["symbol"]: {"market": r["market"], "board": r["board"], "name": r["name"],
                          "ticker": r["ticker"], "nmc_wan": caps.get(r["ticker"])}
            for _, r in univ.iterrows()}
    have = [s for s in info if os.path.exists(os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))]
    have = sorted(have)
    if args.limit:
        have = have[:args.limit]
    print(f"[{args.market}] 股票 {len(info)}，有数据 {len(have)}，参数档 {p.name}", flush=True)
    print(f"  准入: 价格>={p.min_price} 成交额>={p.min_adv:.0f} 流通市值 {p.min_float_cap}-{p.max_float_cap}亿 "
          f"冷却 {p.cooldown_days}日 | 入场 {p.entry}", flush=True)

    mok = (market_state.load_ok(d, require_spy=getattr(p, "require_spy", False))
           if (getattr(p, "use_market_ma", False) and not args.no_ma) else None)
    if mok:
        print(f"市场 MA200 过滤：开启（{sum(mok.values())}/{len(mok)} 天可开仓）", flush=True)

    t0, out, done = time.time(), [], 0
    for sym in sorted(have):
        r = engine.signal_rows(d.bars, sym, info[sym], p, args.start, args.end)
        done += 1
        if r:
            if mok:
                r = [x for x in r if mok.get(x["date"], False)]
            out.extend(r)
        if done % 1000 == 0:
            print(f"  {done}/{len(have)} 信号 {len(out)} {time.time()-t0:.0f}s", flush=True)

    df = pd.DataFrame(out)
    if df.empty:
        print("无信号")
        return
    df = df.sort_values(["date", "market", "score"], ascending=[True, True, False])
    path = args.out or d.signals
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"信号 {len(df)} 条 -> {path}")
    print(f"入场跳过统计: {engine.STATS}")
    print(f"区间 {df['date'].min()} ~ {df['date'].max()}")


if __name__ == "__main__":
    main()
