# -*- coding: utf-8 -*-
"""动态止盈止损：七个策略共用的一套定价规则。

设计原则（全部只用信号日及之前的数据，无未来函数）：
  止损 = 结构支撑位与 ATR 波动止损的组合（取更近者，但留最小距离）
  止盈 = 结构阻力/斐波那契扩展 与 风险回报倍数 R 的组合

规则集合（脚本里逐个回测，看哪个真有效）：
  base   : 现行固定规则（+8%/-15%、K7箱底、K6星线、精选ATR夹逼、反弹2R）
  ma     : 止损=最近均线(MA20/60/120/200)下方，止盈=前高/2R
  fib    : 止损=斐波那契38.2%回撤位，止盈=斐波那契扩展1.618
  atr    : 止损=入场-2×ATR(Chandelier)，止盈=2R
  blend  : 止损=max(结构支撑, ATR止损)（取更近），止盈=max(前高, 2R)（取更远）
  rmult  : 止损=固定最近支撑，止盈=3R（拉大盈亏比）

真实测算在 backtest_dynamic_exits.py；本模块只提供纯函数规则，无 pandas 依赖。
"""
import math

# 成本：双边 0.3%（每边 0.15%）
FEE = 0.3

# 各策略现行固定出场（用于 base 对照）
BASE_TP = {
    "v3": 8.0, "k7": 8.0, "k6": 8.0, "d1": 8.0,
    "d2": 8.0, "daily": None, "rebound": 8.0,
}
BASE_SL = {
    "v3": -15.0, "k7": None, "k6": None, "d1": -15.0,
    "d2": -15.0, "daily": None, "rebound": None,
}
BASE_HOLD = {
    "v3": 30, "k7": 30, "k6": 30, "d1": 30,
    "d2": 30, "daily": 30, "rebound": 10,
}


def _near_below(price, levels):
    """取低于 price 且离它最近的那个水平。"""
    cand = [x for x in levels if x is not None and x < price]
    return max(cand) if cand else None


def _near_above(price, levels):
    cand = [x for x in levels if x is not None and x > price]
    return min(cand) if cand else None


def dyn_levels(ctx, rule):
    """根据信号日上下文算 (止损价, 止盈价, 持有上限, 说明)。

    ctx 字段：
      entry     入场价（复权）
      ma20/60/120/200  信号日均线（复权）
      atr       信号日 ATR14（复权）
      hi60/lo60 近 60 日最高/最低（复权，含信号日）
      swing_hi/swing_lo  用于斐波那契的摆动高/低（近 60 日）
      stop_struct 结构止损（K7 箱底 / K6 星线低点，复权；没有则 None）
      base_tp/base_sl/base_hold 现行固定档
    """
    e = ctx["entry"]
    atr = ctx.get("atr") or 0.0
    ma = [ctx.get("ma%d" % p) for p in (20, 60, 120, 200)]
    hi60, lo60 = ctx.get("hi60"), ctx.get("lo60")
    rng = (hi60 - lo60) if (hi60 and lo60) else 0.0
    sw_hi, sw_lo = ctx.get("swing_hi"), ctx.get("swing_lo")
    sw_rng = (sw_hi - sw_lo) if (sw_hi and sw_lo) else rng

    bt = ctx.get("base_tp")
    bs = ctx.get("base_sl")
    bh = ctx.get("base_hold", 30)
    stop_struct = ctx.get("stop_struct")   # 复权结构位

    if rule == "base":
        tp = e * (1 + bt / 100) if bt is not None else None
        sl = e * (1 + bs / 100) if bs is not None else stop_struct
        return sl, tp, bh, "现行固定档"
    if rule == "hold":
        # 对照：不带任何止盈止损，纯持有到期（用于拆穿"放宽止盈"是不是真 alpha）
        return None, None, bh, "纯持有到期（无止盈止损）"

    # ---- 候选支撑（越低越好，取最近）----
    supports = list(ma)
    if lo60:
        supports.append(lo60)
    if sw_lo:
        supports.append(sw_lo)
    if sw_hi and sw_lo:
        supports += [sw_hi - sw_lo * r for r in (0.382, 0.5)]   # 斐波那契回撤
    support = _near_below(e, supports)
    if stop_struct is not None:
        support = stop_struct if (support is None or stop_struct > support) else support

    # ATR 止损（Chandelier：入场 - 2×ATR）
    atr_stop = e - 2.0 * atr if atr > 0 else None
    # 最小距离保护：止损至少离场 3%，最多 15%
    minstop = e * 0.97
    maxstop = e * 0.85

    if rule == "ma":
        sl = support if support is not None else atr_stop
        resist = _near_above(e, [hi60, sw_hi] + [sw_lo + sw_rng * r for r in (1.0, 1.272, 1.618)])
        tp = resist if resist is not None else e * 1.08
        note = "均线/结构支撑 + 前高或斐波扩展止盈"
    elif rule == "fib":
        fib_sl = (sw_hi - sw_rng * 0.382) if (sw_hi and sw_rng > 0) else support
        sl = fib_sl if fib_sl is not None and fib_sl < e else support
        if sl is None:
            sl = atr_stop
        tp = (sw_lo + sw_rng * 1.618) if (sw_lo and sw_rng > 0) else e * 1.08
        if tp <= e * 1.02:
            tp = e * 1.08
        note = "斐波38.2%回撤止损 + 1.618扩展止盈"
    elif rule == "fibcap":
        # 推荐档：ATR 动态止损（真正随波动变化）+ 斐波那契止盈但封顶 +8%。
        # 为什么不用斐波回撤做止损：趋势中继买点距 38.2% 回撤位普遍 >25%，
        # 用它会全部退化成固定值，没有定价意义。结构位只在"比 ATR 更近"时采用。
        sl = atr_stop if atr_stop is not None else e * 0.92
        if support is not None and support > sl:   # 结构位更近 → 用它
            sl = support
        tp = (sw_lo + sw_rng * 1.618) if (sw_lo and sw_rng > 0) else e * 1.08
        tp = min(tp, e * 1.08)
        if tp <= e * 1.02:
            tp = e * 1.08
        note = "2×ATR动态止损(结构更近则取结构) + 斐波止盈硬顶8%"
    elif rule == "atr":
        sl = atr_stop if atr_stop is not None else support
        risk = e - sl if sl is not None else e * 0.08
        tp = e + 2.0 * risk
        note = "2×ATR 波动止损 + 2R 止盈"
    elif rule == "blend":
        # 止损：结构支撑与 ATR 止损取更近者（亏损更小）
        cands = [x for x in (support, atr_stop) if x is not None and x < e]
        sl = max(cands) if cands else e * 0.92
        risk = e - sl
        resist = _near_above(e, [hi60, sw_hi] + [sw_lo + sw_rng * r for r in (1.272, 1.618)])
        tp2 = e + 2.0 * risk
        tp = tp2 if resist is None else min(tp2, max(resist, e * 1.05))
        note = "结构/ATR取近止损 + 2R与前高取近止盈"
    elif rule == "rmult":
        sl = support if support is not None else atr_stop
        if sl is None:
            sl = e * 0.92
        risk = e - sl
        tp = e + 3.0 * risk
        note = "结构支撑止损 + 3R 止盈"
    else:
        raise ValueError("未知规则: %s" % rule)

    # 止损护栏：价格不能高于 minstop（止损太近），也不能低于 maxstop（止损太远）。
    # 注意 maxstop 是更低的价格（0.85e），minstop 是更高的价格（0.97e），别写反！
    if sl is not None:
        sl = max(maxstop, min(minstop, sl))
    if tp is not None and tp <= e * 1.005:
        tp = e * 1.02
    return sl, tp, bh, note
