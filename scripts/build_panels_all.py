# -*- coding: utf-8 -*-
"""底部「资金占用」面板（月度明细）+「收益率分布」面板，覆盖全部 8 个策略口径。

为什么重写（2026-12-05）：
    旧口径是「每笔固定 $10,000、不限资金」，月度收益率 = 当月盈亏 ÷ 月均在持本金。
    它有两个硬伤，会跟「资金模拟」对不上、还会给出不可能的收益：
      1. 盈亏按**平仓月**归属，占用按**日**归属 —— 一笔跨月持仓在平仓月里可能「零占用拿全额利润」，
         分母接近 0，收益率爆炸：K6 折年 238%、弱市反弹 115%，纯属假数。
      2. 复利假设不成立：本金涨了但每笔仍是固定 1 万，占用的钱不随净值涨。
    新口径：给策略**备足它需要的本金**（＝历史峰值占用），每笔固定 $10,000、按日盯市，
    月度收益率 = 月末权益 / 上月末权益 − 1，年化 = (期末/本金)^(1/年)−1，与「资金模拟」同一套撮合函数
    （capital_sim.simulate2），只是把「每笔 = 净值 × 1/槽位」换成「每笔固定 $10,000」。

两套面板的分工：
    资金模拟（capsim.js）  = 10 万本金、按净值比例下单、有槽位上限、可扣成本 → 账户真实收益
    资金占用（capital_*.js）= 备足峰值本金、每笔固定 1 万、不扣成本 → 同样的信号，只看仓位怎么铺、每月赚多少钱

用法: python scripts\\build_panels_all.py
"""
import io
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

spec = importlib.util.spec_from_file_location("cs", os.path.join(BASE, "scripts", "capital_sim.py"))
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

spec2 = importlib.util.spec_from_file_location("cp", os.path.join(BASE, "scripts", "capital_plan.py"))
cp = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(cp)

from lib.paths import mdirs  # noqa: E402

OUT = os.path.join(BASE, "output")
DD = os.path.join(BASE, "dashboard", "data")
BARS = os.path.join(DD, "bars")
UNIT = 10000.0
XMIN, XMAX, NBIN = -20.0, 20.0, 160

# 策略名 → capital 文件名 / window 全局名
STRATS = [
    ("V3", "capital", "__CAPITAL"),
    ("K7", "capital_k7", "__CAPITAL_K7"),
    ("K6", "capital_k6", "__CAPITAL_K6"),
    ("D2", "capital_d2", "__CAPITAL_D2"),
    ("COMBO", "capital_combo", "__CAPITAL_COMBO"),
    ("D1", "capital_d1", "__CAPITAL_D1"),
    ("DAILY", "capital_daily", "__CAPITAL_DAILY"),
    ("REBOUND", "capital_rebound", "__CAPITAL_REBOUND"),
]
DIST_ONLY = {  # 只补分布的面板（不在这份脚本里重算月度）
    "K7": ("signals", "K7", "__DIST_K7"),
    "K6": ("signals_k6", "K6", "__DIST_K6"),
    "D2": ("signals_d2", "D2", "__DIST_D2"),
    "COMBO": ("signals_combo", "COMBO", "__DIST_COMBO"),
}


def read_js(path):
    with io.open(path, encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def load_df(d, name):
    if name == "D1":
        return cp.load_d1(d)
    if name == "DAILY":
        return cp.load_daily(d)
    if name == "REBOUND":
        return cp.load_rebound(d)
    if name == "D2":
        return cp.load_d2(d)
    if name == "COMBO":
        return cp.load_combo(d)
    return cs.load_strategy(d, name)


def equity_monthly(df, cal):
    """备足峰值本金 + 每笔 $10,000 → 账户权益按日盯市 → 月度明细。"""
    # 第一遍：本金给足（10 亿），拿到「这条策略在每笔 1 万时到底需要多少钱」
    _, _, used0 = cs.simulate2(df, cal, 1e9, UNIT, 0.0, 0.0)
    need = float(np.max(used0))
    need = max(need, UNIT)
    # 第二遍：本金 = 峰值占用，撮合与资金模拟完全同一个函数
    m, eq, used = cs.simulate2(df, cal, need, UNIT, 0.0, 0.0)

    idx = {x: i for i, x in enumerate(cal)}
    exit_amt = {}      # 月份 → 平仓笔数
    new_amt = {}       # 月份 → 新开仓金额
    for r in df.itertuples():
        i0 = idx.get(r.entry_date)
        if i0 is None:
            continue
        new_amt[cal[i0][:7]] = new_amt.get(cal[i0][:7], 0.0) + UNIT
        i1 = min(i0 + int(r.exit_day), len(cal) - 1)
        exit_amt[cal[i1][:7]] = exit_amt.get(cal[i1][:7], 0) + 1

    dfd = pd.DataFrame({"date": cal, "eq": eq, "used": used})
    dfd["ym"] = dfd["date"].str[:7]

    months = []
    prev_eq = need
    for ym, g in dfd.groupby("ym"):
        end = float(g["eq"].iloc[-1])
        pnl = end - prev_eq
        ret = (end / prev_eq - 1) * 100 if prev_eq > 0 else None
        avg_used = float(g["used"].mean())
        months.append({
            "月份": ym,
            "交易日数": int(len(g)),
            "平均在持仓位数": round(avg_used / UNIT, 1),
            "最大在持仓位数": int(round(float(g["used"].max()) / UNIT)),
            "月均在持本金_1股": round(avg_used, 0),
            "月内峰值占用_1股": round(float(g["used"].max()), 0),
            "当月新开仓额_1股": round(float(new_amt.get(ym, 0.0)), 0),
            "当月平仓笔数": int(exit_amt.get(ym, 0)),
            "当月盈亏_1股": round(float(pnl), 2),
            "月度收益率%": None if ret is None else round(float(ret), 2),
        })
        prev_eq = end

    rets = [x["月度收益率%"] for x in months if x["月度收益率%"] is not None]
    years = len(cal) / 252.0
    overall = {
        "n": int(m["笔数"]), "days": len(cal), "months": len(rets), "all_months": len(months),
        "sizing": f"每笔固定 ${UNIT:,.0f}（备足峰值本金 ${need:,.0f}）", "unit": UNIT,
        "avg_month_capital_1": round(float(np.mean([x["月均在持本金_1股"] for x in months])), 0),
        "avg_month_new_1": round(float(np.mean([x["当月新开仓额_1股"] for x in months])), 0),
        "avg_positions": round(float(np.mean([x["平均在持仓位数"] for x in months])), 1),
        "peak_capital_1": round(need, 0),
        "peak_date": cal[int(np.argmax(used))],
        "total_pnl_1": round(float(eq[-1] - need), 0),
        "avg_month_pnl_1": round(float((eq[-1] - need) / max(1, len(rets))), 2),
        "avg_month_ret": round(float(np.mean(rets)), 2) if rets else 0.0,
        "simple_annual": round(float(np.mean(rets)) * 12, 2) if rets else 0.0,
        "median_month_ret": round(float(np.median(rets)), 2) if rets else 0.0,
        "win_months": int(sum(1 for v in rets if v > 0)), "valid_months": len(rets),
        "best_month_ret": round(float(max(rets)), 2) if rets else 0.0,
        "worst_month_ret": round(float(min(rets)), 2) if rets else 0.0,
        "annual_ret": round(float(m["年化%"]), 2),          # 与账户口径同公式：(期末/本金)^(1/年)−1
        "annual_irr": round(float(m["年化%"]), 2),
        "max_dd": round(float(m["最大回撤%"]), 2),
        "years": round(years, 2),
    }
    return months, overall


def load_signals(js, tag):
    rs = read_js(os.path.join(DD, js + ".js"))
    if tag == "K7":
        rs = [r for r in rs if "突破回踩" in str(r.get("p", ""))]
    out = []
    for r in rs:
        if not r.get("e") or r.get("ex") is None or r.get("exd") is None:
            continue
        out.append({"c": r.get("c"), "e": r["e"], "ex": float(r["ex"]),
                    "exd": int(r["exd"]), "en": r.get("en")})
    return out


def bars_cache():
    cache = {}
    for fn in os.listdir(BARS):
        if not fn.endswith(".js"):
            continue
        code = fn[:-3]
        try:
            cache[code] = read_js(os.path.join(BARS, fn))["bars"]
        except Exception:
            continue
    return cache


def pack(v):
    v = np.asarray([x for x in v if x is not None and np.isfinite(x)], dtype=float)
    edges = np.linspace(XMIN, XMAX, NBIN + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    hist = np.histogram(np.clip(v, XMIN, XMAX), edges)[0]
    mu, sd = float(v.mean()), float(v.std())
    bw = (XMAX - XMIN) / NBIN
    pdf = np.exp(-0.5 * ((centers - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
    return {"hist": hist.tolist(), "mu": round(mu, 2), "median": round(float(np.median(v)), 2),
            "sd": round(sd, 2), "norm": [round(float(x) * len(v) * bw, 4) for x in pdf]}


def main():
    d = mdirs("美股", create=True)
    cal = cs.load_calendar(d)

    for name, fname, gname in STRATS:
        df = load_df(d, name)
        months, overall = equity_monthly(df, cal)
        p = os.path.join(DD, fname + ".js")
        old = {}
        if os.path.exists(p):
            try:
                old = read_js(p)
            except Exception:
                old = {}
        # 保留旧文件里的附加字段（V3 的 regime / real_* 等），新口径字段覆盖旧的
        merged_overall = dict(old.get("overall") or {})
        merged_overall.update(overall)
        with io.open(p, "w", encoding="utf-8") as f:
            f.write(f"window.{gname}=")
            json.dump({"months": months, "overall": merged_overall}, f,
                      ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print(f"{name:8} 备本金 ${overall['peak_capital_1']:,.0f} / {overall['n']} 笔 / "
              f"月均 {overall['avg_month_ret']:+.2f}% / 月均盈亏 ${overall['avg_month_pnl_1']:,.0f} / "
              f"年化 {overall['annual_ret']:+.2f}%", flush=True)

    cache = None
    for tag, (js, mode, gname) in DIST_ONLY.items():
        sig = load_signals(js, mode)
        cache = cache or bars_cache()
        gains, dds = [], []
        for r in sig:
            b = cache.get(r["c"])
            if not b:
                continue
            idx = None
            for i in range(len(b) - 1, -1, -1):
                if b[i][0] == r["e"]:
                    idx = i
                    break
            if idx is None:
                continue
            seg = b[idx: idx + 30]
            # 基数必须用 bars 自己的开盘价：signals 里的 en 是复权价，和 bars 混算会重复复权
            base = seg[0][1]
            if not base:
                continue
            gains.append((max(x[2] for x in seg) / base - 1) * 100)
            dds.append((min(x[3] for x in seg) / base - 1) * 100)
        payload = {"n": len(gains), "xmin": XMIN, "xmax": XMAX,
                   "centers": [round(float(x), 2) for x in np.linspace(XMIN, XMAX, NBIN + 1)[:-1] + (XMAX - XMIN) / NBIN / 2],
                   "gain": pack(gains), "dd": pack(dds)}
        payload["gain"]["pos_share"] = round(float(np.mean(np.array(gains) > 0) * 100), 1)
        payload["dd"]["neg_share"] = round(float(np.mean(np.array(dds) < 0) * 100), 1)
        with io.open(os.path.join(DD, f"dist_{tag.lower()}.js"), "w", encoding="utf-8") as f:
            f.write(f"window.{gname}=")
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print(f"{tag:6} 分布：{payload['n']} 条 / 最大涨幅均值 {payload['gain']['mu']}% / "
              f"最大跌幅均值 {payload['dd']['mu']}%", flush=True)


if __name__ == "__main__":
    main()
