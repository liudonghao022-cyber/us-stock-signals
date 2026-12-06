# -*- coding: utf-8 -*-
"""美股 参数档（本项目独立维护，不与另一个市场共用文件）。

设计原则：
- 指标算法、形态识别、打分框架、回测引擎 → 本项目自带一份（美股/lib/indicators.py、engine.py）
- 与另一个市场无任何 import 关系，改这里的参数不影响对方
- 只有“准入门槛、动作阈值、交易制度”按市场配置 → 就是这里的 Profile
"""
from dataclasses import dataclass, field, replace


@dataclass
class Profile:
    name: str
    market: str
    # ---------- 准入（基础池） ----------
    min_bars: int = 60              # 上市后至少 N 根K线
    min_price: float = 0.0          # 信号日收盘价下限（本币）
    max_price: float = 0.0          # 信号日收盘价上限（0=不限；高价股如 BRK-A 剔除）
    min_adv: float = 0.0            # 20日日均成交额下限（本币）
    min_float_cap: float = 0.0      # 流通市值下限（亿）
    max_float_cap: float = 0.0      # 流通市值上限（亿），0=不限
    exclude_st: bool = False
    gain60_max: float = 0.60        # 近60日涨幅超过则剔除（过热）
    # ---------- 动作阈值 ----------
    big_yang_pct: float = 0.04      # 大阳线基础阈值（涨幅）
    big_yang_atr_mult: float = 1.5  # 大阳线阈值 = max(基础阈值, mult×ATR20%)
    big_yang_body: float = 0.60     # 实体占振幅比例
    pierce_body_pct: float = 0.03   # 一阳穿多线的实体涨幅要求
    k3_pos_min: float = 0.90
    # 红三兵（K3）——按教科书定义
    k3_body_min: float = 0.005      # 单根实体涨幅下限（中小阳线）
    k3_body_max: float = 0.06       # 单根实体涨幅上限
    k3_near_high: float = 0.25      # 收盘距当日最高 ≤ 振幅的 25%（收在最高附近）
    k3_pos_max: float = 1.00        # 40 日区间位置上限（1.0=不限制；高位由 gain60≤40% 管）
    k3_open_rule: str = "mid"       # mid=开在前一根实体中心值之上 / body=开在实体内
    k3_close_above_prev_high: bool = True   # 第3根收盘必须在第2根最高价之上        # 红三兵：震荡平台内，收盘位置 ≥ 该值（贴平台顶）则不算
    vol_ratio_lo: float = 1.5
    vol_ratio_hi: float = 4.0
    dist_ma60_max: float = 0.15     # 距 MA60 偏离上限
    # ---------- 事件冷却 ----------
    shock_pct: float = 0.0          # 单日涨跌幅超过该值视为事件日
    shock_gap: float = 0.0          # 单日跳空超过该值视为事件日
    cooldown_days: int = 3          # 事件后 N 个交易日不开新仓
    # ---------- 排除项（归因得出，0/空 = 不启用） ----------
    atr_max: float = 0.0            # ATR20 上限（0.04 = 4%），超过视为高波动垃圾股
    exclude_flags: tuple = ()       # 额外排除的条件名，见 indicators.ATTR_FLAGS
    # ---------- K7 平台突破-回踩确认（独立触发路径） ----------
    k3_min_vr: float = 1.0          # 路径 C 的量比下限（0=不限；1.0=不要缩量）
    use_k3_path: bool = False       # 红三兵独立路径（已回退关闭）
    stop_combo: str = "max"        # 结构止损 vs 固定 -15%：max=取更高价（亏得更少，更紧）
    require_mcd_up: bool = False    # 全局能量柱过滤（已关闭：只对红三兵生效）
    mcd_up_days: int = 3
    k3_mcd_up_days: int = 0         # 红三兵专用能量柱过滤（0=关闭，已回退）
    use_market_ma: bool = True      # 市场 MA200 过滤：指数在 MA200 之下时不出信号
    require_spy: bool = False       # 市场过滤口径：True=等权指数与 SPY 必须同时在 MA200 上方
    use_retest: bool = False        # 是否启用 K7 路径
    break_win: int = 40             # 平台长度：60 根 K 线构成（要求 ≥45 根）
    plat_max_height: float = 0.10   # （K3 用）40 日区间高度上限
    plat_max_drift: float = 0.0     # 箱体净涨跌上限系数（0=不启用；上下沿触碰次数已足够判定箱体）
    k7_min_cross: int = 0           # 中轴穿越次数下限（真震荡）
    k7_max_flat: float = 0.99       # 前后半段均值差上限
    k7_inratio: float = 0.0        # 箱体内时间占比下限
    break_box_height: float = 0.12  # （K7 用）箱体高度上限
    plat_touch_top: int = 2         # 箱体上沿至少出现几个波峰
    plat_touch_bot: int = 2         # 箱体下沿（或中线以下）至少来回几次
    plat_bottom_strict: int = 1     # 其中至少几次真踩到箱底（最低价距下沿 1% 内）
    break_box_drift: float = 0.10   # 箱体 40 根内原始收盘净涨跌上限（箱体必须是横的）
    k7_confirm_pct: float = 0.01     # 回踩确认日的最小涨幅（要有向上力度）
    k6_body1: float = 0.02        # 早晨之星第一天：阴线实体 ≥ 2%
    k6_body2: float = 0.015       # 第二天：小实体 ≤ 1.5%（星）
    k6_allow_doji4: bool = False     # 允许 4 根形态：阴 + 星 + 十字 + 阳
    k6_doji_body: float = 0.01      # 第 4 根（十字线）实体上限 |C-O|/C
    k6_doji_gap: float = 0.015      # 十字线开盘距前一日收盘的容差
    k6_shadow_mode: str = "ratio"   # both=长于两者 / min=长于较小者 / ratio=≥比例×较大者
    k6_shadow_ratio: float = 0.70   # ratio 模式的比例
    # 2026-12-06 用户要求：⑤⑦⑩ 三条「影线比例」太严，会漏掉「星线最低价低于左右两根」的真早晨之星。
    # 开启后走双通道：标准通道（⑤⑦⑩ 全中）或 低点替代通道，其余条件照旧。
    k6_low_alt: bool = True
    # full  = ⑤⑦⑩ 全豁免，只看星线最低价；keep5 = 保留 ⑤「前后不破低」，只豁免 ⑦⑩ 下影线长度
    k6_low_alt_mode: str = "full"
    # >0 时替代通道要求星线最低价比左右两根都至少低这个比例（0.02 = 2%），过滤「几乎一样低」的噪声。
    # 2026-12-06 实测档位（清仓净口径）：0 → 4606 条/43.4%；1% → 1908 条/49.7%；
    #   2% → 636 条/56.0%（定档）；2.5% → 370 条/58.4%；3% → 222 条/60.8%。
    # 想完全按「只要低于就行」的字面口径，把它改回 0.0 即可。
    k6_low_alt_eps: float = 0.02
    k7_max_brk: float = 0.030    # K7：突破幅度上限（超过视为冲太猛）
    k7_min_ma60: float = 0.045   # K7：确认日收盘距 MA60 至少 +4.5%
    k7_max_vr: float = 2.00      # K7：确认日量比上限（缩量回踩）
    k6_min_gain: float = 0.0      # 第⑬条：T 日涨幅下限
    k6_min_vr: float = 0.9           # 第⑫条：T 日量比下限（0=不用）
    k6_use_price_band: bool = False  # 第⑩条「不跳开」开关（方案 B 已关闭）
    k6_price_band: float = 0.05     # 若开启，容差 ±5%      # T 的开盘/收盘 与 T-2 的容差（5%）
    k6_body_ratio_min: float = 0.60   # T 实体 ÷ T-2 实体 下限
    k6_body_ratio_max: float = 1.20   # T 实体 ÷ T-2 实体 上限
    k6_shadow_mult: float = 2.0   # T-1 下影线 ≥ 该倍数 × 实体
    k6_pierce: float = 0.667      # 第三天：吃掉第一天实体 ≥ 2/3
    k6_low_band: float = 0.05     # 第三天收盘距 20 日低点 ≤ 5%
    k6_open_gap: float = 0.01     # T-1 开盘价落在 T-2 收盘 ±1% 内
    k6_open_low: float = 0.0     # T-1 开盘比最低价高 ≥ 2%
    k6_vol_shrink: float = 0.0    # 缩量要求（0=不要求，按用户要求已取消）
    k7_relax_pos: float = 0.70       # 小波谷门槛：最低价 ≤ 上沿 − 该系数×箱体高度（0.7=下部30%）
    k7_relaxed_score: int = 70      # 放宽通道的分数门槛（0=不启用）
    break_min_pct: float = 0.02     # 突破幅度下限
    retest_days: int = 5            # 突破后只追踪 N 根 K 线
    retest_band: float = 0.015      # 回踩到位：最低价触及突破位上方该比例以内
    retest_min_bars: int = 252      # 上市满 N 个交易日（≈1 年）才允许平台突破
    k7_cool: int = 5                # 同类信号冷却天数
    retest_max_dd: float = 0.08     # 兼容保留（新口径未使用）
    k7_min_pct: float = 0.0         # 兼容保留（新口径未使用）
    k7_vr_lo: float = 0.0           # 兼容保留（新口径未使用）
    k7_vr_hi: float = 99.0          # 兼容保留（新口径未使用）
    # ---------- 入场（交易制度） ----------
    entry: str = "next_open"        # next_open=次日开盘（A股T+1真实口径）；close=信号日收盘
    gap_skip: float = 0.03          # 次日高开超过该比例则放弃（文档：高开>3%不追）
    limit_skip: bool = True         # 次日一字涨停（买不到）则放弃

# V0：改造前的原始参数档（归档对比用，不再作为默认）
PROFILE_V0 = Profile(
    name="美股-V0",
    market="美股",
    min_bars=60,
    min_price=3.0,
    min_adv=5000000.0,
    min_float_cap=0.0,
    max_float_cap=0.0,
    exclude_st=False,
    gain60_max=0.8,
    big_yang_pct=0.03,
    big_yang_atr_mult=1.5,
    big_yang_body=0.6,
    pierce_body_pct=0.02,
    vol_ratio_lo=1.5,
    vol_ratio_hi=5.0,
    dist_ma60_max=0.2,
    shock_pct=0.08,
    shock_gap=0.05,
    cooldown_days=3,
    entry="next_open",
    gap_skip=0.03,
    limit_skip=False,
)

# ---------------- 排除版参数档（条件归因 + 训练/测试验证后得出） ----------------
# V2“可用版”（现在是默认）：流动性门槛提到 2000 万美元、剔掉 ATR20>4% 的高波动票。
#   信号留存约 57%，30 日胜率 53.81% -> 55.41%，每日约 3.6 只。
PROFILE = replace(
    PROFILE_V0, name="美股",
    min_adv=20_000_000.0,
    atr_max=0.04,
)
PROFILE_V2 = PROFILE

# V3“精选版”：再要求贴近 MA60（≤10%）、60 日涨幅 ≤40%，并剔除高价股（>1000 美元，如 BRK-A）。
# 同时启用 K7「突破-回踩再启动」：突破 60 日新高后回踩 MA10/MA20，再放量收阳站回 MA5。
PROFILE_V3 = replace(
    PROFILE_V2, name="美股-V3",
    # 2026-12-05 用户决定：关闭市场 MA200 闸门（V3/K7/K6 全放开）。
    # 代价已知：整体净胜率 56.87% → 56.15%、净均值 +0.775% → +0.643%，
    # 多出的 830 条为 50.6% / -0.372%。换来弱市不再整月空白。
    use_market_ma=False,
    require_spy=True,
    dist_ma60_max=0.10,
    gain60_max=0.40,
    max_price=1000.0,
    use_retest=True,
    break_win=40,
    plat_max_height=0.10,
    break_min_pct=0.02,
    retest_days=5,
    retest_band=0.015,
    retest_min_bars=252,
    k7_cool=5,
)

PROFILES = {"美股": PROFILE, "美股-V0": PROFILE_V0, "美股-V2": PROFILE_V2,
            "美股-V3": PROFILE_V3}


def get(market=None):
    """按名字取参数档；默认返回当前默认档（V2，含排除项）。"""
    if market in PROFILES:
        return PROFILES[market]
    return PROFILE
