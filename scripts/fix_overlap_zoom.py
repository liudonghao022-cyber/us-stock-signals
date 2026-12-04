# -*- coding: utf-8 -*-
"""修表格重影：去掉 sticky 导致的列重叠，第一列省略号收窄；新增表格缩放。"""
import io

P = "dashboard/index.html"
s = io.open(P, encoding="utf-8").read()

# 1) 去掉 sticky（就是它把第二列钉在 104px，压在第一列文字上）
old = ("#tbl th:first-child,#tbl td:first-child{position:sticky;left:0;background:var(--panel);z-index:2}\n"
       "#tbl th:nth-child(2),#tbl td:nth-child(2){position:sticky;left:104px;background:var(--panel);z-index:2}\n"
       "#tbl th:first-child,#tbl th:nth-child(2){z-index:3}")
new = "#tbl .nm{display:inline-block;max-width:112px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:bottom}"
if old in s:
    s = s.replace(old, new)
elif new not in s:
    raise SystemExit("sticky 规则没找到")

# 2) 名称单元格加省略号容器 + hover 显示全名
s = s.replace('<td class="l">${r.n||""}</td><td class="l">${r.c}</td>',
              '<td class="l"><span class="nm" title="${(r.n||"").replace(/"/g,"")}">${r.n||""}</span></td>'
              '<td class="l">${r.c}</td>', 1)

# 3) 缩放控件
if 'id="zoomtbl"' not in s:
    anchor = '  <div class="f"><label>退出规则</label>'
    add = ('  <div class="f"><label>表格缩放</label>\n'
           '    <div style="display:flex;gap:8px;align-items:center">\n'
           '      <input type="range" id="zoomtbl" min="70" max="140" step="5" value="100" style="width:130px">\n'
           '      <span id="zoomVal" style="font-size:12px;color:#6b7280">100%</span></div></div>\n')
    s = s.replace(anchor, add + anchor, 1)

# 4) 缩放逻辑（记忆上次）
if 'id="zoomtbl"' in s and "tblZoom" not in s:
    s = s.replace("  initTblOnly();",
                  "  (function(){\n"
                  "    const z=$(\"zoomtbl\"); if(!z) return;\n"
                  "    const tw=document.querySelector(\".tablewrap\");\n"
                  "    const apply=v=>{ tw.style.zoom=(v/100); $(\"zoomVal\").textContent=v+\"%\";\n"
                  "                     try{ localStorage.setItem(\"tblZoom\", v); }catch(e){} };\n"
                  "    let saved=100; try{ saved=+localStorage.getItem(\"tblZoom\")||100; }catch(e){}\n"
                  "    z.value=saved; apply(saved);\n"
                  "    z.addEventListener(\"input\", ()=>apply(+z.value));\n"
                  "  })();\n"
                  "  initTblOnly();", 1)

io.open(P, "w", encoding="utf-8").write(s)
print("sticky removed:", "position:sticky;left:104px" not in s,
      "nm span:", 'class="nm"' in s,
      "zoom ctl:", 'id="zoomtbl"' in s,
      "zoom js:", "tblZoom" in s)
