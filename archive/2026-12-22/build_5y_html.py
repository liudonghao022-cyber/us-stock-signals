# -*- coding: utf-8 -*-
"""组装 5 年接口信号看板 dashboard/5y.html。

直接复用原美股看板 dashboard/index.html 的样式与 K 线绘制/鼠标交互代码，
保证走势图、均线、MACD、成交量、持仓窗、止盈止损框、滚轮缩放与拖动行为一致。
"""
import os

BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
SRC = os.path.join(BASE, 'dashboard', 'index.html')
TPL = os.path.join(BASE, 'archive', '2026-12-22', '5y_template.html')
APP = os.path.join(BASE, 'archive', '2026-12-22', '5y_app.js')
OUT = os.path.join(BASE, 'dashboard', '5y.html')

src = open(SRC, encoding='utf-8').read()
tpl = open(TPL, encoding='utf-8').read()
app = open(APP, encoding='utf-8').read()

css = src[src.index('<style>') + 7:src.index('</style>')]
chart_js = src[src.index('const VIEW = {dx:0'):src.index('function selectSignal(')]
bind_js = src[src.index('function bindChart(){'):src.index('const SIM_COLORS =')]

# 原 draw 里的兜底文案改成 5 年看板口径
chart_js = chart_js.replace('请在左侧点另一行', '请在左侧点另一行').replace(
    '或用「打开看板.bat」启动本地服务', '或用 python dashboard/serve.py 启动本地服务')

html = (tpl.replace('/*__CSS__*/', css)
           .replace('/*__CHART_JS__*/', chart_js)
           .replace('/*__BIND_JS__*/', bind_js)
           .replace('/*__APP_JS__*/', app))
open(OUT, 'w', encoding='utf-8').write(html)
print('CSS %d chars, CHART_JS %d chars, BIND_JS %d chars, APP_JS %d chars'
      % (len(css), len(chart_js), len(bind_js), len(app)))
print('输出 →', OUT, '%.1f KB' % (os.path.getsize(OUT) / 1024))
