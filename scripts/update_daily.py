# -*- coding: utf-8 -*-
"""每日更新：抓数据 → 重算信号 → 重建看板数据。

用法:
  python scripts/update_daily.py              # 日常（东财增量，~20 分钟）
  python scripts/update_daily.py --full       # 每周六（Yahoo 全量，~30 分钟）
  python scripts/update_daily.py --skip-fetch # 行情已由 _sina_append.py 等补齐，只重算
状态写入 output/更新状态.json，供看板轮询。
"""
import io
import json
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

STATUS = os.path.join(mdirs("美股", create=True).output, "更新状态.json")
PY = sys.executable

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

STEPS = []
if "--skip-fetch" not in sys.argv:
    STEPS.append(("抓取行情", ["scripts/fetch_daily.py"] + (["--full"] if "--full" in sys.argv else []), 5400))
STEPS += [
    ("重建等权基准", ["scripts/benchmark_forward.py", "--market", "美股"], 900),
    ("重建市场状态", ["-m", "lib.market_state"], 300),
    ("重建市场状态(SPY)", ["-m", "lib.market_state", "--src", "spy"], 300),
    ("重算 V3 信号", ["scripts/run_backtest.py", "--profile", "美股-V3",
                  "--out", "output/signals_v3.csv"], 2400),
    ("重算早晨之星", ["scripts/run_k6_strategy.py"], 2400),
    # D1 的原始信号必须重算，否则 build_d1_dashboard 只是把旧 CSV 重新排版一遍。
    ("重算 D1 信号", ["scripts/run_d1_ma60.py"], 2400),
    # D2 信号也必须重算：此前流水线漏了这一步，D2 一直停留在 12-04 的手动产物。
    ("重算 D2 信号", ["scripts/build_d2_ma60_hug.py"], 2400),
    ("重算退出明细", ["scripts/path_stats.py"], 2400),
    ("重建 ML 数据集", ["scripts/build_ml_dataset.py"], 3600),
    # 形态特征依赖 daily_ml.npz 的样本序号，必须紧跟其后；每日精选据此剔除
    # 「跳空 / 小实体 / 十字星」信号日。
    ("提取信号日K线形态", ["scripts/build_candle_feat.py"], 900),
    ("训练并选出每日精选", ["scripts/run_daily_model.py"], 1800),
    ("每日精选实时信号", ["scripts/predict_live.py"], 1800),
    # 弱市反弹：2026-12-04 起为独立策略，与每日精选（仅趋势）彻底分开。
    # 两者各跑各的脚本、产出各自的信号表与看板文件，不再合并。
    ("弱市反弹信号", ["scripts/build_weak_rebound.py"], 2400),
    # 流动性扫荡：独立研究策略，只产自己的信号表与 HTML 报告，不上看板、不并入 combo。
    ("流动性扫荡信号", ["scripts/build_liquidity_sweep.py"], 2400),
    ("流动性扫荡回测报告", ["scripts/build_liquidity_report.py"], 120),
    ("重建每日精选看板(仅趋势)", ["scripts/build_daily_model_dashboard.py"], 1200),
    ("重建弱市反弹看板(独立)", ["scripts/build_rebound_dashboard.py"], 900),
    ("重建 D1 看板", ["scripts/build_d1_dashboard.py"], 2400),
    ("重建 D2 看板", ["scripts/build_d2_dashboard.py"], 900),
    # 看板数据必须最后建：K 线窗口是按「全部策略的信号」算的，
    # 早于上面任何一步都会造成「表格里的日期在图上没有标记」。
    # K 线不再预生成文件（本机每写一个文件约 1.6s，4,903 只 = 2 小时），
    # 改由 dashboard/serve.py 的 /api/bars 按需读 csv.gz，这一步只剩信号表 ~15s。
    ("重建看板数据(信号表)", ["scripts/build_dashboard.py"], 600),
    # 高胜率组合依赖上面各策略的 signals_*.js，必须排在它们之后、enrich 之前；
    # 2026-12-04 之前流水线漏了这一步，combo 数据只能手动生成且不会随每日更新。
    ("重建高胜率组合看板", ["scripts/build_combo_dashboard.py"], 900),
    ("补全持有期收益(0~30日)", ["scripts/enrich_signals.py"], 900),
    # 动态止盈止损：给 V3/K7/K6/D1 补 fibcap 价格（D2/精选/反弹由各自脚本产出）。
    # 必须排在 enrich_signals 之后，否则重算信号会把补的价格冲掉。
    ("补动态止盈止损价", ["scripts/patch_dynamic_stops.py"], 1200),
    ("重算资金占用", ["scripts/capital_stats.py"], 900),
    ("重算资金与回撤", ["scripts/capital_plan.py"], 900),
    ("生成回撤明细", ["scripts/build_drawdown.py"], 300),
    ("对比基准", ["scripts/benchmark_compare.py"], 600),
    ("重绘资金曲线", ["scripts/plot_equity.py"], 300),
    ("重绘分布图", ["scripts/dist_chart.py"], 300),
    ("重建条件说明页", ["scripts/build_conditions_page.py"], 600),
    # 静态 K 线快照是 file:// 打开时的唯一数据源，必须随行情/信号一起更新，
    # 否则会回到「左边有 2026 信号、右边窗口只到 2024」的老问题（MEOH 2026-12-05）。
    # 放在最后：窗口要按全部策略的最终信号日算；纯标准库，约 5 分钟。
    ("重建静态K线快照", ["scripts/rebuild_static_bars.py"], 900),
]


def write(st):
    with io.open(STATUS, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    t0 = time.time()
    st = {"running": True, "ok": None, "step": "", "step_index": 0,
          "total_steps": len(STEPS), "message": "开始更新…", "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    write(st)

    for i, (name, cmd, timeout) in enumerate(STEPS, 1):
        st.update({"step": name, "step_index": i, "message": f"正在{name}…"})
        write(st)
        try:
            exe = PY
            if name in ("对比基准", "重绘资金曲线", "重绘分布图"):
                cand = (r"C:\Users\Mr.Liu\.dsh\dsh-runtimes\dsh-primary-runtime"
                        r"\dependencies\python\python.exe")
                if os.path.exists(cand):
                    exe = cand
            r = subprocess.run([exe] + cmd, cwd=BASE, capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               timeout=timeout,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            if r.returncode != 0:
                tail = (r.stderr or r.stdout or "").strip().splitlines()
                raise RuntimeError(f"{name} 失败：{tail[-1] if tail else '未知错误'}")
        except subprocess.TimeoutExpired:
            st.update({"running": False, "ok": False,
                       "message": f"{name} 超时（>{timeout}s）",
                       "elapsed": round(time.time() - t0, 1)})
            write(st)
            return 1
        except Exception as e:  # noqa: BLE001
            st.update({"running": False, "ok": False, "message": str(e),
                       "elapsed": round(time.time() - t0, 1)})
            write(st)
            return 1

    # 汇总最新日期与信号数
    latest, n3, n6, nd = "", 0, 0, 0
    try:
        import pandas as pd
        d = mdirs("美股", create=True)
        s = pd.read_csv(os.path.join(d.output, "signals_v3.csv"), dtype={"code": str})
        k = pd.read_csv(os.path.join(d.output, "早晨之星", "signals_k6.csv"), dtype={"code": str})
        n3, n6 = len(s), len(k)
        latest = str(max(s["date"].max(), k["date"].max()))
        lp = os.path.join(d.output, "每日精选_最新.csv")
        if os.path.exists(lp):
            dl = pd.read_csv(lp, dtype={"code": str})
            nd = int((dl["date"].astype(str) == dl["date"].astype(str).max()).sum())
            latest = str(max(latest, dl["date"].astype(str).max()))
    except Exception:  # noqa: BLE001
        pass

    st.update({"running": False, "ok": True,
               "message": f"更新成功：V3 {n3:,} 条 · 早晨之星 {n6:,} 条 · 每日精选今日 {nd} 只 · 最新信号 {latest}",
               "latest": latest, "n_v3": n3, "n_k6": n6, "n_daily_today": nd,
               "elapsed": round(time.time() - t0, 1),
               "finished": time.strftime("%Y-%m-%d %H:%M:%S")})
    write(st)
    print(st["message"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
