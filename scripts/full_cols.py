# -*- coding: utf-8 -*-
"""全部 47 列默认显示 + 压缩排版 + 图表缩窄/可隐藏。"""
import io

P = "dashboard/index.html"
s = io.open(P, encoding="utf-8").read()

# 1) 默认勾选「显示全部」
s = s.replace('<input type="checkbox" id="hzall" style="width:auto">',
              '<input type="checkbox" id="hzall" style="width:auto" checked>', 1)
s = s.replace('显示全部 31 列（不勾=只显示 0日% + 上面选的持有期）', '显示全部 31 列（默认开）')

# 2) 压缩排版（全表通用）
if "#tbl th,#tbl td{font-size:11px" not in s:
    s = s.replace(".tablewrap{overflow:auto;max-height:calc(100vh - 240px)}",
                  ".tablewrap{overflow:auto;max-height:calc(100vh - 240px)}\n"
                  "#tbl th,#tbl td{font-size:11px;padding:2px 4px;white-space:nowrap}\n"
                  "#tbl td[data-h],#tbl th[data-k^=\"r\"]{min-width:36px;text-align:right}", 1)

# 3) 图表缩窄
s = s.replace(".right{width:min(46vw,680px);", ".right{width:min(36vw,520px);", 1)
if ".right.hide{display:none}" not in s:
    s = s.replace(".right{width:min(36vw,520px);", ".right.hide{display:none}\n.right{width:min(36vw,520px);", 1)

# 4) 「只看表格」按钮
if 'id="tblonly"' not in s:
    s = s.replace('<button id="exp">导出 CSV</button>',
                  '<button id="exp">导出 CSV</button>\n      <button id="tblonly">只看表格</button>', 1)
    if '$("tblonly").onclick' not in s:
        s = s.replace('function syncCols(){',
                      'function initTblOnly(){\n'
                      '  const b=$("tblonly"), r=document.querySelector(".right");\n'
                      '  if(!b||!r) return;\n'
                      '  b.onclick=()=>{ r.classList.toggle("hide"); b.textContent = r.classList.contains("hide") ? "显示图表" : "只看表格"; };\n'
                      '}\n\nfunction syncCols(){', 1)
        s = s.replace("function render(){", "function render(){", 1)

io.open(P, "w", encoding="utf-8").write(s)
print("checked:", 'id="hzall" style="width:auto" checked' in s,
      "css11:", "#tbl th,#tbl td{font-size:11px" in s,
      "btn:", 'id="tblonly"' in s,
      "init:", "function initTblOnly" in s)
