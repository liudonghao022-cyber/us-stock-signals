# -*- coding: utf-8 -*-
"""看板数据守卫：确保 signals*.js 有 r0~r30 与止盈止损价。

build_dashboard.py / build_d1_dashboard.py 会重写信号 js，冲掉
enrich_signals.py 和 patch_dynamic_stops.py 补的字段。手动单跑这两步时会漏，
所以末尾调用本模块的 ensure()：缺字段就自动补跑并二次校验。

单独运行：python scripts/_ensure_enriched.py
"""
import io
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")

FILES = [
    ("signals.js", "window.__SIGNALS="),
    ("signals_k6.js", "window.__SIGNALS_K6="),
    ("signals_d1.js", "window.__SIGNALS_D1="),
    ("signals_combo.js", "window.__SIGNALS_COMBO="),
]
# 正常的尾部未成熟信号占 0.2%~1%，不能一有缺失就重跑；这里按「大面积缺失」判定。
MAX_R30_MISS = 0.05
MAX_STOP_MISS = 0.50


def _load(fn, key):
    p = os.path.join(DATA, fn)
    if not os.path.exists(p):
        return None
    s = io.open(p, encoding="utf-8").read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def check():
    """返回 {文件: (n, 缺r30数, 缺止盈止损数)}。"""
    out = {}
    for fn, key in FILES:
        arr = _load(fn, key)
        if not arr:
            continue
        n = len(arr)
        mr = sum(1 for r in arr if r.get("r30") is None)
        mt = sum(1 for r in arr if r.get("tpx") is None or r.get("slx") is None)
        out[fn] = (n, mr, mt)
    return out


def _bad(stats):
    bad = []
    for fn, (n, mr, mt) in stats.items():
        if mr / n > MAX_R30_MISS or mt / n > MAX_STOP_MISS:
            bad.append(fn)
    return bad


def ensure():
    stats = check()
    bad = _bad(stats)
    for fn, (n, mr, mt) in stats.items():
        print(f"  {fn}: {n} 条，缺 r30 {mr}，缺止盈止损 {mt}")
    if not bad:
        print("守卫：看板数据齐全")
        return True

    print(f"守卫：{', '.join(bad)} 缺字段，自动补跑 enrich_signals / patch_dynamic_stops")
    for script in ("scripts/enrich_signals.py", "scripts/patch_dynamic_stops.py"):
        p = os.path.join(BASE, script)
        r = subprocess.run([sys.executable, p], cwd=BASE)
        if r.returncode != 0:
            raise RuntimeError(f"守卫补跑失败：{script}（退出码 {r.returncode}）")

    stats2 = check()
    bad2 = _bad(stats2)
    if bad2:
        raise RuntimeError(f"守卫二次校验仍缺字段：{', '.join(bad2)}")
    print("守卫：补数完成，二次校验通过")
    return True


if __name__ == "__main__":
    ok = ensure()
    print("齐全" if ok else "不齐全")
    sys.exit(0 if ok else 1)
