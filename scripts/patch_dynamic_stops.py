# -*- coding: utf-8 -*-
"""给 V3/K7/K6/D1 四条缺止盈止损价的信号补上价格。

只补 tpx/slx/tpp/slp 四个字段，其余原样保留。
价格口径：原始价（与 en / 看板原有 D2 数据一致），K 线图会画出来。

规则：用各策略的现行出场规则（base）——回测证明现行 +8%/−15% 优于
所有 MA/斐波/ATR 动态规则（见 动态止盈止损回测报告_20261205.html）。

可切换：--rule fibcap 用动态规则（仅供实验，不建议生产）。
"""
import io
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import backtest_dynamic_exits as B
from dynamic_exit_rules import dyn_levels

TARGETS = [
    ("signals.js", "__SIGNALS", "v3", {"v3", "k7"}),
    ("signals_k6.js", "__SIGNALS_K6", "k6", {"k6"}),
    ("signals_d1.js", "__SIGNALS_D1", "d1", {"d1"}),
]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", default="base", help="base（现行，推荐）/ fibcap（动态实验）")
    args = ap.parse_args()
    rule = args.rule

    # 一次加载所有需要的行情
    allsig = []
    for fn, var, _, _ in TARGETS:
        s = io.open(os.path.join(DATA, fn), encoding="utf-8").read()
        allsig += json.loads(s[s.index("=") + 1:s.rindex(";")])
    cache, _ = B.need_bars(allsig)

    for fn, var, stg, kinds in TARGETS:
        p = os.path.join(DATA, fn)
        s = io.open(p, encoding="utf-8").read()
        arr = json.loads(s[s.index("=") + 1:s.rindex(";")])
        patched = 0
        for r in arr:
            # 判定具体策略：signals.js 里按 p 字段拆 v3/k7
            k = stg
            if fn == "signals.js":
                k = "k7" if "突破回踩" in (r.get("p") or "") else "v3"
            if k not in kinds:
                continue
            if r.get("tpx") is not None and r.get("slx") is not None:
                continue
            b = cache.get(r["c"])
            if not b:
                continue
            ic = B.indicators(b, r["d"], r["e"])
            if not ic:
                continue
            ctx, si, ei = ic
            if k in ("k7", "k6"):
                ctx["stop_struct"] = min(x[3] for x in b[max(0, si - 19):si + 1])
            c0 = B.base_ctx(ctx, k)
            sl, tp, _, _ = dyn_levels(c0, rule)
            if sl is None or tp is None:
                continue
            # 关键：dyn_levels 用复权价，但看板 en/原 tpx/slx 都是原始价口径。
            # 因子 = 入场日原始开盘 en / 复权开盘 ctx['entry']（同一天，最准）。
            en_raw = float(r.get("en") or 0)
            fct = (en_raw / ctx["entry"]) if (en_raw > 0 and ctx["entry"] > 0) else 1.0
            tp_raw = tp * fct
            sl_raw = sl * fct
            # 结构止损位（如 K7 箱底）偶尔高于入场价，不能写入否则价格倒挂
            if not (sl_raw < en_raw < tp_raw):
                continue
            r["tpx"] = round(tp_raw, 4)
            r["slx"] = round(sl_raw, 4)
            r["tpp"] = round((tp / ctx["entry"] - 1) * 100, 2)
            r["slp"] = round((sl / ctx["entry"] - 1) * 100, 2)
            patched += 1
        out = "window." + var + "=" + json.dumps(arr, ensure_ascii=False, separators=(",", ":")) + ";"
        io.open(p, "w", encoding="utf-8").write(out)
        print("%s: 补了 %d/%d 条" % (fn, patched, len(arr)))


if __name__ == "__main__":
    main()
