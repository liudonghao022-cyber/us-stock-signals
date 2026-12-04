# -*- coding: utf-8 -*-
"""技术位（支撑 / 阻力）识别。

给定建仓价 entry 和信号日的均线、区间高低点，挑出「最近的」支撑与阻力：
  - 支撑：所有低于 entry 的候选位里最接近 entry 的那个
  - 阻力：所有高于 entry 的候选位里最接近 entry 的那个
太近的位（< MIN_GAP）视为噪声跳过，否则止盈/止损距离只有 1%，没有意义。

候选位：
  均线      MA20 / MA60 / MA200
  区间     前 20 日高低、前 60 日高低
  布林带   MA20 ± 2σ
  斐波那契 最近 60 日低→高的 0.382 / 0.5 / 0.618 回撤
"""
import numpy as np

MIN_GAP = 0.015      # 距 entry 小于 1.5% 的位不算有效位


def fib_levels(hi, lo):
    """最近区间的斐波那契回撤位（从高点往下量）。"""
    if not (np.isfinite(hi) and np.isfinite(lo)) or hi <= lo:
        return {}
    span = hi - lo
    return {
        "fb382": hi - span * 0.382,
        "fb500": hi - span * 0.500,
        "fb618": hi - span * 0.618,
    }


def nearest_levels(entry, close=None, ma20=None, ma60=None, ma200=None,
                   hi20=None, lo20=None, hi60=None, lo60=None,
                   bbu=None, bbl=None, min_gap=MIN_GAP):
    """返回 dict：sup/res 为最近支撑/阻力（绝对价），以及各斐波那契位。

    sup 取不到时返回 NaN（表示下方没有可识别的支撑）。
    """
    out = {}
    hi = hi60 if np.isfinite(hi60 if hi60 is not None else np.nan) else hi20
    lo = lo60 if np.isfinite(lo60 if lo60 is not None else np.nan) else lo20
    fb = fib_levels(hi, lo)
    out.update(fb)

    ups, downs = [], []
    for v in (ma20, ma60, ma200, hi20, hi60, bbu):
        if v is not None and np.isfinite(v):
            (ups if v > entry else downs).append(v)
    for v in (lo20, lo60, bbl):
        if v is not None and np.isfinite(v):
            (ups if v > entry else downs).append(v)
    for v in fb.values():
        if np.isfinite(v):
            (ups if v > entry else downs).append(v)

    sup = res = np.nan
    # 支撑：低于 entry 且距离 ≥ min_gap 的最大值
    cand = [v for v in downs if entry * (1 - min_gap) >= v > 0]
    if cand:
        sup = max(cand)
    # 阻力：高于 entry 且距离 ≥ min_gap 的最小值
    cand = [v for v in ups if v >= entry * (1 + min_gap)]
    if cand:
        res = min(cand)
    out["sup"], out["res"] = sup, res
    return out
