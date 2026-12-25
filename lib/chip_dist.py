# -*- coding: utf-8 -*-
"""筹码分布（CYQ 的日线近似）——给单只股票某个信号日算价格-筹码分布与形态指标。

美股没有公开的「流通股本 / 换手率」字段，所以用「成交量按价格分配 + 时间衰减」做代理：
  - 每个交易日把成交量按三角形（low, peak=(H+L+C)/3, high）摊到价格分箱上；
  - 越久的筹码权重越低：w = 0.5 ** (age / HALFLIFE)，默认半衰期 45 个交易日；
  - 回看窗口默认 180 个交易日（约 9 个月）。

价格口径沿用 lib/indicators.py 的约定：O/H/L/C 用 adjclose 比例复权（避免拆股断层），
成交量用原始值（只当权重，拆股对相对分布影响可忽略）。

「显著峰」定义：1% 现价分箱、[1,2,3,2,1] 平滑后，局部极大值且
  - 峰高 ≥ 最大峰 × 12%
  - 显著度 prominence ≥ 总筹码 1%
  - 峰距 < 现价 4% 的合并取筹码多者
"""
import numpy as np

WINDOW = 180        # 回看交易日
HALFLIFE = 45       # 筹码衰减半衰期（交易日）
BIN_PCT = 0.01      # 价格分箱宽度 = 现价 * 1%
PEAK_MIN_PROM = 0.01    # 一个峰至少占总筹码 1% 才算「显著峰」
PEAK_MIN_REL = 0.12     # 峰高 >= 最大峰 * 12%
PEAK_MERGE_PCT = 0.04   # 两个峰距离 < 现价 4% 时合并（取高的）


def _smooth(a, k=(1, 2, 3, 2, 1)):
    w = np.asarray(k, dtype=float)
    w = w / w.sum()
    return np.convolve(a, w, mode="same")


def _local_peaks(s, order=2):
    """返回局部极大值的下标（比左右 order 个 bin 都不低，且右侧严格低）。"""
    n = len(s)
    out = []
    for i in range(order, n - order):
        if s[i] <= 0:
            continue
        left = s[i - order:i]
        right = s[i + 1:i + 1 + order]
        if s[i] >= left.max() and s[i] > right.max():
            out.append(i)
    return out


def _prominence(s, i):
    """峰 i 的显著度：向左/右走到更高峰为止，沿途最低谷；prominence = 峰高 - 较高谷底。"""
    n = len(s)
    hi = s[i]
    left_min = hi
    j = i - 1
    while j >= 0 and s[j] <= hi:
        left_min = min(left_min, s[j])
        j -= 1
    right_min = hi
    j = i + 1
    while j < n and s[j] <= hi:
        right_min = min(right_min, s[j])
        j += 1
    base = max(left_min, right_min)
    return hi - base


def chip_curve(h, l, c, v, idx, window=WINDOW, halflife=HALFLIFE, bin_pct=BIN_PCT,
               ext_ratio=2.0):
    """算 idx 这一天的筹码分布曲线（供 chip_profile 与画图复用）。

    h/l/c/v 是整段复权后的数组（np.ndarray），idx 为信号日在数组中的下标。
    返回 dict(centers, share, sm, P, peaks)；数据不足（< 60 根）返回 None。
    """
    n = len(c)
    start = max(0, idx - window + 1)
    if idx - start + 1 < 60:
        return None

    H = np.asarray(h[start:idx + 1], dtype=float)
    L = np.asarray(l[start:idx + 1], dtype=float)
    C = np.asarray(c[start:idx + 1], dtype=float)
    V = np.asarray(v[start:idx + 1], dtype=float)
    m = len(C)
    if m < 60 or not np.isfinite(C[-1]) or C[-1] <= 0:
        return None
    ok = np.isfinite(H) & np.isfinite(L) & np.isfinite(C) & np.isfinite(V) & (H > 0) & (L > 0)
    if ok.sum() < 60:
        return None

    P = C[-1]
    bw = P * bin_pct
    lo = min(L[ok].min(), P) - ext_ratio * bw
    hi = max(H[ok].max(), P) + ext_ratio * bw
    # 限制分箱数量，极端行情（一年涨 5 倍）下把 bin 放宽
    nbin = int(np.ceil((hi - lo) / bw)) + 1
    if nbin > 500:
        bw = (hi - lo) / 500.0
        nbin = 501
    lo = P - np.floor((P - lo) / bw) * bw - bw
    centers = lo + (np.arange(nbin) + 0.5) * bw

    # 三角形分配：每天把成交量摊到 [low, high] 内的 bins
    peak = (H + L + C) / 3.0
    x = centers[None, :]
    span_l = np.maximum(peak - L, bw * 0.01)[:, None]
    span_r = np.maximum(H - peak, bw * 0.01)[:, None]
    w = np.where(
        x <= peak[:, None],
        (x - L[:, None]) / span_l,
        (H[:, None] - x) / span_r,
    )
    w = np.clip(w, 0.0, None)
    w = np.where(ok[:, None], w, 0.0)
    wsum = w.sum(axis=1, keepdims=True)
    wsum[wsum == 0] = 1.0
    w = w / wsum

    age = np.arange(m - 1, -1, -1, dtype=float)  # 最新一天 age=0
    decay = 0.5 ** (age / halflife)
    chips = (w * (V * decay)[:, None]).sum(axis=0)
    tot = chips.sum()
    if tot <= 0:
        return None
    share = chips / tot
    sm = _smooth(share)
    sm = sm / sm.sum()

    # ---- 显著峰 ----
    raw_peaks = _local_peaks(sm, order=2)
    cand = []
    for i in raw_peaks:
        if sm[i] < PEAK_MIN_REL * sm.max():
            continue
        prom = _prominence(sm, i)
        if prom < PEAK_MIN_PROM:
            continue
        cand.append({"i": i, "p": centers[i], "share": float(sm[i]), "prom": float(prom)})
    # 峰距太近的合并（取筹码更多的那个）
    cand.sort(key=lambda d: -d["share"])
    peaks = []
    for d in cand:
        if all(abs(d["p"] - q["p"]) >= P * PEAK_MERGE_PCT for q in peaks):
            peaks.append(d)
    peaks.sort(key=lambda d: d["p"])
    return {"centers": centers, "share": share, "sm": sm, "P": float(P), "peaks": peaks}


def chip_profile(h, l, c, v, idx, window=WINDOW, halflife=HALFLIFE, bin_pct=BIN_PCT,
                 ext_ratio=2.0):
    """对 idx 这一天算筹码分布指标；数据不足返回 None。"""
    cvd = chip_curve(h, l, c, v, idx, window=window, halflife=halflife,
                     bin_pct=bin_pct, ext_ratio=ext_ratio)
    if cvd is None:
        return None
    centers = cvd["centers"]
    share = cvd["share"]
    P = cvd["P"]
    peaks = cvd["peaks"]
    nbin = len(centers)

    # ---- 分位区间 ----
    cum = np.cumsum(share)

    def q(level):
        j = int(np.searchsorted(cum, level))
        return centers[min(j, nbin - 1)]

    p05, p15, p85, p95 = q(0.05), q(0.15), q(0.85), q(0.95)
    width90 = float((p95 - p05) / P)
    width70 = float((p85 - p15) / P)
    below = float(share[centers <= P].sum())     # 获利盘（现价及以下的筹码）
    hhi = float(np.sum(share ** 2))

    main = max(peaks, key=lambda d: d["share"]) if peaks else None
    main_p = main["p"] if main else P
    main_share = main["share"] if main else float(np.max(share))

    # 主峰距离（现价相对主峰，正=现价在主峰上方）
    main_dist = float(P / main_p - 1.0) if main_p > 0 else 0.0
    # 现价上方最近的显著峰（套牢峰）
    up_peaks = [d for d in peaks if d["p"] > P * 1.005]
    up_near = min(up_peaks, key=lambda d: d["p"] - P) if up_peaks else None
    up_near_dist = float(up_near["p"] / P - 1.0) if up_near else None
    up_near_share = up_near["share"] if up_near else 0.0
    # 峰间最近距离（相邻峰）
    peaks_sorted = sorted(d["p"] for d in peaks)
    nearest_gap = min((b - a for a, b in zip(peaks_sorted, peaks_sorted[1:])), default=None)
    nearest_gap_pct = float(nearest_gap / P) if nearest_gap else None

    return {
        "chip_n_peaks": len(peaks),
        "chip_main_price": float(main_p),  # 复权价口径，仅作相对比较
        "chip_main_share": float(main_share),
        "chip_main_dist": main_dist,
        "chip_width90": width90,
        "chip_width70": width70,
        "chip_below": below,
        "chip_above": 1.0 - below,
        "chip_hhi": hhi,
        "chip_up_near_dist": up_near_dist,
        "chip_up_near_share": float(up_near_share),
        "chip_nearest_gap": nearest_gap_pct,
        "chip_cover90_up": float(P / p95 - 1.0),   # 现价高于 90% 成本上沿多少
        "chip_cover90_dn": float(P / p05 - 1.0),
        "chip_peak_prices": [round(float(d["p"]), 4) for d in peaks],
        "chip_peak_shares": [round(float(d["share"]), 4) for d in peaks],
    }


def calc_for_stock(df, signal_dates, window=WINDOW, halflife=HALFLIFE):
    """对单只股票的多个信号日批量算筹码指标。

    df: pandas DataFrame，含 date/open/high/low/close/volume/adjclose，按日期升序。
    返回 {date_str: dict}
    """
    c = df["adjclose"].astype(float).values
    raw = df["close"].astype(float).values
    f = np.divide(c, raw, out=np.ones_like(c), where=raw != 0)
    f[~np.isfinite(f)] = 1.0
    h = df["high"].astype(float).values * f
    l = df["low"].astype(float).values * f
    v = df["volume"].astype(float).values
    dates = df["date"].astype(str).values
    pos = {d: i for i, d in enumerate(dates)}
    out = {}
    for d in signal_dates:
        i = pos.get(str(d))
        if i is None:
            continue
        r = chip_profile(h, l, c, v, i, window=window, halflife=halflife)
        if r is not None:
            out[str(d)] = r
    return out
