# -*- coding: utf-8 -*-
"""高胜率组合策略（combo）：每天从所有策略里按优先级选最多 N 只。

优先级（2026-12-05 用户指定，`--prio new`，默认）：
    D2 = D1  →  K6  →  V3  →  K7  →  每日精选  →  弱市反弹
同优先级内：score 降序，分数相同按价格（建仓价 en）降序。
旧口径（`--prio old`）：D2 → K6 → V3 → K7 → D1 → DAILY → REBOUND。

**出场规则一律沿用各来源策略自己的档位，组合不改任何止盈止损**，
这样它的胜率/均值才能和 7 个原生策略放在一起比。

用法：
  python scripts/build_combo_dashboard.py                 # 新优先级，每天 3 只（生产档）
  python scripts/build_combo_dashboard.py --top 5         # 每天 5 只（对照）
  python scripts/build_combo_dashboard.py --prio old      # 旧优先级（对照）
  python scripts/build_combo_dashboard.py --d2-tp5        # 旧 TP5/−12 试验档（仅供对照，不展示）
"""
import csv
import io
import json
import os
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "output")
FEE = 0.003  # 双边成本，只用于说明；净收益在前端按开关计算

USE_TP5 = "--d2-tp5" in sys.argv
D2_CSV = "D2_MA60缠绕_高胜率_TP5SL12.csv" if USE_TP5 else "D2_MA60缠绕_信号.csv"
OUT_JS = "signals_combo_tp5" if USE_TP5 else "signals_combo"

# 优先级档位：相同数字 = 同级，同级内按 score 降序、同分按价格降序
#   new（默认，用户指定）：D2 = D1 → K6 → V3 → K7 → 每日精选 → 弱市反弹
#   old（旧口径）        ：D2 → K6 → V3 → K7 → D1 → 每日精选 → 弱市反弹
#
# ⚠ 注意 new 的「D2 = D1」只是**名义同级**，实际效果等于 **D2 严格优先于 D1**：
#   D1 是纯规则型策略（run_d1_ma60.py 是 9 条硬条件 AND），signals_d1.js 的 s 恒为 0，
#   而 D2 的 score 是 23~88，同级内按分数降序 → D1 永远排在 D2 后面。
#   实测：线上 655 个含 D1 的交易日里，「当天 D2 全池 ≥3 只」的日子有 0 天，
#   即 D2 名额够用时 D1 一次都没进来过（D1 只占 6.9%）。
#   把上面写成 {"D2":0,"D1":1,"K6":2,...} 逐笔结果完全一致（15,400 条一条不差），
#   保留「同档」写法是为了将来给 D1 加 score 后能自动真混排；不加分时不要误读成同级。
TIERS = {
    "new": {"D2": 0, "D1": 0, "K6": 1, "V3": 2, "K7": 3, "DAILY": 4, "REBOUND": 5},
    "old": {"D2": 0, "K6": 1, "V3": 2, "K7": 3, "D1": 4, "DAILY": 5, "REBOUND": 6},
}
PRIO_MODE = "old" if "--prio" in sys.argv and sys.argv[sys.argv.index("--prio") + 1] == "old" else "new"
TIER = TIERS[PRIO_MODE]
PRIO = ["D2", "D1", "K6", "V3", "K7", "DAILY", "REBOUND"] if PRIO_MODE == "new" \
       else ["D2", "K6", "V3", "K7", "D1", "DAILY", "REBOUND"]
TOP_N = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 3


def read_js(name):
    p = os.path.join(DATA, name + ".js")
    with io.open(p, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def norm(r, st):
    """统一成看板信号结构；净收益留给前端按成本开关算。"""
    s = r.get("s")
    d = {
        "c": r.get("c", ""), "n": r.get("n", ""), "b": r.get("b", ""),
        "d": r.get("d", ""), "e": r.get("e", ""),
        "cl": r.get("cl"), "en": r.get("en"),
        "ex": r.get("ex"), "exd": r.get("exd"), "exw": r.get("exw"),
        "exdt": r.get("exdt"), "tpp": r.get("tpp"), "slp": r.get("slp"),
        "tpx": r.get("tpx"), "slx": r.get("slx"),
        "rn": r.get("rn"), "hd": r.get("hd"),
        "s": None if s is None else float(s),
        "p": r.get("p", ""), "pa": r.get("pa", ""),
        "pc": r.get("pc"), "vr": r.get("vr"), "at": r.get("at"),
        "ad": r.get("ad"), "dm": r.get("dm"), "g6": r.get("g6"),
        "tp": r.get("tp", ""), "stg": st, "src": st,
    }
    # r0~r30 路径：各源策略均已由 enrich_signals.py 补齐 31 列，直接透传
    for h in range(31):
        k = "r" + str(h)
        if k in r:
            d[k] = r[k]
    return d


def main():
    pools = defaultdict(list)

    # D2 的 0~30 日持仓路径从 signals_d2.js 按 (code, date) 合并：
    # 高胜率 CSV 只有 exit_ret、没有路径；且 CSV 的 entry 是「复权开盘价」，
    # 不能拿去和未复权 bars 混算（会重复复权，拆过股的票 r1 虚高到 +60%）。
    d2_paths = {}
    # 公司名同样从 signals_d2.js 补：D2 的 CSV 只有 code，没有 name，
    # 以前这里写死 "n": ""，导致组合表里 9 成行的「名称」列是空的。
    d2_names = {}
    name_by_code = {}
    if os.path.exists(os.path.join(DATA, "signals_d2.js")):
        for _r in read_js("signals_d2"):
            _c, _d, _n = str(_r.get("c")), str(_r.get("d")), (_r.get("n") or "").strip()
            d2_paths[(_c, _d)] = {
                "r%d" % h: _r["r%d" % h] for h in range(31)
                if _r.get("r%d" % h) is not None
            }
            if _n:
                d2_names[(_c, _d)] = _n
                name_by_code.setdefault(_c, _n)

    # D2 出场档（生产 +8%/−15% 或试验 +5%/−12%，CSV → 看板结构）
    p = os.path.join(OUT, D2_CSV)
    with io.open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            row = {
                "c": r["code"], "n": d2_names.get((r["code"], r["date"]), "") or name_by_code.get(r["code"], ""),
                "b": "", "d": r["date"], "e": r["entry_date"],
                "cl": round(float(r["close"]), 2), "en": round(float(r["entry"]), 3),
                "ex": round(float(r["exit_ret"]), 2),
                "exd": int(float(r["exit_day"])) if r.get("exit_day") else None,
                "exw": r.get("exit_way", ""),
                "tpp": float(r["tp_pct"]), "slp": float(r["sl_pct"]),
                "tpx": round(float(r["tp"]), 3), "slx": round(float(r["sl"]), 3),
                "s": float(r["score"] or 0),
                "p": "D2缠绕", "pa": "D2缠绕", "tp": "D2缠绕",
            }
            row.update(d2_paths.get((r["code"], r["date"]), {}))
            pools["D2"].append(row)

    # V3 拆出 K7
    v3 = read_js("signals")
    for r in v3:
        st = "K7" if "突破回踩" in str(r.get("p", "")) else "V3"
        pools[st].append(r)
    for st, f in [("K6", "signals_k6"), ("D1", "signals_d1"),
                  ("DAILY", "signals_daily"), ("REBOUND", "signals_rebound")]:
        pools[st].extend(read_js(f))

    # 兜底：任何来源缺名字时，按代码用 D2 里的名字补（看板「名称」列不能空着）
    for _st, _rows in pools.items():
        for _r in _rows:
            if not str(_r.get("n") or "").strip():
                _r["n"] = name_by_code.get(str(_r.get("c")), "")

    # 交易日历（benchmark 全量）
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal = {r["date"] for r in csv.DictReader(f) if r.get("date")}

    byday = defaultdict(list)
    for st in PRIO:
        for r in pools[st]:
            if r.get("d") in cal and r.get("ex") is not None:
                byday[r["d"]].append((TIER[st], -(float(r.get("s") or 0)),
                                      -(float(r.get("en") or 0)), st, r))

    rows = []
    for d in sorted(byday):
        # 档位 → 分数降序 → 价格降序
        for _, _, _, st, r in sorted(byday[d], key=lambda x: (x[0], x[1], x[2]))[:TOP_N]:
            rows.append(norm(r, st))

    p = os.path.join(DATA, OUT_JS + ".js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_COMBO=")
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 统计
    net = [r["ex"] - FEE * 100 for r in rows if r.get("ex") is not None]
    win = sum(1 for v in net if v > 0)
    print(f"组合[{D2_CSV}] 优先级={PRIO_MODE} 每天≤{TOP_N} 只：{len(rows)} 条 / {len(byday)} 天 "
          f"/ {len(byday)/len(cal)*100:.1f}% 日历覆盖")
    print(f"净胜率 {win/len(net)*100:.2f}% / 净均值 {sum(net)/len(net):+.4f}%（双边 {FEE*100:.1f}%）")
    print(f"已写入 {p}")


if __name__ == "__main__":
    main()
