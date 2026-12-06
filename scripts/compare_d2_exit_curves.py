# -*- coding: utf-8 -*-
"""同一批 D2 信号、同一套资金规则，只换出场档，对比净值曲线（纯标准库）。

两档：
  TP8/SL-15 —— signals_d2.js 里的生产出场（ex / exd）
  TP5/SL-12 —— output/D2_MA60缠绕_高胜率_TP5SL12.csv（exit_ret / exit_day）

资金规则与 scripts/capital_plan.py 对 D2 的口径一致：
  本金 10 万、每笔 = 上一日净值 × 2.5%（= 1/40 槽位）、双边成本 0.3%（买卖各 0.15%）、
   cash 不足跳过、次日开盘入场（entry_date）、持仓期用 r1..r30 路径逐日盯市。

输出：
  output/D2_出场档净值对比.csv
  dashboard/data/capsim_d2_compare.js
"""
import csv
import io
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "dashboard", "data")
OUT = os.path.join(BASE, "output")
INIT = 100000.0
PCT = 0.025           # 每笔 = 净值 2.5%（40 槽位）
FEE = 0.003           # 双边 0.3%
STEP = 3              # 曲线降采样
BUY_FEE = FEE / 2.0
SELL_FEE = FEE / 2.0


def read_js(name):
    with io.open(os.path.join(DATA, name + ".js"), encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_calendar():
    with io.open(os.path.join(OUT, "benchmark_forward.csv"), encoding="utf-8-sig") as f:
        return sorted({r["date"] for r in csv.DictReader(f)
                       if r.get("horizon") == "1" and r.get("date")})


def to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def main():
    cal = load_calendar()
    pos = {d: i for i, d in enumerate(cal)}
    n = len(cal)

    # TP5 高胜率出场，按 (code, date) 索引
    tp5 = {}
    with io.open(os.path.join(OUT, "D2_MA60缠绕_高胜率_TP5SL12.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not r.get("exit_ret") or not r.get("exit_day"):
                continue
            tp5[(r["code"], r["date"])] = (to_float(r["exit_ret"]),
                                           int(to_float(r["exit_day"])))

    # 以 signals_d2.js 的信号集合为准，合并两档出场（只保留两档都齐全的同批信号）
    sigs = []
    for r in read_js("signals_d2"):
        key = (r.get("c"), r.get("d"))
        if key not in tp5:
            continue
        if r.get("ex") is None or r.get("exd") is None or r.get("en") is None:
            continue
        if r.get("e") not in pos:
            continue
        path = [to_float(r.get("r%d" % k), 0.0) for k in range(1, 31)]
        sigs.append({
            "ti": pos[r["e"]],
            "entry": to_float(r["en"]),
            "path": path,
            "tp8": (to_float(r["ex"]), int(to_float(r["exd"]))),
            "tp5": tp5[key],
        })
    print("同批信号：%d 条（两档出场齐全）" % len(sigs))

    def simulate(which):
        by_day = {}
        for s in sigs:
            by_day.setdefault(s["ti"], []).append(s)
        cash, last_eq = INIT, INIT
        opens = []
        eq = [0.0] * n
        used = [0.0] * n
        skipped = taken = 0
        fee_paid = 0.0
        for t in range(n):
            keep = []
            for o in opens:
                if o["xi"] <= t:
                    proceeds = o["shares"] * o["entry"] * (1 + o["xret"] / 100.0)
                    cash += proceeds * (1 - SELL_FEE)
                    fee_paid += proceeds * SELL_FEE
                else:
                    keep.append(o)
            opens = keep
            budget = max(1.0, last_eq * PCT)
            for s in by_day.get(t, []):
                if cash < budget * (1 + BUY_FEE):
                    skipped += 1
                    continue
                shares = int(budget // s["entry"])
                if shares <= 0:
                    skipped += 1
                    continue
                cost = shares * s["entry"]
                cash -= cost * (1 + BUY_FEE)
                fee_paid += cost * BUY_FEE
                xret, xday = s[which]
                xi = min(t + xday, n - 1)
                opens.append({"t0": t, "xi": xi, "shares": shares,
                              "entry": s["entry"], "xret": xret,
                              "path": s["path"], "cost": cost})
                taken += 1
            val = cst = 0.0
            for o in opens:
                k = min(t - o["t0"], 29)
                d = o["path"][k] if k >= 0 else 0.0
                val += o["shares"] * o["entry"] * (1 + d / 100.0)
                cst += o["cost"]
            eq[t] = cash + val
            used[t] = cst
            last_eq = eq[t]
        peak = eq[0]
        mdd = 0.0
        for v in eq:
            peak = max(peak, v)
            mdd = min(mdd, (v / peak - 1) * 100)
        years = n / 252.0
        return {
            "curve": eq,
            "笔数": taken, "跳过": skipped,
            "期末权益": eq[-1],
            "总收益率%": (eq[-1] / INIT - 1) * 100,
            "年化%": ((eq[-1] / INIT) ** (1 / years) - 1) * 100 if eq[-1] > 0 else -100,
            "最大回撤%": mdd,
            "累计成本": fee_paid,
            "平均占用率%": sum(used) / n / INIT * 100,
        }

    r8 = simulate("tp8")
    r5 = simulate("tp5")
    for tag, r in (("TP8/SL-15", r8), ("TP5/SL-12", r5)):
        print("%s: 期末 $%s | 总收益 %.1f%% | 年化 %.2f%% | 回撤 %.1f%% | 笔数 %d | 累计成本 $%s"
              % (tag, format(round(r["期末权益"]), ","), r["总收益率%"], r["年化%"],
                 r["最大回撤%"], r["笔数"], format(round(r["累计成本"]), ",")))

    dates = cal[::STEP]
    c8 = [round(v, 1) for v in r8["curve"][::STEP]]
    c5 = [round(v, 1) for v in r5["curve"][::STEP]]
    with io.open(os.path.join(OUT, "D2_出场档净值对比.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["日期", "TP8_SL15", "TP5_SL12"])
        w.writerows(zip(dates, c8, c5))

    payload = {
        "dates": dates,
        "tp8": c8, "tp5": c5,
        "metrics": {"TP8/SL-15": {k: v for k, v in r8.items() if k != "curve"},
                    "TP5/SL-12": {k: v for k, v in r5.items() if k != "curve"}},
        "init": INIT, "fee": FEE, "pct": PCT, "n_sig": len(sigs),
    }
    p = os.path.join(DATA, "capsim_d2_compare.js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__D2COMPARE=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("-> %s / %s" % (os.path.join(OUT, "D2_出场档净值对比.csv"), p))


if __name__ == "__main__":
    main()
