# -*- coding: utf-8 -*-
"""从 Confluence id 管理文档 HTML 精确解析表格(含 rowspan)，导出 Excel。"""
import re, html
from html.parser import HTMLParser
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

SRC = r"C:\Users\Mr.Liu\AppData\Local\Temp\id_src.html"
s = open(SRC, encoding="utf-8", errors="ignore").read()

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.cur = None
        self.row = None
        self.cell = None
        self.colspan = 1
        self.rowspan = 1
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.cur = []
        elif tag == "tr" and self.cur is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
            self.colspan = int(a.get("colspan", 1))
            self.rowspan = int(a.get("rowspan", 1))
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            txt = re.sub(r"\s+", " ", "".join(self.cell)).strip()
            self.row.append({"txt": txt, "cs": self.colspan, "rs": self.rowspan})
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.cur.append(self.row)
            self.row = None
        elif tag == "table" and self.cur is not None:
            self.tables.append(self.cur)
            self.cur = None
    def handle_data(self, d):
        if self.cell is not None:
            self.cell.append(d)

p = TableParser()
p.feed(s)
print("tables found:", len(p.tables))

def expand(tbl):
    """展开 rowspan/colspan 成规整二维矩阵。"""
    grid = []
    occupied = {}  # (r,c) -> text
    for r, row in enumerate(tbl):
        c = 0
        for cell in row:
            while (r, c) in occupied:
                c += 1
            txt, cs, rs = cell["txt"], cell["cs"], cell["rs"]
            for rr in range(r, r + rs):
                for cc in range(c, c + cs):
                    occupied[(rr, cc)] = txt
            c += cs
    maxr = len(tbl)
    maxc = max((c for (_, c) in occupied), default=0) + 1
    out = [[occupied.get((r, c), "") for c in range(maxc)] for r in range(maxr)]
    return out

tables = [expand(t) for t in p.tables]

# 按表头识别
def classify(t):
    head = " ".join(t[0]) if t else ""
    if "id" in head and "业务" in head and "说明" in head:
        return "dict"
    return "other"

# 找指标规范表(有 ext_screener_*)和四张字典表
norm_tbl = None
for t in tables:
    flat = " ".join(" ".join(r) for r in t)
    if "ext_screener_*" in flat and "ext_metric_*" in flat:
        # 规范表首列是 分类名(选股/扩展指标/异动/统计)，表头非 id/业务
        if not (t and "id" in t[0] and "业务" in t[0]):
            norm_tbl = t
            break

dict_tables = [t for t in tables if classify(t) == "dict"]
print("dict tables:", len(dict_tables), "norm:", bool(norm_tbl))
for i, t in enumerate(dict_tables):
    print("  table", i, "head:", t[0], "rows:", len(t))

# ---- 写 Excel ----
wb = openpyxl.Workbook()
HDR_FILL = PatternFill("solid", fgColor="305496")
HDR_FONT = Font(bold=True, color="FFFFFF", size=11)
ALT_FILL = PatternFill("solid", fgColor="EAF0FA")
WRAP = Alignment(wrap_text=True, vertical="center")
THIN = Side(style="thin", color="B4C6E7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

def write_sheet(ws, rows, widths=None):
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = ws.cell(row=ri + 1, column=ci + 1, value=val)
            cell.border = BORDER
            cell.alignment = WRAP
            if ri == 0:
                cell.fill = HDR_FILL
                cell.font = HDR_FONT
            elif ri % 2 == 0:
                cell.fill = ALT_FILL
    if widths:
        for i, w in enumerate(widths):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
    ws.freeze_panes = "A2"

# Sheet 1: 选股信号（第一张字典表 = 2.1 选股）
if dict_tables:
    ws = wb.active
    ws.title = "选股信号id"
    write_sheet(ws, dict_tables[0], widths=[38, 14, 44, 20, 12, 16])

# Sheet 2: 其余字典表合并（异动/扩展指标/统计）
if len(dict_tables) > 1:
    ws2 = wb.create_sheet("其他指标id-异动扩展统计")
    merged = []
    sec_names = ["异动", "扩展指标", "统计"]
    for k, t in enumerate(dict_tables[1:]):
        sec = sec_names[k] if k < len(sec_names) else f"表{k+2}"
        merged.append([f"===== {sec} ====="] + [""] * (len(t[0]) - 1))
        merged.extend(t)
        merged.append([""] * len(t[0]))
    write_sheet(ws2, merged, widths=[38, 20, 40, 20, 14, 16])

# Sheet 3: 指标命名规范
if norm_tbl:
    ws3 = wb.create_sheet("指标命名规范")
    write_sheet(ws3, norm_tbl, widths=[16, 20, 60, 30])

# Sheet 4: 接口说明（手工整理自两篇文档）
ws4 = wb.create_sheet("接口说明")
api_rows = [
    ["项目", "内容", "说明"],
    ["接口1-选股", "POST /screener/v1/scene_screener", "场景化选股；不传limit默认取最近100条；limit.size最大200"],
    ["接口2-区间选股", "POST /screener/v1/scene_range_screener", "time_range时间跨度最大30天；limit.size最大100"],
    ["yapi文档", "http://yapi.myhexin.com/yapi/service/325537/interface/api/617498", "需登录"],
    ["域名文档", "Confluence《行情接口-扩展行情》pageId=1155911011", "正文已迁移/空；评论提示服务名 ms-ext-hq-zlzj"],
    ["参数-sector", "object 必填; type=block_id,value=BCCE", "BCCE=美股股票+ETF(C191+C3FE)；目前仅支持BCCE"],
    ["参数-sector代码", "type=market_code, value=[{market:'185',code:'AAPL'}]", "按代码筛选"],
    ["参数-screener_id", "string 必填", "选股id，见'选股信号id'表"],
    ["参数-filter", "array 选填", "watchlist自选股过滤 / symbols代码过滤 / distinct去重"],
    ["参数-appends", "array 选填", "index_id数据项id(55=证券名称,199112=涨幅); index_attr(trade_class,time_period)"],
    ["参数-limit", "object 选填", "begin从0开始, size取数大小"],
    ["响应结构", "data.data[]: code,market,time,value(选股自定义数据),appends[]", "status_code=0成功"],
    ["指标字典tangram", "https://fuyao.myhexin.com/tangram-console/#/metric-viewer/viewer", "符合规范的id已维护到此"],
]
write_sheet(ws4, api_rows, widths=[20, 62, 60])

OUT = r"E:\THS OPC\日常对话\运营功能之收费选股指标\美股\output\选股信号id清单.xlsx"
wb.save(OUT)
print("SAVED:", OUT)
