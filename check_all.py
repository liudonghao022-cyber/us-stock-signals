# -*- coding: utf-8 -*-
"""全量一致性检查：文件新鲜度 + 过期数字扫描 + 口径一致性。"""
import io
import json
import os
import re
import time

import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "output")
DASH = os.path.join(BASE, "dashboard")


def mt(p):
    return os.path.getmtime(p) if os.path.exists(p) else 0


def f(t):
    return time.strftime("%m-%d %H:%M", time.localtime(t)) if t else "缺失"


def main():
    print("=" * 76)
    print("一、关键产物的时间戳（谁比谁新）")
    print("=" * 76)
    files = [
        ("信号", os.path.join(OUT, "signals_v3.csv")),
        ("退出明细", os.path.join(OUT, "信号退出明细.csv")),
        ("持仓路径", os.path.join(OUT, "持仓路径.csv")),
        ("市场状态", os.path.join(OUT, "市场状态.csv")),
        ("早晨之星信号", os.path.join(OUT, "早晨之星", "signals_k6.csv")),
        ("资金模拟", os.path.join(OUT, "资金模拟.csv")),
        ("资金曲线", os.path.join(OUT, "资金曲线.csv")),
        ("回撤明细", os.path.join(OUT, "回撤明细.csv")),
        ("看板 signals.js", os.path.join(DASH, "data", "signals.js")),
        ("看板 signals_k6.js", os.path.join(DASH, "data", "signals_k6.js")),
        ("看板 capsim.js", os.path.join(DASH, "data", "capsim.js")),
        ("看板 drawdown.js", os.path.join(DASH, "data", "drawdown.js")),
        ("看板 dist.js", os.path.join(DASH, "data", "dist.js")),
        ("看板 capital.js", os.path.join(DASH, "data", "capital.js")),
        ("看板 bench.js", os.path.join(DASH, "data", "bench.js")),
        ("指数", os.path.join(DASH, "index.html")),
        ("条件说明", os.path.join(DASH, "条件说明.html")),
        ("README", os.path.join(BASE, "README.md")),
        ("系统说明", os.path.join(BASE, "系统说明.md")),
    ]
    base_t = {}
    for name, p in files:
        t = mt(p)
        base_t[name] = t
        print(f"  {f(t)}  {name:16} {os.path.basename(p)}")

    print("\n  依赖关系检查：")
    sig_t = base_t["信号"]
    ok = True
    for dep in ("退出明细", "持仓路径", "看板 signals.js"):
        good = base_t[dep] >= sig_t - 5
        ok &= good
        print(f"    {'OK  ' if good else 'STALE'} {dep} 不早于 信号")
    k6_t = base_t["早晨之星信号"]
    good = base_t["看板 signals_k6.js"] >= k6_t - 5
    ok &= good
    print(f"    {'OK  ' if good else 'STALE'} 看板 signals_k6.js 不早于 早晨之星信号")
    good = base_t["看板 capsim.js"] >= base_t["资金曲线"] - 5
    ok &= good
    print(f"    {'OK  ' if good else 'STALE'} capsim.js 不早于 资金曲线")

    print("\n" + "=" * 76)
    print("二、过期数字扫描（文本文件里是否残留旧口径）")
    print("=" * 76)
    # 检测 2026-12-04 之后仍可能残留的过期口径。
    # 注意：不检查 条件说明.html / 选股条件总表.md —— 两者第 14 节是「勘误表」，
    # 故意列出旧值用于对照，会被误判。
    stale = {
        "6,429": "旧 V3 信号总数（现 6,417）",
        "49,548": "旧 D1 信号总数（现 49,520）",
        "11,014": "旧每日精选条数（现 11,841）",
        "906 条": "旧 K7 条数（现 869）",
        "575 条": "旧 K6 条数（现 108）",
        "清仓 60.5%": "旧 V3 胜率（现 60.11%）",
        "+5% 止盈": "旧止盈线（现 +8%）",
        "+5%/−15%": "旧清仓口径",
        "强 3 / 弱 1": "旧市场分档（现 弱 0）",
        "每天 1~3 只": "旧下拉文案（现 强市最多 3 只）",
        "42.0%": "旧 4×ATR 无上限胜率（现 51.88%）",
        "净值 2.5%": "旧仓位规则",
    }
    targets = [
        os.path.join(DASH, "index.html"),
        os.path.join(BASE, "README.md"),
        os.path.join(BASE, "系统说明.md"),
        os.path.join(DASH, "说明.md"),
    ]
    hits = 0
    for p in targets:
        if not os.path.exists(p):
            print(f"  --   {os.path.basename(p)}（不存在）")
            continue
        s = io.open(p, encoding="utf-8").read()
        found = [f"{k}（{v}）" for k, v in stale.items() if k in s]
        if found:
            hits += len(found)
            print(f"  ❌ {os.path.basename(p)}: " + "；".join(found))
        else:
            print(f"  OK {os.path.basename(p)}")

    print("\n" + "=" * 76)
    print("三、口径一致性（调用 audit.py）")
    print("=" * 76)
    import subprocess
    subprocess.run([os.sys.executable, os.path.join(BASE, "scripts", "audit.py")])

    print("\n" + "=" * 76)
    print("四、结论")
    print("=" * 76)
    print(f"  文件依赖: {'全部新鲜' if ok else '有陈旧文件'}")
    print(f"  过期数字: {'无' if hits == 0 else f'{hits} 处'}")


if __name__ == "__main__":
    main()
