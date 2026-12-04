# -*- coding: utf-8 -*-
"""D2 · MA60 缠绕突破（A 股 D2 策略的美股复刻）

规则来自 A 股 `说明/策略E_D2_MA60缠绕.md`，只在能对齐的部分复刻：

  ① 缠绕    近 10 个交易日里 |C/MA60 − 1| ≤ 3% 的天数 ≥ 7
  ② 站上    最近 2 个交易日收盘都在 MA60 上方
  ③ 不追高  最近 2 日 C/MA60 − 1 ≤ 5%
  ④ 区间    C > MA60 > MA120
  ⑤ 干净    60 日涨幅 ≤ 40%、股价 ≥ $5、20 日日均成交额 ≥ $2000 万、上市 ≥ 252 根
  ⑥ 冷却    同票 10 个交易日内只报一次
  出场      +8% 止盈 / −15% 硬止损 / 持满 30 日
  入场      次日开盘；高开 ≥ 3% 放弃（A 股口径）

美股没有「换手率 = 成交额/流通市值」的流通股数据，用成交额下限替代；
A 股的「非一字/非停牌」用 |当日涨跌幅| < 30% 替代。

输出 output/D2_MA60缠绕_信号.csv
"""
import os
import sys
import time

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib import engine, profiles  # noqa: E402
from lib.indicators import build  # noqa: E402
from lib.paths import mdirs  # noqa: E402

HUG_WIN = 10        # 缠绕窗口
HUG_BAND = 0.03     # 附近带宽 |C/MA60-1| ≤ 3%
HUG_DAYS = 7        # 贴线天数下限
CHASE_MAX = 0.05    # 不追高：C/MA60-1 ≤ 5%
R60_MAX = 0.40      # 60 日涨幅上限
COOL = 10           # 同票冷却交易日
HOLD = 30
TP = 8.0
SL = -15.0
# 允许命令行覆盖，便于扫「高胜率」档：--tp=6 --sl=-12
for _a in sys.argv[1:]:
    if _a.startswith("--tp="):
        TP = float(_a.split("=", 1)[1])
    elif _a.startswith("--sl="):
        SL = float(_a.split("=", 1)[1])
MAX_GAP = 0.03      # 次日高开 ≥3% 放弃
TOP_N = 5           # 每天最多几只（按总分取前 N）


def main():
    p = profiles.get("美股-V3")
    d = mdirs("美股", create=True)
    univ = pd.read_csv(d.universe, dtype=str).dropna(subset=["symbol"])
    syms = sorted({s for s in univ["symbol"].astype(str) if os.path.exists(
        os.path.join(d.bars, s.replace("/", "_") + ".csv.gz"))})
    print(f"{len(syms)} 只…", flush=True)

    rows = []
    t0 = time.time()
    for k, sym in enumerate(syms, 1):
        df = engine.load_bars(d.bars, sym)
        if df is None:
            continue
        try:
            dd = build(df, p)
        except Exception:  # noqa: BLE001
            continue
        if len(dd) < 260:
            continue
        C, O, H, L = dd["C"], dd["O"], dd["H"], dd["L"]
        ma60 = dd["MA60"]
        ma120 = C.rolling(120).mean()
        r60 = C / C.shift(60) - 1
        dev = C / ma60 - 1
        near = (dev.abs() <= HUG_BAND).astype(int)
        cnt = near.rolling(HUG_WIN).sum()
        vma5 = dd["V"].rolling(5).mean()
        vr = dd["V"] / vma5.replace(0, np.nan)
        slope = ma60 / ma60.shift(10) - 1

        ok = ((cnt >= HUG_DAYS)
              & (C > ma60) & (C.shift(1) > ma60.shift(1))
              & (dev <= CHASE_MAX) & (dev.shift(1) <= CHASE_MAX)
              & (C > ma60) & (ma60 > ma120)
              & (r60 <= R60_MAX)
              & (dd["raw"] >= 5) & (dd["adv20"] >= 2e7) & (dd["bar_no"] >= 252)
              & (~dd["excluded"].fillna(False))
              & (dd["pct"].abs() < 0.30))
        idx = np.flatnonzero(np.asarray(ok.fillna(False), dtype=bool))
        if len(idx) == 0:
            continue
        Oa, Ha, La, Ca = (O.to_numpy(float), H.to_numpy(float),
                          L.to_numpy(float), C.to_numpy(float))
        dva = dev.to_numpy(float)
        cnta = cnt.to_numpy(float)
        vra = vr.to_numpy(float)
        sla = slope.to_numpy(float)
        r60a = r60.to_numpy(float)
        dta = dd["date"].astype(str).to_numpy()

        last = -10 ** 9
        for i in idx:
            if i - last < COOL:                      # 同票冷却
                continue
            j = i + 1
            if j >= len(Ca):
                continue
            entry = Oa[j]
            if entry <= 0 or Oa[j] / Ca[i] - 1 >= MAX_GAP:
                continue
            last = i
            tp_px = entry * (1 + TP / 100)
            sl_px = entry * (1 + SL / 100)
            exit_ret = exit_day = exit_way = None
            exit_date = ""
            for m in range(j, min(j + HOLD, len(Ca))):
                if La[m] <= sl_px:                   # 先看止损
                    px = Oa[m] if Oa[m] <= sl_px else sl_px
                    exit_ret, exit_day, exit_way, exit_date = (
                        (px / entry - 1) * 100, m - j + 1, "止损", dta[m])
                    break
                if Ha[m] >= tp_px:
                    px = Oa[m] if Oa[m] >= tp_px else tp_px
                    exit_ret, exit_day, exit_way, exit_date = (
                        (px / entry - 1) * 100, m - j + 1, "止盈", dta[m])
                    break
            if exit_ret is None:
                if j + HOLD - 1 >= len(Ca):
                    exit_ret = (Ca[-1] / entry - 1) * 100
                    exit_day = len(Ca) - j
                    exit_way = "持有中"
                    exit_date = dta[-1]
                else:
                    m = j + HOLD - 1
                    exit_ret = (Ca[m] / entry - 1) * 100
                    exit_day = m - j + 1
                    exit_way = "到期"
                    exit_date = dta[m]
            # 总分 100：缠绕 30 + 贴线 25 + 缩量 15 + 位置 15 + 趋势 15
            sc = (30 * min(cnta[i] / HUG_WIN, 1.0)
                  + 25 * max(0.0, 1 - abs(dva[i]) / HUG_BAND)
                  + 15 * max(0.0, 1 - min(vra[i] if np.isfinite(vra[i]) else 2.0, 2.0) / 2.0)
                  + 15 * max(0.0, 1 - abs(dva[i]) / CHASE_MAX)
                  + 15 * min(max(sla[i] / 0.05, 0.0), 1.0))
            rows.append(dict(
                code=sym, date=dta[i], entry_date=dta[j] if j < len(dta) else "",
                close=Ca[i], entry=entry, tp=tp_px, sl=sl_px,
                tp_pct=TP, sl_pct=SL, dev=float(dva[i]) * 100,
                hug_days=int(cnta[i]), vr=float(vra[i]) if np.isfinite(vra[i]) else np.nan,
                r60=float(r60a[i]) * 100, slope=float(sla[i]) * 100,
                exit_date=exit_date, exit_day=exit_day, exit_way=exit_way,
                exit_ret=exit_ret, score=float(sc),
            ))
        if k % 1000 == 0:
            print(f"  {k}/{len(syms)} 信号 {len(rows)} {time.time()-t0:.0f}s", flush=True)

    r = pd.DataFrame(rows)
    if len(r) == 0:
        print("无信号")
        return
    r = (r.sort_values(["date", "score"], ascending=[True, False])
          .groupby("date", sort=False).head(TOP_N).reset_index(drop=True))
    tag = "" if (TP == 8.0 and SL == -15.0) else f"_{TP:g}_{SL:g}"
    out = os.path.join(d.output, f"D2_MA60缠绕_信号{tag}.csv")
    r.to_csv(out, index=False, encoding="utf-8")

    done = r[r["exit_ret"].notna() & (r["exit_way"] != "持有中")]
    print(f"\nD2 缠绕信号 {len(r)} 条，覆盖 {r['date'].nunique()} 天，"
          f"{r['code'].nunique()} 只股票")
    print(f"  胜率 {(done['exit_ret']>0).mean()*100:.1f}%  "
          f"均值 {done['exit_ret'].mean():+.3f}%  中位 {done['exit_ret'].median():+.2f}%  "
          f"持有 {done['exit_day'].mean():.1f}日")
    print(done.groupby("exit_way").agg(n=("exit_ret", "size"), 均值=("exit_ret", "mean"),
                                       胜率=("exit_ret", lambda x: (x > 0).mean() * 100)
                                       ).round(2).to_string())
    print(f"  日均 {len(r)/max(r['date'].nunique(),1):.1f} 条  总分中位 {r['score'].median():.1f}")


if __name__ == "__main__":
    main()
