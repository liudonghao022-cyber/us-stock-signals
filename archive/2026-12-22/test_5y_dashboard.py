# -*- coding: utf-8 -*-
"""5 年接口信号看板交互自测（Playwright）。

用法：先启动 python dashboard/serve.py --port 8791，再跑本脚本。
"""
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:8791/5y.html'


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(URL, wait_until='domcontentloaded', timeout=60000)
        pg.wait_for_selector('#tb tr[data-c]', timeout=60000)
        print('初始：行数', pg.locator('#tb tr[data-c]').count(),
              '统计', pg.locator('#stats').inner_text().replace('\n', ' | ')[:180])

        # 点击行 → 弹 K 线
        pg.locator('#tb tr[data-c]').first.click()
        pg.wait_for_function('VIEW.marks.length > 0', timeout=30000)
        print('弹窗：display', pg.evaluate("getComputedStyle(document.getElementById('cfloat')).display"),
              'bars', pg.evaluate('VIEW.bars.length'),
              'marks', pg.evaluate('VIEW.marks.length'),
              'active', pg.evaluate('VIEW.active'))
        print('详情：', pg.locator('#cinfo').inner_text().replace('\n', ' | ')[:160])
        pg.screenshot(path='archive/2026-12-22/_5y_test_1to2.png')

        # 上一 / 下一信号
        before = pg.evaluate('VIEW.active')
        pg.locator('#cprev').click()
        after = pg.evaluate('VIEW.active')
        print('上一信号：', before, '->', after)
        pg.locator('#cnext').click()
        print('下一信号：', after, '->', pg.evaluate('VIEW.active'))

        # 缩放 / 全览 / 回到信号
        span0 = pg.evaluate('VIEW.span')
        pg.locator('#czin').click()
        span1 = pg.evaluate('VIEW.span')
        pg.locator('#czout').click()
        pg.locator('#call').click()
        pg.locator('#cfocus').click()
        print('缩放：span', span0, '->', span1, '-> 全览', pg.evaluate("VIEW.span"))
        pg.locator('#cfit').click()
        print('含止盈止损：fitBox', pg.evaluate('VIEW.fitBox'))

        # 切换口径 1:1 → 浮窗自动刷新 → 止盈止损框应变成 -8%
        pg.select_option('#fmode', '1:1')
        pg.wait_for_timeout(600)
        print('切1:1：止损价/建仓价', pg.evaluate('''() => {
            const r = [...CURROW.values()][0]; return r ? (r.slx / r.en - 1).toFixed(4) : 'NA'; }'''))
        print('切1:1统计：', pg.locator('#stats').inner_text().replace('\n', ' | ')[:160])

        # 筛选：策略 + 类别 + 状态
        pg.select_option('#fstrat', label='弱市反弹')
        pg.select_option('#fcls', label='股票 ES')
        pg.wait_for_timeout(200)
        print('筛选弱市反弹+ES：', pg.locator('#pinfo').inner_text(),
              '统计', pg.locator('#stats').inner_text().replace('\n', ' | ')[:120])

        # 关闭浮窗
        pg.keyboard.press('Escape')
        print('Esc 关闭：', pg.evaluate("document.getElementById('cfloat').classList.contains('hide')"))
        print('页面错误：', errs[:5] if errs else '无')
        b.close()


if __name__ == '__main__':
    main()
