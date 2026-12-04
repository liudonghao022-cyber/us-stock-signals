# -*- coding: utf-8 -*-
"""把看板的持有期列从 13 个扩成 0..30 全 31 个（表头/单元格/筛选/导出）。"""
import io
import re

P = "dashboard/index.html"
s = io.open(P, encoding="utf-8").read()
HS = list(range(0, 31))

# 1) 表头
old_head = "".join('        <th data-k="r%d">%d日%%</th>\n' % (h, h)
                   for h in [0, 1, 5, 8, 10, 12, 15, 18, 20, 22, 25, 28, 30])
new_head = "".join('        <th data-k="r%d">%d日%%</th>\n' % (h, h) for h in HS)
assert old_head in s, "header block not found"
s = s.replace(old_head, new_head)

# 2) 单元格
old_cells = (
    "      <td>${fmtPct(r.r0)}</td><td>${fmtPct(r.r1)}</td><td>${fmtPct(r.r5)}</td><td>${fmtPct(r.r8)}</td><td>${fmtPct(r.r10)}</td>\n"
    "      <td>${fmtPct(r.r12)}</td><td>${fmtPct(r.r15)}</td><td>${fmtPct(r.r18)}</td><td>${fmtPct(r.r20)}</td>\n"
    "      <td>${fmtPct(r.r22)}</td><td>${fmtPct(r.r25)}</td><td>${fmtPct(r.r28)}</td><td>${fmtPct(r.r30)}</td>\n")
assert old_cells in s, "cell block not found"
rows = []
for i in range(0, len(HS), 6):
    rows.append("      " + "".join("<td>${fmtPct(r.r%d)}</td>" % h for h in HS[i:i + 6]))
new_cells = "\n".join(rows) + "\n"
s = s.replace(old_cells, new_cells)

# 3) HZ
old_hz = ('const HZ = {r0:"0日", r1:"1日", r5:"5日", r8:"8日", r10:"10日", r12:"12日", r15:"15日",\n'
          '            r18:"18日", r20:"20日", r22:"22日", r25:"25日", r28:"28日", r30:"30日"};')
assert old_hz in s, "HZ not found"
s = s.replace(old_hz, "const HZ = {" + ", ".join('r%d:"%d日"' % (h, h) for h in HS) + "};")

# 4) 筛选下拉
m = re.search(r'<select id="hsel">.*?</select>', s, re.S)
assert m, "hsel not found"
opts = "".join('<option value="r%d"%s>%d日</option>' % (h, ' selected' if h == 30 else '', h) for h in HS)
s = s[:m.start()] + '<select id="hsel">' + opts + '</select>' + s[m.end():]

# 5) CSV 表头 + 行
old_csv_head = '"0日%","1日%","5日%","8日%","10日%","12日%","15日%","18日%","20日%","22日%","25日%","28日%","30日%",'
assert old_csv_head in s, "csv head not found"
s = s.replace(old_csv_head, ",".join('"%d日%%"' % h for h in HS) + ",")

old_csv_row = "r.r0,r.r1,r.r5,r.r8,r.r10,r.r12,r.r15,r.r18,r.r20,r.r22,r.r25,r.r28,r.r30,"
assert old_csv_row in s, "csv row not found"
s = s.replace(old_csv_row, ",".join("r.r%d" % h for h in HS) + ",")

io.open(P, "w", encoding="utf-8").write(s)
print("ok:", len(HS), "列；文件", len(s))
