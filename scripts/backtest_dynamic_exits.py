# -*- coding: utf-8 -*-
"""七策略 × 六种止盈止损规则 的统一回测。

口径（与项目现有 path_stats / 看板一致）：
  - 行情：data/bars/CODE.csv.gz，收盘用 adjclose，OHL 乘复权因子 f=adjclose/close
  - 入场：信号次日开盘（信号里 en 已是可比价，这里用 O[entry] 复权口径）
  - 触发：入场后逐日 real high/low；双触按止损；跳空穿越按开盘成交
  - 成本：双边 0.3%（净 = 毛 − 0.3pp）
  - 无未来函数：所有定价只用信号日及之前的 bar

输出：output/动态止盈止损回测.csv + dashboard/data/dyn_exit.js
"""
import csv
import gzip
import io
import json
import math
import os
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
BARS = os.path.join(BASE, "data", "bars")
OUT = os.path.join(BASE, "output")
sys.path.insert(0, os.path.join(BASE, "scripts"))
from dynamic_exit_rules import dyn_levels, BASE_TP, BASE_SL, BASE_HOLD, FEE

RULES = ["base", "hold", "ma", "fib", "fibcap", "atr", "blend", "rmult"]


def load_js(name, var):
    p = os.path.join(DATA, name)
    with io.open(p, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_bars(code):
    p = os.path.join(BARS, str(code).replace("/", "_") + ".csv.gz")
    if not os.path.exists(p):
        return None
    rows = []
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                c = float(r["close"]); a = float(r["adjclose"])
                if c <= 0 or a <= 0:
                    continue
                fct = a / c
                rows.append((r["date"], float(r["open"]) * fct, float(r["high"]) * fct,
                             float(r["low"]) * fct, a))
            except (ValueError, KeyError):
                continue
    return rows


def indicators(bars, sig_date, entry_date):
    """算信号日的指标与入场价。返回 ctx 或 None。返回 (ctx, si, ei)。"""
    n = len(bars)
    dates = [b[0] for b in bars]
    si = bisect_left(dates, sig_date)
    ei = bisect_left(dates, entry_date)
    if si >= n or ei >= n or dates[si] != sig_date or dates[ei] != entry_date:
        return None
    # 信号日之前至少 200 根
    if si < 200:
        return None
    C = [b[4] for b in bars]
    H = [b[2] for b in bars]
    L = [b[3] for b in bars]
    entry = bars[ei][1]
    if entry <= 0:
        return None
    ma = {}
    for p in (20, 60, 120, 200):
        ma[p] = sum(C[si - p + 1:si + 1]) / p
    # ATR14（Wilder 简化：近 14 日 TR 均值）
    trs = []
    for k in range(si - 13, si + 1):
        tr = max(H[k] - L[k], abs(H[k] - C[k - 1]), abs(L[k] - C[k - 1]))
        trs.append(tr)
    atr = sum(trs) / 14.0
    w = C[max(0, si - 59):si + 1]
    hh = H[max(0, si - 59):si + 1]
    ll = L[max(0, si - 59):si + 1]
    ctx = {
        "entry": entry, "atr": atr,
        "ma20": ma[20], "ma60": ma[60], "ma120": ma[120], "ma200": ma[200],
        "hi60": max(hh), "lo60": min(ll),
        "swing_hi": max(w), "swing_lo": min(w),
        "stop_struct": None,
    }
    return ctx, si, ei


def bisect_left(arr, x):
    lo, hi = 0, len(arr)
    while lo < hi:
        m = (lo + hi) // 2
        if arr[m] < x:
            lo = m + 1
        else:
            hi = m
    return lo


def simulate(bars, ei, sl, tp, hold):
    """从入场日逐日判定。返回 (毛收益%, 持有日, 出场方式, 止损价, 止盈价)。"""
    n = len(bars)
    last = min(ei + hold - 1, n - 1)
    entry = bars[ei][1]
    if last <= ei:
        return None
    for k in range(ei, last + 1):
        _o, _h, _l, _c = bars[k][1], bars[k][2], bars[k][3], bars[k][4]
        op = (_o / entry - 1) * 100
        hi = (_h / entry - 1) * 100
        lo = (_l / entry - 1) * 100
        # 双触按止损（保守）：先判止损
        if sl is not None and lo <= (sl / entry - 1) * 100:
            ret = min((sl / entry - 1) * 100, op) if op < (sl / entry - 1) * 100 else (sl / entry - 1) * 100
            return ret, k - ei + 1, "止损", sl, tp
        if tp is not None and hi >= (tp / entry - 1) * 100:
            tpr = (tp / entry - 1) * 100
            ret = max(tpr, op) if op > tpr else tpr
            return ret, k - ei + 1, "止盈", sl, tp
    ret = (bars[last][4] / entry - 1) * 100
    return ret, last - ei + 1, "到期", sl, tp


def base_ctx(ctx, stg):
    c = dict(ctx)
    c["base_tp"] = BASE_TP[stg]
    c["base_sl"] = BASE_SL[stg]
    c["base_hold"] = BASE_HOLD[stg]
    # 结构止损：K7 / K6（用信号里的现成止损反推，见主流程注入）
    return c


def need_bars(signals):
    """只加载有信号的 code。"""
    codes = sorted({r["c"] for r in signals})
    cache = {}
    miss = 0
    for i, c in enumerate(codes):
        b = load_bars(c)
        if b is None:
            miss += 1
        cache[c] = b
        if (i + 1) % 1000 == 0:
            print("  行情缓存 %d/%d" % (i + 1, len(codes)), file=sys.stderr)
    return cache, miss


def collect_signals(limit=0):
    raw = load_js("signals.js", "__SIGNALS")
    groups = {
        "v3": [r for r in raw if "突破回踩" not in (r.get("p") or "")],
        "k7": [r for r in raw if "突破回踩" in (r.get("p") or "")],
        "k6": load_js("signals_k6.js", "__SIGNALS_K6"),
        "d1": load_js("signals_d1.js", "__SIGNALS_D1"),
        "d2": load_js("signals_d2.js", "__SIGNALS_D2"),
        "daily": load_js("signals_daily.js", "__SIGNALS_DAILY"),
        "rebound": load_js("signals_rebound.js", "__SIGNALS_REBOUND"),
    }
    if limit:
        groups = {k: v[:limit] for k, v in groups.items()}
    return groups


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="每策略只取前 N 条（调试用）")
    args = ap.parse_args()
    groups = collect_signals(args.limit)
    total = sum(len(v) for v in groups.values())
    print("七策略信号合计 %d 条，加载行情..." % total, file=sys.stderr)
    allsig = [r for v in groups.values() for r in v]
    cache, miss = need_bars(allsig)
    print("行情缺失 code %d 个" % miss, file=sys.stderr)

    summary = []
    detail = []

    for stg, sigs in groups.items():
        print("回测 %s (%d 条)..." % (stg, len(sigs)), file=sys.stderr)
        stats = {r: [] for r in RULES}   # (gross, days, way)
        for r in sigs:
            b = cache.get(r["c"])
            if not b:
                continue
            ic = indicators(b, r["d"], r["e"])
            if not ic:
                continue
            ctx, si, ei = ic
            # 结构止损：K7 箱底 / K6 星线低点 —— 用现成 ex 无法反推，
            # 用信号日近 20 日最低作为结构位近似（纯信号日数据，无未来函数）
            if stg in ("k7", "k6"):
                ctx["stop_struct"] = min(x[3] for x in b[max(0, si - 19):si + 1])
            c0 = base_ctx(ctx, stg)
            for rule in RULES:
                if rule == "base":
                    # 现行出场：直接用信号里现成的 ex/exd/exw，保证与看板口径一致
                    if r.get("ex") is None or r.get("exw") == "持有中":
                        continue
                    gross = float(r["ex"])
                    days = int(r.get("exd") or 30)
                    way = r.get("exw") or "到期"
                    stats[rule].append((gross, days, way, "现行固定档", None, None))
                    continue
                sl, tp, hold, note = dyn_levels(c0, rule)
                out = simulate(b, ei, sl, tp, hold)
                if out is None:
                    continue
                gross, days, way, ssl, stp = out
                stats[rule].append((gross, days, way, note, ssl, stp))

        for rule in RULES:
            arr = stats[rule]
            if not arr:
                continue
            gross = [x[0] for x in arr]
            net = [g - FEE for g in gross]
            win = sum(1 for x in net if x > 0) / len(net) * 100
            avg = sum(net) / len(net)
            pos = [x for x in net if x > 0]
            neg = [x for x in net if x <= 0]
            pf = (sum(pos) / abs(sum(neg))) if neg and sum(neg) != 0 else float("inf")
            ways = defaultdict(int)
            for x in arr:
                ways[x[2]] += 1
            rec = {
                "策略": stg.upper(), "规则": rule, "样本": len(arr),
                "净胜率%": round(win, 2), "净均值%": round(avg, 3),
                "盈亏比": round(pf, 3),
                "止盈%": round(ways.get("止盈", 0) / len(arr) * 100, 1),
                "止损%": round(ways.get("止损", 0) / len(arr) * 100, 1),
                "到期%": round(ways.get("到期", 0) / len(arr) * 100, 1),
                "平均持有日": round(sum(x[1] for x in arr) / len(arr), 1),
                "说明": arr[0][3],
            }
            summary.append(rec)
            # 抽样存明细（每个策略×规则留 200 条，够看价格长什么样）
            for x in arr[:200]:
                detail.append({
                    "策略": stg.upper(), "规则": rule,
                    "止损价": round(x[4], 4) if x[4] else "",
                    "止盈价": round(x[5], 4) if x[5] else "",
                    "毛收益%": round(x[0], 3), "净收益%": round(x[0] - FEE, 3),
                    "持有日": x[1], "出场": x[2],
                })

    # 写 CSV
    os.makedirs(OUT, exist_ok=True)
    pcsv = os.path.join(OUT, "动态止盈止损回测.csv")
    with io.open(pcsv, "w", encoding="utf-8-sig", newline="") as f:
        cols = ["策略", "规则", "样本", "净胜率%", "净均值%", "盈亏比", "止盈%", "止损%", "到期%", "平均持有日", "说明"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in summary:
            w.writerow(r)
    pdet = os.path.join(OUT, "动态止盈止损_价格样例.csv")
    with io.open(pdet, "w", encoding="utf-8-sig", newline="") as f:
        cols = ["策略", "规则", "止损价", "止盈价", "毛收益%", "净收益%", "持有日", "出场"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in detail:
            w.writerow(r)

    # 写看板数据
    pjs = os.path.join(DATA, "dyn_exit.js")
    with io.open(pjs, "w", encoding="utf-8") as f:
        f.write("window.__DYNEXIT=" + json.dumps({"summary": summary, "detail": detail},
                                                 ensure_ascii=False, separators=(",", ":")) + ";")

    print("\n=== 回测汇总（净口径，扣 0.3%）===")
    for stg in groups:
        print("-- %s" % stg.upper())
        for r in summary:
            if r["策略"] == stg.upper():
                print("   %-7s n=%-6d 净胜率=%5.1f%% 净均值=%+6.3f%% PF=%5.2f 持有=%.1f日"
                      % (r["规则"], r["样本"], r["净胜率%"], r["净均值%"], r["盈亏比"], r["平均持有日"]))
    print("-> %s" % pcsv)
    print("-> %s" % pjs)


if __name__ == "__main__":
    main()
