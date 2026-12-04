# -*- coding: utf-8 -*-
"""看板列太多：默认只显示「0日% + 当前选中持有期」，可勾选显示全部 31 列。"""
import io
import re

P = "dashboard/index.html"
s = io.open(P, encoding="utf-8").read()

# 1) 单元格加 data-h，便于按列隐藏
s = re.sub(r'<td>\$\{fmtPct\(r\.r(\d+)\)\}</td>',
           lambda m: '<td data-h="%s">${fmtPct(r.r%s)}</td>' % (m.group(1), m.group(1)), s)

# 2) CSS
if "#tbl.compact" not in s:
    s = s.replace(".tablewrap{overflow:auto;max-height:calc(100vh - 240px)}",
                  ".tablewrap{overflow:auto;max-height:calc(100vh - 240px)}\n"
                  "#tbl.compact th[data-k^=\"r\"]:not(.keep),#tbl.compact td[data-h]:not(.keep){display:none}\n"
                  "#tbl th:first-child,#tbl td:first-child{position:sticky;left:0;background:var(--panel);z-index:2}\n"
                  "#tbl th:nth-child(2),#tbl td:nth-child(2){position:sticky;left:104px;background:var(--panel);z-index:2}\n"
                  "#tbl th:first-child,#tbl th:nth-child(2){z-index:3}")

# 3) 勾选框
if 'id="hzall"' not in s:
    anchor = '''  <div class="f"><label>退出规则</label>'''
    add = '''  <div class="f"><label>持有期列</label>
    <label style="display:flex;align-items:center;gap:6px;font-size:13px;color:#374151;height:31px">
      <input type="checkbox" id="hzall" style="width:auto"> <span>显示全部 31 列（不勾=只显示 0日% + 上面选的持有期）</span></label></div>
'''
    s = s.replace(anchor, add + anchor, 1)

# 4) syncCols + 在 render 末尾调用
if "function syncCols()" not in s:
    s = s.replace("function render(){",
                  "function syncCols(){\n"
                  "  const all = $(\"hzall\").checked, cur = $(\"hsel\").value;\n"
                  "  $(\"tbl\").classList.toggle(\"compact\", !all);\n"
                  "  document.querySelectorAll('#tbl th[data-k^=\"r\"]').forEach(th => {\n"
                  "    th.classList.toggle(\"keep\", th.dataset.k === cur || th.dataset.k === \"r0\");\n"
                  "  });\n"
                  "  document.querySelectorAll('#tbl td[data-h]').forEach(td => {\n"
                  "    const k = \"r\" + td.dataset.h;\n"
                  "    td.classList.toggle(\"keep\", k === cur || td.dataset.h === \"0\");\n"
                  "  });\n"
                  "}\n\nfunction render(){", 1)
    s = s.replace("      loadChart(tr.dataset.c, tr.dataset.d);\n    };\n  });\n}",
                  "      loadChart(tr.dataset.c, tr.dataset.d);\n    };\n  });\n  syncCols();\n}", 1)

io.open(P, "w", encoding="utf-8").write(s)
print("ok, data-h:", s.count("data-h="), "syncCols:", "function syncCols()" in s, "hzall:", 'id="hzall"' in s)
