# -*- coding: utf-8 -*-
"""市场 MA200 闸门「开 / 关」效果对比。

2026-12-05 用户取消闸门（PROFILE_V3.use_market_ma=False）。本脚本用**同一批信号**
按日期切两套口径，保证唯一变量是闸门：

- 旧（闸门开）：信号日当天 等权 AND SPY 同时 > MA200 才保留
- 新（闸门关）：全量保留

覆盖 V3 / K7 / K6 / 每日精选；组合只做来源结构对比（D2 占九成，几乎不受影响）。
口径：清仓净 = ex - 0.3（双边成本），与看板一致。
"""
import io
import json
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

FEE = 0.3
GAP_A, GAP_B = "2026-09-28", "2026-12-02"     # 等权跌破 MA200 后的封禁区间
DD = None


def load_js(fn, key):
    p = os.path.join(DD, fn)
    if not os.path.exists(p):
        return []
    s = io.open(p, encoding="utf-8").read()
    return json.loads(s[len(key):].rstrip(";"))


def gate_map(d):
    ew = pd.read_csv(os.path.join(d.output, "市场状态.csv"), dtype={"date": str})
    spy = pd.read_csv(os.path.join(d.output, "市场状态_spy.csv"), dtype={"date": str})
    a = dict(zip(ew["date"], ew["ok"].astype(bool)))
    b = dict(zip(spy["date"], spy["ok"].astype(bool)))
    return {k: bool(v and b.get(k, False)) for k, v in a.items()}


def net_ex(r):
    """清仓净收益（%）；持有中 / 无出场返回 None。"""
    x = r.get("ex")
    if x is None:
        return None
    try:
        return float(x) - FEE
    except (TypeError, ValueError):
        return None


def stats(rows):
    v = [net_ex(r) for r in rows]
    v = [x for x in v if x is not None]
    if not v:
        return {"n": 0, "win": None, "mean": None, "med": None, "days": None}
    s = pd.Series(v)
    hd = [r.get("exd") for r in rows if r.get("exd") is not None]
    return {"n": len(v), "win": round((s > 0).mean() * 100, 2),
            "mean": round(s.mean(), 3), "med": round(s.median(), 3),
            "days": round(pd.Series(hd).mean(), 1) if hd else None}


def yearly(rows, gm):
    out = {}
    for r in rows:
        y = str(r["d"])[:4]
        out.setdefault(y, {"all": [], "gate": []})
        out[y]["all"].append(r)
        if gm.get(str(r["d"]), False):
            out[y]["gate"].append(r)
    return out


def line(name, old, new):
    def f(s):
        if not s["n"]:
            return "—"
        return f'{s["n"]:>6}  {s["win"]:>5.2f}%  {s["mean"]:>+7.3f}%'
    print(f"{name:<6} 旧 {f(old)}   →   新 {f(new)}   "
          f'Δ条数 {new["n"] - old["n"]:+d}')


def main():
    global DD
    d = mdirs("美股", create=True)
    DD = os.path.join(d.base, "dashboard", "data")
    gm = gate_map(d)

    v3all = load_js("signals.js", "window.__SIGNALS=")
    v3 = [r for r in v3all if "突破回踩" not in str(r.get("p", ""))]
    k7 = [r for r in v3all if "突破回踩" in str(r.get("p", ""))]
    k6 = load_js("signals_k6.js", "window.__SIGNALS_K6=")
    dl = load_js("signals_daily.js", "window.__SIGNALS_DAILY=")
    cb = load_js("signals_combo.js", "window.__SIGNALS_COMBO=")

    print("== 口径：清仓净（扣 0.3% 双边）；旧=闸门开（等权 AND SPY），新=闸门关 ==\n")
    print("策略      旧： 条数   净胜率    净均值       新： 条数   净胜率    净均值")
    sets = {"V3": v3, "K7": k7, "K6": k6, "每日精选": dl}
    recs, adds, gaps = [], [], []
    for name, rows in sets.items():
        old_rows = [r for r in rows if gm.get(str(r["d"]), False)]
        new_add = [r for r in rows if not gm.get(str(r["d"]), False)]
        so, sn, sa = stats(old_rows), stats(rows), stats(new_add)
        line(name, so, sn)
        recs.append({"name": name,
                     "old": {"n": so["n"], "win": so["win"], "mean": so["mean"]},
                     "new": {"n": sn["n"], "win": sn["win"], "mean": sn["mean"]},
                     "add": {"n": sa["n"], "win": sa["win"], "mean": sa["mean"], "hold": sa["days"]}})
        adds.append({"name": name, "n": sa["n"], "win": sa["win"], "mean": sa["mean"],
                     "hold": sa["days"]})
        seg = [r for r in rows if GAP_A <= str(r["d"]) <= GAP_B]
        sg = stats(seg)
        gaps.append({"name": name, "n": sg["n"], "days": len({r["d"] for r in seg}),
                     "win": sg["win"], "mean": sg["mean"]})
    print()

    # 被挡信号（新增部分）单独看
    print("== 新增（被闸门挡掉的）这批信号本身成绩 ==")
    for a in adds:
        if a["n"]:
            print(f'{a["name"]:<6} {a["n"]:>6} 条  净胜率 {a["win"]:>5.2f}%  '
                  f'净均值 {a["mean"]:>+7.3f}%  均持仓 {a["hold"]} 日')
    print()

    # 断档期
    print(f"== 断档期 {GAP_A} ~ {GAP_B}（此前 V3/K7/K6/精选全空）==")
    for x in gaps:
        tail = (f'{x["n"]:>4} 条 / {x["days"]:>3} 天 / 净胜率 {x["win"]}% / 均值 {x["mean"]:+}%'
                if x["n"] else "0 条")
        print(f'{x["name"]:<6} {tail}')
    print()

    # 逐年（V3 为主，看 2022 这类整年空仓年份）
    print("== V3 逐年（条数 / 净胜率）：旧 → 新 ==")
    yv = yearly(v3, gm)
    for y in sorted(yv):
        so, sn = stats(yv[y]["gate"]), stats(yv[y]["all"])
        f = lambda s: "   0 条" if not s["n"] else f'{s["n"]:>5} / {s["win"]:>5.2f}%'
        print(f"{y}  {f(so):>16}  →  {f(sn)}")
    print()

    # 组合来源结构
    print("== COMBO 来源结构（新口径）==")
    cnt = {}
    for r in cb:
        cnt[r.get("stg", "?")] = cnt.get(r.get("stg", "?"), 0) + 1
    tot = sum(cnt.values())
    for k, v in sorted(cnt.items(), key=lambda x: -x[1]):
        print(f"{k:<8} {v:>6} 条  {v / tot * 100:>5.2f}%")
    sc = stats(cb)
    print(f"组合合计 {sc['n']} 条  净胜率 {sc['win']}%  净均值 {sc['mean']:+}%")

    # 落盘
    out = pd.DataFrame([{"策略": r["name"], "旧条数": r["old"]["n"], "旧胜率": r["old"]["win"],
                         "旧均值": r["old"]["mean"], "新条数": r["new"]["n"],
                         "新胜率": r["new"]["win"], "新均值": r["new"]["mean"],
                         "新增条数": r["add"]["n"], "新增胜率": r["add"]["win"],
                         "新增均值": r["add"]["mean"]} for r in recs])
    out.to_csv(os.path.join(d.output, "闸门开关对比.csv"), index=False, encoding="utf-8-sig")

    payload = {"rows": recs, "gaps": gaps,
               "gap": {"a": GAP_A, "b": GAP_B},
               "year_v3": [{"y": y, "old": stats(yv[y]["gate"]), "new": stats(yv[y]["all"]),
                            "add": len(yv[y]["all"]) - len(yv[y]["gate"])} for y in sorted(yv)],
               "combo": {"n": sc["n"], "win": sc["win"], "mean": sc["mean"],
                         "src": cnt}}
    with io.open(os.path.join(DD, "gatecmp.js"), "w", encoding="utf-8") as f:
        f.write("window.__GATECMP=" + json.dumps(payload, ensure_ascii=False) + ";")
    print("\n-> output/闸门开关对比.csv")
    print("-> dashboard/data/gatecmp.js")


if __name__ == "__main__":
    main()
