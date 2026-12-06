# -*- coding: utf-8 -*-
"""按策略分别做资金模拟：每条策略独立 10 万本金，单笔金额由其信号频率决定。

单笔金额推导：
    月均信号数 N = 信号数 / 月数
    平均持有天数 D（清仓标准下的实际持有）
    平均并发持仓 C = N × D / 21          （21 = 每月交易日）
    单笔金额 = 本金 / C                  （让资金大致铺满），取整到 100

交易成本：
    同一批信号、同一撮合顺序，按三档双边成本各跑一遍：0% / 0.3% / 0.5%。
    三条资金曲线都进 capsim.js，看板可切换，避免把「零成本年化」当实盘预期。
    0.5% 是压力档（小盘股滑点常见 0.1~0.5%/边），用来回答「扣完成本还赚不赚」。

用法: python scripts/capital_plan.py
输出: output/资金模拟.csv、output/资金曲线.csv、dashboard/data/capsim.js
"""
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))

import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("cs", os.path.join(BASE, "scripts", "capital_sim.py"))
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

from lib.paths import mdirs  # noqa: E402

INIT = 100000.0
MIN_SLOTS = 3      # 最少同时持仓数（防止单票满仓）
MAX_SLOTS = 40     # 最多同时持仓数（防止过度分散）
FEE_LEVELS = [0.0, 0.003, 0.005]     # 双边成本：零成本 / 常规 / 压力
STEP = 3           # 曲线降采样


def load_d1(d):
    """D1 独立策略：信号 + 退出 + d1~d30 路径（来自 D1 自己的回测产物）。"""
    sig = pd.read_csv(os.path.join(d.output, "D1_MA60回踩_信号.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    path = pd.read_csv(os.path.join(d.output, "D1_持仓路径.csv"), dtype={"code": str})
    path["date"] = path["date"].astype(str)
    df = sig.merge(path[["code", "date"] + [f"d{i}" for i in range(1, 31)]],
                   on=["code", "date"], how="left")
    df = df.dropna(subset=["entry", "exit_ret", "exit_day"]).copy()
    df["exit_day"] = df["exit_day"].astype(int)
    return df.sort_values(["entry_date", "code"]).reset_index(drop=True)


def load_daily(d):
    """每日精选（仅趋势）：信号 + 退出 + d1~d30 路径。弱市反弹已拆成独立策略 REBOUND。"""
    sig = pd.read_csv(os.path.join(d.output, "每日精选_最终.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    path = pd.read_csv(os.path.join(d.output, "每日精选_持仓路径.csv"), dtype={"code": str})
    path["date"] = path["date"].astype(str)
    df = sig.merge(path[["code", "date"] + [f"d{i}" for i in range(1, 31)]],
                   on=["code", "date"], how="left")
    df = df.dropna(subset=["entry", "exit_ret", "exit_day"]).copy()
    df["exit_day"] = df["exit_day"].astype(int)
    return df.sort_values(["entry_date", "code"]).reset_index(drop=True)


def load_rebound(d):
    """弱市反弹（独立策略）：信号 + 退出 + d1~d30 路径。
    退出来自 build_weak_rebound.py 的 2R/结构止损/10 日，不是 ATR 动态。"""
    sig = pd.read_csv(os.path.join(d.output, "弱市反弹_最终.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    # 反弹持有只有 10 日，d11~d30 缺失属正常，补 0 让盯市不报错
    path_cols = [f"d{i}" for i in range(1, 31)]
    path_file = os.path.join(d.output, "弱市反弹_持仓路径.csv")
    if os.path.exists(path_file):
        path = pd.read_csv(path_file, dtype={"code": str})
        path["date"] = path["date"].astype(str)
        df = sig.merge(path[["code", "date"] + path_cols], on=["code", "date"], how="left")
    else:
        df = sig.copy()
        for c in path_cols:
            df[c] = np.nan
    df = df.dropna(subset=["entry", "exit_ret", "exit_day"]).copy()
    df["exit_day"] = df["exit_day"].astype(int)
    return df.sort_values(["entry_date", "code"]).reset_index(drop=True)


def load_d2(d):
    """D2 MA60缠绕：CSV 出场 + dashboard/data/signals_d2.js 的 r0~r30 路径。"""
    import io as _io
    import json as _json
    sig = pd.read_csv(os.path.join(d.output, "D2_MA60缠绕_信号.csv"), dtype={"code": str})
    sig["date"] = sig["date"].astype(str)
    sig["entry_date"] = sig["entry_date"].astype(str)
    t = _io.open(os.path.join(d.base, "dashboard", "data", "signals_d2.js"), encoding="utf-8").read()
    rows = _json.loads(t[t.index("=") + 1:t.rindex(";")])
    paths = {(r.get("c"), r.get("d")): r for r in rows}
    for i in range(1, 31):
        sig[f"d{i}"] = [paths.get((c, dd), {}).get(f"r{i}") for c, dd in zip(sig["code"], sig["date"])]
    df = sig.dropna(subset=["entry", "exit_ret", "exit_day"]).copy()
    df["exit_day"] = df["exit_day"].astype(int)
    return df.sort_values(["entry_date", "code"]).reset_index(drop=True)


def load_combo(d):
    """高胜率组合（dashboard/data/signals_combo.js，每天最多 3 只，出场沿用来源策略）。"""
    import io as _io
    import json as _json
    t = _io.open(os.path.join(d.base, "dashboard", "data", "signals_combo.js"), encoding="utf-8").read()
    rows = _json.loads(t[t.index("=") + 1:t.rindex(";")])
    recs = []
    for r in rows:
        if r.get("ex") is None or r.get("exd") is None or r.get("en") is None:
            continue
        rec = {"code": r.get("c"), "date": r.get("d"), "entry_date": r.get("e"),
               "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
        for i in range(1, 31):
            rec[f"d{i}"] = r.get(f"r{i}")
        recs.append(rec)
    df = pd.DataFrame(recs)
    return df.sort_values(["entry_date", "code"]).reset_index(drop=True)


def main():
    d = mdirs("美股", create=True)
    cal = cs.load_calendar(d)
    months = len(cal) / 21.0
    fee_keys = [f"{f * 100:g}" for f in FEE_LEVELS]

    rows, meta, curves = [], {}, {}
    by_fee = {k: {"series": {}, "table": []} for k in fee_keys}
    for name in ("V3", "K7", "K6", "D2", "COMBO", "D1", "DAILY", "REBOUND"):
        df = (load_d1(d) if name == "D1" else load_daily(d) if name == "DAILY"
              else load_rebound(d) if name == "REBOUND" else load_d2(d) if name == "D2"
              else load_combo(d) if name == "COMBO"
              else cs.load_strategy(d, name))
        n = len(df)
        n_month = n / months
        hold = float(df["exit_day"].mean())
        conc = max(1.0, n_month * hold / 21.0)
        slots = round(max(MIN_SLOTS, min(conc, MAX_SLOTS)), 2)  # 至少留 3 个仓位，避免单票满仓
        per0 = round(INIT / slots / 100.0) * 100.0
        pct = 1.0 / slots                      # 每笔 = 当前净值 × (1/槽位) → 复利

        res = {}
        for fee, key in zip(FEE_LEVELS, fee_keys):
            m, eq, used = cs.simulate2(df, cal, INIT, 0.0, pct, fee)
            if key == "0":
                curves[name] = eq
            m["策略"] = name
            m["模式"] = f"净值 {pct*100:.1f}%/笔（起始 ${per0:,.0f}）"
            m["信号数"] = n
            m["月均信号"] = round(n_month, 1)
            m["平均持有日"] = round(hold, 1)
            m["平均并发"] = round(conc, 1)
            m["仓位槽位"] = round(slots, 1)
            m["单笔金额"] = per0
            m["每笔占净值%"] = round(pct * 100, 2)
            m["交易成本%"] = round(fee * 100, 3)
            res[key] = m
            by_fee[key]["series"][name] = [round(float(v), 1) for v in eq[::STEP]]
            by_fee[key]["table"].append(dict(m))

        m0 = dict(res["0"])
        # 主表保留「常规 0.3% 成本」的对照列，方便 CSV 直接看
        m03 = res["0.3"]
        m0["期末权益(含成本)"] = m03["期末权益"]
        m0["总收益率%(含成本)"] = m03["总收益率%"]
        m0["年化%(含成本)"] = m03["年化%"]
        m0["最大回撤%(含成本)"] = m03["最大回撤%"]
        m0["累计成本"] = m03["累计成本"]
        rows.append(m0)
        meta[name] = {"per": per0, "pct": round(pct * 100, 2), "n_month": round(n_month, 1),
                      "hold": round(hold, 1), "conc": round(conc, 1), "n": n}
        print(f"{name}: 信号 {n} → 月均 {n_month:.1f} 次, 持有 {hold:.1f} 天, "
              f"并发 {conc:.1f} → 槽位 {slots:.1f}, 每笔 = 净值的 {pct*100:.1f}%（起始 ${per0:,.0f}）"
              f" | 年化 " + " / ".join(f"{k}%成本 {res[k]['年化%']:.2f}%" for k in fee_keys), flush=True)

    out = pd.DataFrame(rows)[["策略", "模式", "信号数", "月均信号", "平均持有日", "平均并发", "仓位槽位", "每笔占净值%",
                              "单笔金额", "笔数", "跳过", "期末权益", "总收益率%", "年化%",
                              "最大回撤%", "平均占用率%", "峰值占用率%", "期末权益(含成本)",
                              "总收益率%(含成本)", "年化%(含成本)", "最大回撤%(含成本)", "累计成本"]].round(2)
    out.to_csv(os.path.join(d.output, "资金模拟.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(curves, index=cal).to_csv(os.path.join(d.output, "资金曲线.csv"),
                                           encoding="utf-8-sig")
    print("\n=== 按策略分开做资金模拟（各自 10 万本金，零成本口径）===")
    print(out.to_string(index=False))

    # 给看板：三档成本各一套曲线 + 各一套指标表
    import io, json
    payload = {
        "init": INIT,
        "dates": list(cal)[::STEP],
        "series": by_fee["0"]["series"],                    # 兼容旧字段（零成本）
        "series_fee": by_fee["0.3"]["series"],              # 兼容旧字段（0.3%）
        "series_by_fee": {k: v["series"] for k, v in by_fee.items()},
        "table_by_fee": {k: v["table"] for k, v in by_fee.items()},
        "fee_levels": fee_keys,
        "fee_pct": 0.3,
        "table": out.to_dict(orient="records"),
        "meta": meta,
    }
    p = os.path.join(d.base, "dashboard", "data", "capsim.js")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("window.__CAPSIM=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(f"\n-> {p}")


if __name__ == "__main__":
    main()
