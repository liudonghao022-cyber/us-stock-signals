# -*- coding: utf-8 -*-
"""左卡片撑满视口高度，表格内部滚动、分页条贴底，与右侧 K 线齐平。"""
import io

P = "dashboard/index.html"
s = io.open(P, encoding="utf-8").read()

s = s.replace(".left{flex:1;min-width:0}",
              ".left{flex:1;min-width:0;height:calc(100vh - 200px);display:flex;flex-direction:column}", 1)
s = s.replace(".tablewrap{overflow:auto;max-height:calc(100vh - 240px)}",
              ".tablewrap{overflow:auto;flex:1 1 auto;min-height:0}", 1)
if ".left .pager{flex:0 0 auto" not in s:
    s = s.replace(".pager{", ".left .pager{flex:0 0 auto}\n.pager{", 1)

io.open(P, "w", encoding="utf-8").write(s)
print("left:", "calc(100vh - 200px)" in s, "wrap:", "flex:1 1 auto;min-height:0" in s)
