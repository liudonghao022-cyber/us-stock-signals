# -*- coding: utf-8 -*-
"""离线渲染「持仓两层色」核对图（_持仓框示意.png）。

不依赖浏览器：直接读 dashboard/data/bars/<code>.js 的真实 K 线，
按 index.html 里同一套几何/配色画出两种情形：
  左：止盈（赚 → 红）；右：止损（亏 → 绿）。
用途只是肉眼核对配色与两层色止于清仓日，不参与任何回测。

    python scripts\\render_hold_box_mock.py
"""
import json, re, os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BARS = os.path.join(ROOT, "dashboard", "data", "bars")

# 与 dashboard/index.html 一致
C_RED = (220, 38, 38)      # 赚
C_GRN = (22, 163, 74)      # 亏
C_UP, C_DOWN = "#e0483a", "#188a5c"
HOLD_BARS = 30

W, PH = 900, 380           # 单幅
PADL, PADR, PADT, PADB = 14, 66, 34, 30
PRICE_H = PH - PADT - PADB


def load_bars(code):
    t = open(os.path.join(BARS, code + ".js"), encoding="utf-8").read()
    return json.loads(re.search(r"__BARPAYLOAD=(\{.*\})", t, re.S).group(1))["bars"]


def rgba(c, a):
    return (c[0], c[1], c[2], int(round(a * 255)))


def font(size, bold=False):
    for p in (r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def panel(code, entry_date, en, exit_ret, exit_day, way, title, sub):
    bars = load_bars(code)
    ei = next(i for i, b in enumerate(bars) if b[0] == entry_date)
    xi = ei + exit_day if exit_day is not None else -1
    if xi >= len(bars):
        xi = len(bars) - 1
    tpx, slx = en * 1.08, en * 0.85

    i0 = max(0, ei - 6)
    i1 = ei + HOLD_BARS + 8                              # 右侧预留
    n = i1 - i0
    bw = (W - PADL - PADR) / n
    X = lambda i: PADL + (i - i0 + 0.5) * bw

    seg = bars[i0:min(i1, len(bars))]
    lo = min([b[3] for b in seg] + [slx, tpx])
    hi = max([b[2] for b in seg] + [slx, tpx])
    pad = (hi - lo) * .08
    lo, hi = lo - pad, hi + pad
    Y = lambda p: PADT + (hi - p) / (hi - lo) * PRICE_H

    img = Image.new("RGBA", (W, PH), (255, 255, 255, 255))

    # 未来空槽（不透明浅底 + 虚线）
    xF = min(X(min(i1, len(bars)) - 1) + bw / 2, W - PADR - 2)
    d = ImageDraw.Draw(img)
    d.rectangle([xF, PADT, W - PADR, PADT + PRICE_H], fill=(241, 245, 249))
    y = PADT
    while y < PADT + PRICE_H:
        d.line([xF, y, xF, min(y + 5, PADT + PRICE_H)], fill=(148, 163, 184))
        y += 10

    def comp(box, color, alpha, outline=None, oalpha=0.0):
        """半透明填充必须走 overlay + alpha_composite，直接 draw 是覆盖不是混合。"""
        nonlocal img
        ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(ov).rectangle(box, fill=rgba(color, alpha))
        img = Image.alpha_composite(img, ov)
        if outline:
            ov2 = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(ov2).rectangle(box, outline=rgba(outline, oalpha))
            img = Image.alpha_composite(img, ov2)

    # 第 1 层：盈利区（红）/ 亏损区（绿）—— 永远画满 30 个交易日
    xa = X(ei)
    xb = min(W - PADR, X(ei + HOLD_BARS))               # 背色右边界＝第 30 天
    xb2 = min(xb, X(xi)) if xi >= 0 else xb             # 价格色右边界＝清仓日
    yTp, yEn, ySl = Y(tpx), Y(en), Y(slx)
    comp([xa, yTp, xb, yEn], C_RED, .15, C_RED, .38)
    comp([xa, yEn, xb, ySl], C_GRN, .14, C_GRN, .36)

    # 第 2 层：建仓价 ↔ 清仓价（只到清仓日，颜色更深一档）
    curC = en * (1 + exit_ret / 100) if xi >= 0 else bars[-1][4]
    col2 = C_RED if curC >= en else C_GRN
    yP = Y(curC)
    comp([xa, min(yEn, yP), xb2, max(yEn, yP)], col2, .30)

    d = ImageDraw.Draw(img)

    # K 线（红涨绿跌）
    for i in range(i0, min(i1, len(bars))):
        b = bars[i]
        x = X(i)
        col = C_UP if b[4] >= b[1] else C_DOWN
        d.line([x, Y(b[2]), x, Y(b[3])], fill=col, width=1)
        yo, yc = Y(b[1]), Y(b[4])
        d.rectangle([x - bw * .32, min(yo, yc), x + bw * .32, max(yo, yc)], fill=col)

    # 建仓价虚线 + 清仓价实线（标出价格停在哪）+ 建仓/清仓空心圈 + 右边界
    xx = xa
    while xx < xb:
        d.line([xx, yEn, min(xx + 5, xb), yEn], fill=(37, 99, 235), width=1)
        xx += 9
    d.line([xa, yP, xb2, yP], fill=col2, width=2)
    for (px, py) in ((xa, yEn), (xb2, yP)):
        d.ellipse([px - 4.5, py - 4.5, px + 4.5, py + 4.5], fill="white", outline=(42, 98, 255), width=2)
    # 第 30 天虚线（窗口尽头）
    yy = PADT
    while yy < PADT + PRICE_H:
        d.line([xb, yy, xb, min(yy + 4, PADT + PRICE_H)], fill=(148, 163, 184), width=1)
        yy += 8
    # 清仓日实线 + 三角
    d.line([xb2, PADT, xb2, PADT + PRICE_H], fill=(51, 65, 85), width=2)
    d.polygon([(xb2 - 5, PADT), (xb2 + 5, PADT), (xb2, PADT + 7)], fill=(51, 65, 85))

    # 右侧三档价位
    for yy, txt, c in ((Y(tpx), f"{tpx:.2f}", C_RED), (Y(en), f"{en:.2f}", (37, 99, 235)), (Y(slx), f"{slx:.2f}", C_GRN)):
        tw = d.textlength(txt, font=font(11, True)) + 8
        d.rectangle([W - PADR + 1, yy - 7, W - PADR + 1 + tw, yy + 7], fill=c)
        d.text((W - PADR + 5, yy - 7), txt, font=font(11, True), fill="white")

    # 标题 / 备注
    d.text((PADL, 6), title, font=font(15, True), fill="#111827")
    d.text((PADL + d.textlength(title, font=font(15, True)) + 12, 8), sub, font=font(12), fill="#6b7280")
    lab = "持仓窗口预留"
    d.text((W - PADR - d.textlength(lab, font=font(10)) - 4, PADT + 4), lab, font=font(10), fill=(148, 163, 184))
    tag = f"{way} {curC:.2f}（{'+' if exit_ret > 0 else ''}{exit_ret:.1f}%） · 持 {exit_day} 日"
    if exit_ret < 0:
        d.text((PADL, PH - 22), "第 2 层绿色加深带：建仓价 → 清仓价，只画到清仓那天", font=font(11), fill="#16a34a")
    else:
        d.text((PADL, PH - 22), "第 2 层红色加深带：建仓价 → 清仓价，只画到清仓那天", font=font(11), fill="#dc2626")
    d.text((W - PADR - d.textlength(tag, font=font(11)), PH - 22), tag, font=font(11), fill="#334155")
    return img


def main():
    panels = [
        panel("ZTS", "2021-06-15", 173.18, 8.0, 20, "止盈", "ZTS · 止盈",
              "红＝赚；框固定画满 30 天，深红只到第 20 日清仓"),
        panel("ZD", "2021-10-26", 128.35, -15.0, 24, "止损", "ZD · 止损",
              "绿＝亏；框固定画满 30 天，深绿只到第 24 日清仓"),
        panel("DCI", "2024-02-29", 68.52, 4.53, 30, "到期", "DCI · 持满 30 日到期",
              "深浅两层：红背色＝盈利空间，深红＝实际只走出来 +4.5%"),
    ]
    out = Image.new("RGBA", (W, PH * len(panels) + 12 * (len(panels) - 1)), "white")
    for k, im in enumerate(panels):
        y = k * (PH + 12)
        out.paste(im, (0, y))
        if k:
            ImageDraw.Draw(out).line([0, y - 6, W, y - 6], fill="#e5e7eb", width=2)
    p = os.path.join(ROOT, "_持仓框示意.png")
    out.convert("RGB").save(p, quality=95)
    print("saved", p)


if __name__ == "__main__":
    main()
