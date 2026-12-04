# -*- coding: utf-8 -*-
"""把 D1 接进看板 index.html：下拉选项、数据脚本、三个面板的策略选择。"""
import io
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(BASE, "dashboard", "index.html")
s = io.open(P, encoding="utf-8").read()
n0 = len(s)

REPL = [
    # 1) 主下拉加 D1
    ('<option value="k6">早晨之星（独立）</option>',
     '<option value="k6">早晨之星（独立）</option>\n        <option value="d1">MA60 突破回踩 D1</option>'),
    # 2) 数据脚本
    ('<script src="data/signals_k6.js"></script>',
     '<script src="data/signals_k6.js"></script>\n<script src="data/signals_d1.js"></script>'),
    ('<script src="data/pathstats.js"></script>',
     '<script src="data/pathstats.js"></script>\n<script src="data/pathstats_d1.js"></script>'),
    ('<script src="data/dist.js"></script>',
     '<script src="data/dist.js"></script>\n<script src="data/dist_d1.js"></script>'),
    ('<script src="data/capital.js"></script>',
     '<script src="data/capital.js"></script>\n<script src="data/capital_d1.js"></script>'),
    # 3) 三个面板加策略选择
    ('<h3>资金占用（口径：全部信号（路径A + K7），与上方筛选无关）<span id="caprange"',
     '<h3>资金占用<select id="capStrat" class="stratpick" style="margin-left:8px;font-size:12px;padding:1px 4px">'
     '<option value="v3">V3 全部</option><option value="d1">D1 MA60回踩</option></select>'
     '<span id="caprange"'),
    ('<h3>收益率分布（30 日内最大涨幅 vs 最大跌幅）',
     '<h3>收益率分布<select id="distStrat" class="stratpick" style="margin-left:8px;font-size:12px;padding:1px 4px">'
     '<option value="v3">V3 全部</option><option value="d1">D1 MA60回踩</option></select>'
     '（30 日内最大涨幅 vs 最大跌幅）'),
    ('<h3>持仓路径分位数（口径：全部信号（路径A + K7））</h3>',
     '<h3>持仓路径分位数<select id="pathStrat" class="stratpick" style="margin-left:8px;font-size:12px;padding:1px 4px">'
     '<option value="v3">V3 全部</option><option value="d1">D1 MA60回踩</option></select></h3>'),
    # 4) 渲染函数按选择取数据
    ('function renderCapital(){\n  const c = window.__CAPITAL;',
     'function renderCapital(){\n  const _sel = (document.getElementById("capStrat")||{}).value;\n'
     '  const c = (_sel === "d1" && window.__CAPITAL_D1) ? window.__CAPITAL_D1 : window.__CAPITAL;'),
    ('function renderDist(){\n  const D = window.__DIST;',
     'function renderDist(){\n  const _sel = (document.getElementById("distStrat")||{}).value;\n'
     '  const D = (_sel === "d1" && window.__DIST_D1) ? window.__DIST_D1 : window.__DIST;'),
    ('function renderPathStats(){\n  const ps = window.__PATHSTATS;',
     'function renderPathStats(){\n  const _sel = (document.getElementById("pathStrat")||{}).value;\n'
     '  const ps = (_sel === "d1" && window.__PATHSTATS_D1) ? window.__PATHSTATS_D1 : window.__PATHSTATS;'),
    # 5) 策略切换支持 d1
    ('  const v3 = window.__SIGNALS || [], k6 = window.__SIGNALS_K6 || [];',
     '  const v3 = window.__SIGNALS || [], k6 = window.__SIGNALS_K6 || [], d1s = window.__SIGNALS_D1 || [];'),
    ('  if (mode === "k6") RAW = k6;\n  else if (mode === "k7")',
     '  if (mode === "k6") RAW = k6;\n  else if (mode === "d1") RAW = d1s;\n  else if (mode === "k7")'),
    ('  PATS = (mode === "k6") ? PATS_K6.slice() : ((mode === "k7") ? ["突破回踩"] : PATS_V3.slice());',
     '  PATS = (mode === "k6") ? PATS_K6.slice() : (mode === "d1") ? ["MA60回踩"] : ((mode === "k7") ? ["突破回踩"] : PATS_V3.slice());'),
    ('  $("smin").closest(".f").style.display = (mode === "k6") ? "none" : "";',
     '  $("smin").closest(".f").style.display = (mode === "k6" || mode === "d1") ? "none" : "";'),
    ('    const _pre = (mode==="k6") ? "早晨之星 · " : ((mode==="k7") ? "突破回踩 K7 · " : "V3 多头 · ");',
     '    const _pre = (mode==="k6") ? "早晨之星 · " : ((mode==="d1") ? "D1 MA60回踩 · " : ((mode==="k7") ? "突破回踩 K7 · " : "V3 多头 · "));'),
    ('    dl.href = (mode === "k6") ? "条件说明.html#k6"\n            : (mode === "k7") ? "条件说明.html#k7"\n            : "条件说明.html";',
     '    dl.href = (mode === "k6") ? "条件说明.html#k6"\n            : (mode === "d1") ? "条件说明.html#d1"\n            : (mode === "k7") ? "条件说明.html#k7"\n            : "条件说明.html";'),
    # 6) 面板选择绑定 + 初始化
    ('renderPathStats();\n  renderDist();\n  renderCapital();',
     'renderPathStats();\n  renderDist();\n  renderCapital();\n'
     '  [["capStrat", renderCapital], ["distStrat", renderDist], ["pathStrat", renderPathStats]].forEach(([id, fn]) => {\n'
     '    const el = document.getElementById(id);\n'
     '    if (el) el.addEventListener("change", fn);\n'
     '  });'),
]

miss = 0
for old, new in REPL:
    if old not in s:
        print("[MISS]", old[:60].replace("\n", "\\n"))
        miss += 1
        continue
    s = s.replace(old, new, 1)

io.open(P, "w", encoding="utf-8").write(s)
print(f"patched {len(REPL)-miss}/{len(REPL)}; size {n0} -> {len(s)}")
