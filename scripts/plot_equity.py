# -*- coding: utf-8 -*-
"""资金曲线图：三条策略各自 10 万本金、每笔 = 净值 × 1/槽位（复利）。

用法: python scripts/plot_equity.py   （需要 Pillow，用内置 Python 跑）
输出: output/资金曲线.png
"""
import io
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

COLORS = {"V3": (37, 99, 235), "K7": (220, 38, 38), "K6": (22, 163, 74)}
NAMES = {"V3": "V3 多头策略", "K7": "突破回踩 K7", "K6": "早晨之星"}


def main():
    d = mdirs("美股", create=True)
    cur = pd.read_csv(os.path.join(d.output, "资金曲线.csv"), index_col=0)
    met = pd.read_csv(os.path.join(d.output, "资金模拟.csv"))
    info = {r["策略"]: r for _, r in met.iterrows()}

    from PIL import Image, ImageDraw, ImageFont
    W, H = 1360, 760
    img = Image.new("RGB", (W, H), "#ffffff")
    dr = ImageDraw.Draw(img, "RGBA")
    fp = r"C:\Windows\Fonts\msyh.ttc"

    def F(sz):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:  # noqa: BLE001
            return ImageFont.load_default()

    ft, fs, fl, fb = F(26), F(13), F(16), F(14)
    L, R, T, B = 96, 330, 96, 64
    pw, ph = W - L - R, H - T - B

    lo = float(cur.min().min()) * 0.95
    hi = float(cur.max().max()) * 1.03
    n = len(cur)
    dates = list(cur.index)

    def X(i):
        return L + i / (n - 1) * pw

    def Y(v):
        return T + ph - (v - lo) / (hi - lo) * ph

    dr.text((L, 26), "资金曲线：每条策略独立本金 $100,000，每笔 = 净值 × 1/槽位（复利）",
            font=ft, fill="#111827")
    dr.text((L, 62), "槽位由该策略的信号频率决定（月均信号 × 平均持有 ÷ 21）；+8%止盈 / 止损按策略 / 30日到期；市场 MA200 过滤",
            font=fs, fill="#6b7280")

    for g in range(6):
        v = lo + (hi - lo) * g / 5
        y = Y(v)
        dr.line([L, y, L + pw, y], fill="#f0f2f5", width=1)
        dr.text((L - 80, y - 8), f"{v:,.0f}", font=fs, fill="#6b7280")

    dr.line([L, Y(100000), L + pw, Y(100000)], fill="#9ca3af", width=1)
    dr.text((L + 6, Y(100000) - 20), "本金 100,000", font=fs, fill="#6b7280")

    years = {}
    for i, dt in enumerate(dates):
        years.setdefault(str(dt)[:4], i)
    for y4, i in years.items():
        if int(y4) % 3 == 0:
            dr.line([X(i), T + ph, X(i), T + ph + 6], fill="#cbd5e1", width=1)
            dr.text((X(i) - 16, T + ph + 12), y4, font=fs, fill="#6b7280")

    for col in cur.columns:
        c = COLORS.get(col, (100, 100, 100))
        pts = [(X(i), Y(v)) for i, v in enumerate(cur[col].values)]
        dr.line(pts, fill=c, width=2 if col != "V3" else 3)

    # 右侧信息面板
    ly = T + 4
    for col in cur.columns:
        c = COLORS.get(col, (100, 100, 100))
        r = info.get(col)
        end = float(cur[col].iloc[-1])
        dr.line([L + pw + 22, ly + 9, L + pw + 54, ly + 9], fill=c, width=3)
        dr.text((L + pw + 64, ly - 4), NAMES.get(col, col), font=fl, fill="#111827")
        ly += 24
        dr.text((L + pw + 64, ly), f"期末 {end:,.0f}  ({end/1e5-1:+.1%})", font=fb, fill=c)
        ly += 22
        if r is not None:
            dr.text((L + pw + 64, ly),
                    f"年化 {r['年化%']:.2f}%  ·  回撤 {r['最大回撤%']:.1f}%", font=fs, fill="#4b5563")
            ly += 19
            dr.text((L + pw + 64, ly),
                    f"每笔 = 净值 {r['每笔占净值%']:.1f}%  ·  月均 {r['月均信号']:.1f} 次",
                    font=fs, fill="#6b7280")
            ly += 19
        ly += 18

    out = os.path.join(d.output, "资金曲线.png")
    img.save(out)
    print("->", out)


if __name__ == "__main__":
    main()
