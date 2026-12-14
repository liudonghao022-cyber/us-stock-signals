# -*- coding: utf-8 -*-
"""高胜率组合策略（combo）：每天从所有策略里按优先级选最多 N 只。

优先级（2026-12-14 起：用户要求只用固定规则，已从 R8 剔除机器学习的每日精选 DAILY）：
    强市(SPY>MA200): D2 → 扫荡SWEEP → K6 → V3 → K7 → D1(垫底)
    弱市(SPY<MA200): 弱市反弹 → D2 → K6 → V3 → D1(垫底)
市场状态读 output/市场状态_spy.csv 的 ok 列；弱市不停手，只换源。
同优先级内：score 降序，分数相同按价格（建仓价 en）降序。
旧口径（`--prio old`）：D2 → K6 → V3 → K7 → D1 → DAILY → REBOUND（固定，不分状态，仅对照）。

**出场规则一律沿用各来源策略自己的档位，组合不改任何止盈止损**，
这样它的胜率/均值才能和 7 个原生策略放在一起比。

用法：
  python scripts/build_combo_dashboard.py                 # R8 状态路由，每天 3 只（生产档）
  python scripts/build_combo_dashboard.py --top 5         # 每天 5 只（对照）
  python scripts/build_combo_dashboard.py --prio old      # 旧固定优先级（对照）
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

USE_OLD = "--prio" in sys.argv and sys.argv[sys.argv.index("--prio") + 1] == "old"

# R8 状态路由优先级（2026-12-14 定稿：剔除 ML 的每日精选 DAILY，D1 垫底）
#   强市 D2 → 扫荡 → K6 → V3 → K7 → D1
#   弱市 反弹 → D2 → K6 → V3 → D1（无扫荡/K7/DAILY）
#   注：DAILY 为逻辑回归 ML 打分，用户要求组合只用固定规则策略，故整条剔除。
PRIO_R8 = {
    "strong": {"D2": 0, "SWEEP": 1, "K6": 2, "V3": 3, "K7": 4, "D1": 5},
    "weak": {"REBOUND": 0, "D2": 1, "K6": 2, "V3": 3, "D1": 4},
}
# 旧固定优先级（仅 --prio old 对照用）
TIER_OLD = {"D2": 0, "K6": 1, "V3": 2, "K7": 3, "D1": 4, "DAILY": 5, "REBOUND": 6}
PRIO_OLD = ["D2", "K6", "V3", "K7", "D1", "DAILY", "REBOUND"]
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
    # 公司名同样从 signals_d2.js 补：D2 的 CSV 只有 code，没有 name。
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

    # 扫荡 SWEEP（R8 强市第 2 位替补，CSV 源，与 R8 独立包同口径）
    with io.open(os.path.join(OUT, "流动性扫荡_信号.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret"):
                continue
            pools["SWEEP"].append(dict(
                c=r["code"], n=r.get("name", ""), b="",
                d=r["date"], e="", en=float(r["entry"]), ex=float(r["exit_ret"]),
                exd=int(float(r.get("exit_day") or 30)), exw=r.get("exit_way", ""),
                s=float(r.get("score") or 0),
                p="SMC扫荡", pa="SMC扫荡", tp="SMC扫荡"))

    # 兜底：任何来源缺名字时，按代码用 D2 里的名字补（看板「名称」列不能空着）
    for _st, _rows in pools.items():
        for _r in _rows:
            if not str(_r.get("n") or "").strip():
                _r["n"] = name_by_code.get(str(_r.get("c")), "")

    # 交易日历（benchmark 全量）
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        cal_set = {r["date"] for r in csv.DictReader(f) if r.get("date")}
    cal = sorted(cal_set)

    # 市场状态：SPY>MA200 → 强市；否则弱市（读 R8 同一份状态表）
    import pandas as pd
    spy = pd.read_csv(os.path.join(OUT, "市场状态_spy.csv"), dtype={"date": str})
    mkt_ok = dict(zip(spy["date"], spy["ok"].astype(bool)))

    # 按源+日期建索引
    idx = defaultdict(lambda: defaultdict(list))
    for st, rows in pools.items():
        for r in rows:
            if r.get("ex") is not None and r.get("en") and r.get("d") in cal_set:
                idx[st][r["d"]].append(r)

    rows = []
    strong_days = 0
    if USE_OLD:
        # 旧固定优先级（对照）
        for d in cal:
            cand = []
            for st in PRIO_OLD:
                for r in idx[st].get(d, ()):
                    cand.append((TIER_OLD[st], -(float(r.get("s") or 0)),
                                 -(float(r.get("en") or 0)), st, r))
            cand.sort(key=lambda x: (x[0], x[1], x[2]))
            for _, _, _, st, r in cand[:TOP_N]:
                rows.append(norm(r, st))
    else:
        # R8 状态路由：弱市不停手，只换优先级表
        for d in cal:
            is_strong = mkt_ok.get(d, False)
            strong_days += 1 if is_strong else 0
            t = PRIO_R8["strong"] if is_strong else PRIO_R8["weak"]
            cand = []
            for st, dmap in idx.items():
                tier = t.get(st)
                if tier is None:
                    continue
                for r in dmap.get(d, ()):
                    cand.append((tier, -(float(r.get("s") or 0)),
                                 -(float(r.get("en") or 0)), st, r))
            cand.sort(key=lambda x: (x[0], x[1], x[2]))
            for _, _, _, st, r in cand[:TOP_N]:
                rows.append(norm(r, st))

    p = os.path.join(DATA, OUT_JS + ".js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__SIGNALS_COMBO=")
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")

    # 统计
    net = [r["ex"] - FEE * 100 for r in rows if r.get("ex") is not None]
    win = sum(1 for v in net if v > 0)
    n_days = sum(1 for d in cal if any(idx[st].get(d) for st in idx))
    prio_name = "old固定" if USE_OLD else "R8状态路由"
    print(f"组合[{D2_CSV}] 优先级={prio_name} 每天≤{TOP_N} 只：{len(rows)} 条 / {n_days} 天 "
          f"/ {n_days/len(cal)*100:.1f}% 日历覆盖")
    print(f"净胜率 {win/len(net)*100:.2f}% / 净均值 {sum(net)/len(net):+.4f}%（双边 {FEE*100:.1f}%）")
    if not USE_OLD:
        print(f"市场状态：强市 {strong_days} 天 / 弱市 {len(cal)-strong_days} 天")
    print(f"已写入 {p}")


if __name__ == "__main__":
    main()
