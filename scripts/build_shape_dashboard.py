# -*- coding: utf-8 -*-
"""把形态匹配预测表压成看板共享数据 dashboard/data/shape_pred.js。

键：`TICK|YYYY-MM-DD`（预测只依赖信号日之前的 25 根复权收盘路径 + 严格历史池，
    与策略无关；同键多行是不同策略同一票同一天，值完全一致，去重取一行）。

值数组（11 个字段，全部已换算成「百分数」方便前端直显）：
  [0] pred_win_w   上涨概率%（0~100，1 位小数）
  [1] pred_gain_w  成功（上涨）时平均涨幅 %（2 位）
  [2] pred_loss_w  失败（下跌）时平均跌幅 %（2 位，负）
  [3] pred_ev_w    预期涨跌 %（2 位，相似度平方加权全体均值）
  [4] sim_mean     历史邻居平均相似度 %（1 位）
  [5] pool_size    当时严格历史池条数（整数）
  [6] pred_end     30 日路径终点中位 %（1 位，仅 2026 有）
  [7] pred_gain    30 日最高涨幅中位 %（1 位，仅 2026 有）
  [8] pred_dd      30 日最大跌幅中位 %（1 位，仅 2026 有）
  [9] pred_gain_p75 最高涨幅 P75 %（1 位，仅 2026 有）
 [10] pred_dd_p25  最大跌幅 P25 %（1 位，仅 2026 有）
无路径数据的字段写 null。

用法：python scripts/build_shape_dashboard.py
"""
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRED = os.path.join(BASE, "output", "ainvest_shape_predict.csv")
PATH = os.path.join(BASE, "output", "ainvest_shape_forecast_validate_2026.csv")
OUT = os.path.join(BASE, "dashboard", "data", "shape_pred.js")


def r(v, nd):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    return round(float(v), nd)


def main():
    df = pd.read_csv(
        PRED,
        usecols=["tick", "signalDate", "pred_win_w", "pred_gain_w", "pred_loss_w",
                 "pred_ev_w", "sim_mean", "pool_size"],
    )
    df = df[df["pred_win_w"].notna()].copy()
    df["signalDate"] = df["signalDate"].astype(str).str.slice(0, 10)
    n0 = len(df)
    df = df.drop_duplicates(subset=["tick", "signalDate"], keep="first")

    pv = pd.read_csv(PATH)
    pv["date"] = pv["date"].astype(str).str.slice(0, 10)
    pv = pv.drop_duplicates(subset=["tick", "date"], keep="first")
    pmap = {}
    for row in pv.itertuples(index=False):
        pmap[f"{row.tick}|{row.date}"] = (
            round(float(row.pred_end) * 100, 1),
            round(float(row.pred_gain) * 100, 1),
            round(float(row.pred_dd) * 100, 1),
            round(float(row.pred_gain_p75) * 100, 1),
            round(float(row.pred_dd_p25) * 100, 1),
        )

    k = {}
    miss_path = 0
    for row in df.itertuples(index=False):
        key = f"{row.tick}|{row.signalDate}"
        pth = pmap.get(key)
        if pth is None:
            miss_path += 1
        vals = [
            r(row.pred_win_w * 100, 1),
            r(row.pred_gain_w, 2),
            r(row.pred_loss_w, 2),
            r(row.pred_ev_w, 2),
            r(row.sim_mean * 100, 1),
            int(row.pool_size),
        ] + (list(pth) if pth else [None, None, None, None, None])
        k[key] = vals

    meta = {
        "built": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        "n": len(k),
        "n_path": len(pmap),
        "minDate": df["signalDate"].min(),
        "maxDate": df["signalDate"].max(),
        "path_minDate": pv["date"].min() if len(pv) else None,
        "path_maxDate": pv["date"].max() if len(pv) else None,
        "src": "output/ainvest_shape_predict.csv",
        "src_path": "output/ainvest_shape_forecast_validate_2026.csv",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    js = "window.__SHAPE_PRED=" + json.dumps(
        {"meta": meta, "k": k}, ensure_ascii=False, separators=(",", ":")
    ) + ";\n"
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(js)

    print(f"原始有预测行 {n0} → 去重键 {len(k)}（重复 {n0 - len(k)}）")
    print(f"路径字段（2026 validate）{len(pmap)} 条；有预测但无路径 {miss_path} 条")
    print(f"预测日期 {meta['minDate']} ~ {meta['maxDate']}；路径日期 {meta['path_minDate']} ~ {meta['path_maxDate']}")
    print(f"写出 {OUT}  {os.path.getsize(OUT) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
