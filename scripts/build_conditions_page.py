# -*- coding: utf-8 -*-
"""从「选股条件总表.md」生成 dashboard/条件说明.html。

页面分两大类：
  一、原生策略（7 个）：V3 / K7 / K6 / D1 / D2 / 每日精选 / 弱市反弹
  二、衍生组合（1 个）：高胜率组合（combo）——把上面 7 个信号按优先级排队取前 3

每个 tab 固定四块：① 怎么选股（条件）② 怎么买 ③ 怎么卖（止盈/止损/到期）④ 实测数据。
内容全部从总表各章抓取，单一来源，改条件只改 选股条件总表.md。

用法: python scripts/build_conditions_page.py
"""
import html
import io
import os
import re
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "选股条件总表.md")
OUT = os.path.join(BASE, "dashboard", "条件说明.html")

# (锚点, 导航标签, 总表章节标题前缀, 分组)
TABS = [
    ("read", "代号字典", "0. 先看这一章", "core"),
    ("v3", "V3 多头", "1. V3 多头策略", "native"),
    ("k7", "K7 突破回踩", "2. K7 箱体突破回踩", "native"),
    ("k6", "K6 早晨之星", "3. K6 早晨之星", "native"),
    ("d1", "D1 回踩", "4. D1 · MA60 突破回踩", "native"),
    ("d2", "D2 缠绕", "5. D2 · MA60 缠绕突破", "native"),
    ("daily", "每日精选", "6. 每日精选", "native"),
    ("rebound", "弱市反弹", "7. 弱市反弹", "native"),
    ("combo", "高胜率组合", "8. 高胜率组合", "derived"),
    ("dev", "开发规格", "9. 开发规格", "dev"),
    ("gate", "闸门对比", "附：市场 MA200 闸门开关对比", "dev"),
]

# (分组键, 序号, 分组名, 分组副标题)
GROUPS = [
    ("core", "零", "开始", "代号 / 符号 / 分数 / 口径"),
    ("native", "一", "原生策略", "7 个，各自独立选股"),
    ("derived", "二", "衍生组合", "1 个，只排已有信号"),
    ("dev", "三", "开发规格", "字段 / 引擎 / 资金口径"),
]

# 小节标题映射：md 里的 **xxx** -> 页面上的序号标题
# 小节标题映射：md 里的 **xxx** -> 页面上的小节名（序号按实际出现顺序自动加）
HEAD_MAP = {
    "什么时候选": "怎么选股",
    "低点替代通道（2026-12-06 放开）": "低点替代通道（本次放开）",
    "放开前后对比": "放开前后对比 · 定档依据",
    "怎么排": "怎么排（选股逻辑）",
    "什么时候买": "怎么买",
    "什么时候买 / 卖": "怎么买 · 怎么卖",
    "什么时候卖": "怎么卖（止盈 / 止损 / 到期）",
    "真实数据": "实测数据",
    "评分": "评分 / 分数来源（开发照这个实现）",
    "实现": "实现",
    "箱体识别实现": "箱体识别实现",
    "数据结构": "数据结构（信号字段）",
    "价格口径对照": "价格口径对照（cl / en / tpx 谁是谁）",
    "指标公式": "指标公式",
    "形态判定": "形态判定（K1~K7 / E1~E5）",
    "参数总表": "参数总表（magic number 一处查）",
    "入场引擎": "入场引擎",
    "出场引擎": "出场引擎",
    "资金口径": "资金口径",
    "评分总览": "评分总览",
    "复现命令": "复现命令",
    "一致性校验清单": "一致性校验清单",
}
MARKS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭"

CSS = """
  :root{--bg:#f6f7f9;--panel:#fff;--line:#e3e6ec;--text:#1f2430;--muted:#6b7280;--accent:#2563eb}
  *{box-sizing:border-box}
  html{height:100%;overflow:hidden}
  body{margin:0;background:var(--bg);color:var(--text);height:100vh;overflow:hidden;
       display:flex;flex-direction:column;
       font:14px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
  header{flex:0 0 auto;padding:13px 22px;background:var(--panel);
         border-bottom:1px solid var(--line)}
  h1{margin:0;font-size:17px}
  h1 small{font-weight:400;color:var(--muted);font-size:12px;margin-left:10px}

  /* ── 左侧导航 ───────────────────────────────── */
  .shell{flex:1 1 auto;display:flex;min-height:0;align-items:stretch}
  .side{flex:0 0 246px;overflow-y:auto;overscroll-behavior:contain;
        background:var(--panel);border-right:1px solid var(--line);
        padding:12px 10px 46px}
  .side::-webkit-scrollbar{width:8px}
  .side::-webkit-scrollbar-thumb{background:#d9dee7;border-radius:4px}
  .g{margin:0 0 10px}
  .gh{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:5px 6px 3px 4px;
      font-size:12.5px;color:#374151}
  .gn{flex:0 0 auto;width:17px;height:17px;border-radius:4px;background:#eef2f8;
      color:#556074;font-size:10.5px;line-height:17px;text-align:center;font-weight:700}
  .gh b{font-weight:600;letter-spacing:.2px}
  .gc{font-size:10px;color:#9aa3b2;background:#f2f4f8;border-radius:9px;
      padding:0 6px;line-height:15px;font-weight:600}
  .gh .gs{flex:1 0 100%;padding-left:23px;margin-top:-3px;
          font-size:10.5px;line-height:1.5;color:#a6aebb;font-weight:400}
  .items{display:flex;flex-direction:column;gap:1px;margin-left:9px;padding-left:7px;
         border-left:2px solid #eef1f6}
  .tab{display:flex;align-items:center;gap:7px;width:100%;text-align:left;
       padding:7px 9px 7px 7px;font-size:13.5px;color:#4b5563;background:transparent;
       border:none;border-left:2px solid transparent;border-radius:0 6px 6px 0;
       cursor:pointer;line-height:1.5;
       font-family:inherit;transition:background .12s,color .12s}
  .tab:hover{background:#f5f8fd;color:var(--accent)}
  .tab .n{flex:0 0 auto;min-width:11px;font-size:11px;color:#a8b1c0;
          font-variant-numeric:tabular-nums}
  .tab.on{background:#eff5ff;color:var(--accent);font-weight:600;
          border-left-color:var(--accent)}
  .tab.on .n{color:var(--accent)}
  .tab.derived.on{background:#f6f2ff;color:#7c3aed;border-left-color:#7c3aed}
  .tab.derived.on .n{color:#7c3aed}
  .sfoot{margin:16px 4px 0;padding-top:10px;border-top:1px dashed var(--line);
         font-size:11px;line-height:1.8;color:#a2abb9}
  .sfoot a{color:#8b95a6;text-decoration:none}
  .sfoot a:hover{color:var(--accent)}

  main{flex:1 1 auto;min-width:0;overflow-y:auto;overscroll-behavior:contain;
       padding:18px 26px 80px}
  .wrap{max-width:1040px;margin:0 auto}
  .panel{display:none;background:var(--panel);border:1px solid var(--line);
         border-radius:10px;padding:18px 22px}
  .panel.on{display:block}
  .crumb{font-size:11.5px;color:#8d97a8;letter-spacing:.3px;margin:0 0 1px}
  .crumb b{color:#6b7280;font-weight:600}
  .panel.derived .crumb b{color:#7c3aed}
  h2{font-size:17px;margin:0 0 8px;padding-left:9px;border-left:3px solid var(--accent)}
  .panel.derived h2{border-left-color:#7c3aed}
  h3{font-size:14px;margin:20px 0 6px;color:#111827;padding-bottom:5px;
     border-bottom:1px solid var(--line)}
  p{margin:7px 0}
  .lead{color:#1e3a8a;background:#eef6ff;border:1px solid #bfdbfe;border-radius:8px;
        padding:9px 12px;font-size:13px;margin:0 0 12px}
  .panel.derived .lead{color:#5b21b6;background:#f5f3ff;border-color:#ddd6fe}
  .hint{color:var(--muted);font-size:12.5px;margin:0 0 6px}
  .sub{margin:14px 0 4px;font-size:13.5px;color:#111827}
  .sub2{margin:12px 0 3px;font-size:12.5px;color:#374151;padding-left:2px}
  .sub strong{color:#1e3a8a}
  h3 .hint{font-weight:400}
  .tw{overflow-x:auto;margin:8px 0}
  table{border-collapse:collapse;width:100%;font-size:13px;margin:0}
  th,td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}
  th{background:#fafbfd;font-weight:600;color:#4b5563;white-space:nowrap}
  tr:nth-child(even) td{background:#fcfdff}
  code,.f{font-family:Consolas,"Cascadia Mono",monospace;font-size:12.5px;background:#f6f8fb;
          border:1px solid #e8edf5;border-radius:4px;padding:1px 5px}
  ul,ol{margin:7px 0;padding-left:22px}
  pre.code{background:#0f172a;color:#e2e8f0;border-radius:8px;padding:11px 13px;
           overflow-x:auto;font:12.5px/1.7 Consolas,"Cascadia Mono",monospace;margin:8px 0}
  pre.code code{background:none;border:none;padding:0;color:inherit;font-size:12.5px}
  li{margin:3px 0}
  a{color:var(--accent)}
  .foot{color:var(--muted);font-size:12px;margin-top:16px;border-top:1px dashed var(--line);padding-top:10px}

  /* ── 窄屏：侧栏收到顶部，变成两列小按钮，不再横向滚动 ── */
  @media (max-width:900px){
    html{height:auto;overflow:visible}
    body{height:auto;overflow:visible;display:block}
    .shell{display:block}
    .side{flex:none;border-right:none;border-bottom:1px solid var(--line);
          padding:10px 12px 6px;max-height:none}
    .g{margin-bottom:8px}
    .items{flex-direction:row;flex-wrap:wrap;gap:4px;border-left:none;
           margin-left:0;padding-left:0}
    .tab{width:auto;padding:5px 10px;border:1px solid var(--line);border-left-width:1px;
         background:#fafbfd;font-size:13px;border-radius:6px}
    .tab.on{border-color:transparent}
    main{overflow:visible;overflow-x:hidden;padding:14px 12px 60px}
    body{overflow-x:hidden}
    h1{font-size:15.5px;line-height:1.6}
    h1 small{display:block;margin:5px 0 0;font-size:11.5px}
    .panel{padding:14px 12px}
  }
"""

JS = """
<script>
(function(){
  var tabs=[].slice.call(document.querySelectorAll('.tab'));
  var panels=[].slice.call(document.querySelectorAll('.panel'));
  var scroller=document.querySelector('main');
  function show(key,push){
    var ok=panels.some(function(p){return p.id===key;});
    if(!ok) key=panels[0].id;
    tabs.forEach(function(t){t.classList.toggle('on',t.dataset.key===key);});
    panels.forEach(function(p){p.classList.toggle('on',p.id===key);});
    if(scroller) scroller.scrollTop=0;
    if(push && history.replaceState) history.replaceState(null,'','#'+key);
  }
  tabs.forEach(function(t){t.addEventListener('click',function(){show(t.dataset.key,true);});});
  window.addEventListener('hashchange',function(){show(location.hash.slice(1),false);});
  show(decodeURIComponent(location.hash.slice(1)),false);
})();
</script>
"""


def inline(s):
    """转义 + 行内标记：**粗体**、`代码`、[文字](链接)。"""
    s = html.escape(s, quote=False)
    codes = []

    def hold(m):
        codes.append(m.group(1))
        return "\x01%d\x01" % (len(codes) - 1)

    s = re.sub(r"`([^`]+)`", hold, s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\x01(\d+)\x01",
               lambda m: "<code>" + codes[int(m.group(1))].replace("\\|", "|") + "</code>", s)
    return s.replace("\\|", "|")


def cells(line):
    """按 | 分割表格行，但保护反引号内的 |（绝对值符号）。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    prot = []

    def hold(m):
        prot.append(m.group(0))
        return "\x02%d\x02" % (len(prot) - 1)

    s = re.sub(r"`[^`]*`", hold, s)
    s = s.replace("\\|", "\x03")          # 转义竖线：md 里写 \| 表示单元格内的竖线
    out = []
    for c in s.split("|"):
        c = re.sub(r"\x02(\d+)\x02", lambda m: prot[int(m.group(1))], c)
        out.append(c.replace("\x03", "|").strip())
    return out


def is_sep(line):
    # 允许 --- / :--- / ---: / :---: 四种对齐写法（- 至少 1 个即可）
    return all(re.fullmatch(r":?-+:?", c) for c in cells(line) if c != "")


def render_table(rows):
    body = rows[1:]
    if body and is_sep(body[0]):
        body = body[1:]
    h = '<div class="tw"><table><thead><tr>'  + "".join("<th>" + inline(c) + "</th>" for c in cells(rows[0])) + "</tr></thead><tbody>"
    for r in body:
        h += "<tr>" + "".join("<td>" + inline(c) + "</td>" for c in cells(r)) + "</tr>"
    return h + "</tbody></table></div>"


def parse_sections(md):
    """返回 {章节标题: 正文行列表}。"""
    out = {}
    lines = md.splitlines()
    cur = None
    buf = []
    for line in lines:
        if line.startswith("## "):
            if cur is not None:
                out[cur] = buf
            cur = line[3:].strip()
            buf = []
            continue
        if cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = buf
    return out


def one_liner(quick_lines):
    """从速查表取每个下拉的一句话定位。"""
    res = {}
    for r in quick_lines:
        if not r.lstrip().startswith("|"):
            continue
        cs = cells(r)
        if len(cs) >= 3 and re.fullmatch(r"\d+", cs[0]):
            key = re.search(r"`([^`]+)`", cs[1])
            if key:
                res[key.group(1)] = cs[2]
    return res


def split_blocks(lines):
    """按 **标题** 切块。返回 (lead_lines, [(标题, 括号提示, 正文行)])。"""
    lead, blocks = [], []
    cur_t, cur_hint, buf = None, "", []
    for raw in lines:
        s = raw.strip()
        mh = re.match(r"^(#{3,4})\s+(.+)$", s)
        if mh:
            # ### / #### 子标题：结束上一块，自成一块（级别放进 hint 标记）
            if cur_t is not None:
                blocks.append((cur_t, cur_hint, buf))
            elif any(x.strip() for x in buf):
                lead.extend(x.strip() for x in buf if x.strip())
            cur_t = mh.group(2).strip()
            cur_hint = "@h4" if len(mh.group(1)) >= 4 else "@h3"
            buf = []
            continue
        m = re.match(r"^\*\*(.+?)\*\*\s*(.*)$", s)
        if m:
            if cur_t is not None:
                blocks.append((cur_t, cur_hint, buf))
            elif any(x.strip() for x in buf):
                lead.extend(x.strip() for x in buf if x.strip())
            cur_t = m.group(1).strip()
            rest = m.group(2).strip()
            buf = []
            if rest.startswith("：") or rest.startswith(":"):
                # 标题与正文同一行，如 **什么时候买**：次日开盘买入
                buf.append(rest[1:].strip())
                cur_hint = ""
            else:
                h = re.match(r"^[（(](.*)[）)]$", rest)
                cur_hint = h.group(1) if h else rest
            continue
        buf.append(raw)
    if cur_t is not None:
        blocks.append((cur_t, cur_hint, buf))
    elif any(x.strip() for x in buf):
        lead.extend(x.strip() for x in buf if x.strip())
    return lead, blocks


def render_body(buf):
    """把一块 md 正文渲染成 HTML：表 / 有序列表 / 无序列表 / 段落。"""
    out = []
    i, n = 0, len(buf)
    while i < n:
        s = buf[i].strip()
        if s.startswith("```"):
            i += 1
            code_lines = []
            while i < n and not buf[i].strip().startswith("```"):
                code_lines.append(buf[i])
                i += 1
            i += 1  # 跳过收尾的 ```
            while code_lines and not code_lines[0].strip():
                code_lines.pop(0)
            while code_lines and not code_lines[-1].strip():
                code_lines.pop()
            out.append('<pre class="code"><code>'
                       + html.escape("\n".join(code_lines), quote=False)
                       + "</code></pre>")
            continue
        if s.startswith("|"):
            rows = []
            while i < n and buf[i].strip().startswith("|"):
                rows.append(buf[i])
                i += 1
            out.append(render_table(rows))
            continue
        if s.startswith("- "):
            items = []
            while i < n and buf[i].strip().startswith("- "):
                items.append("<li>" + inline(buf[i].strip()[2:]) + "</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if re.match(r"^\d+\.\s", s):
            items = []
            while i < n and re.match(r"^\d+\.\s", buf[i].strip()):
                items.append("<li>" + inline(re.sub(r"^\d+\.\s*", "", buf[i].strip())) + "</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        if s.startswith("###"):
            lvl = len(s) - len(s.lstrip("#"))
            txt = s[lvl:].strip()
            cls = "sub2" if lvl >= 4 else "sub"
            out.append('<p class="%s"><strong>%s</strong></p>' % (cls, inline(txt)))
            i += 1
            continue
        if s.startswith("> "):
            out.append("<p>" + inline(s[2:].strip()) + "</p>")
            i += 1
            continue
        if s and not re.fullmatch(r"-{3,}", s):
            out.append("<p>" + inline(s) + "</p>")
        i += 1
    return "".join(out)


FOOT_KEYS = ("数据文件", "源码")


def build_panel(key, label, lines, desc, extra_class="", crumb=""):
    lead, blocks = split_blocks(lines)
    parts = ['<section class="panel %s" id="%s">' % (extra_class, key)]
    if crumb:
        parts.append('<div class="crumb">' + crumb + "</div>")
    parts.append("<h2>%s</h2>" % inline(label))
    if desc:
        parts.append('<p class="hint">' + inline(desc) + "</p>")
    if lead:
        clean = [re.sub(r"^>\s*", "", x).strip() for x in lead]
        clean = [x for x in clean if x and not re.fullmatch(r"-{3,}", x)]
        if clean:
            parts.append('<div class="lead">' + "<br>".join(inline(x) for x in clean) + "</div>")
    tail = []
    idx = 0
    for t, hint, buf in blocks:
        if not any(x.strip() for x in buf):
            continue
        if t in HEAD_MAP:
            mark = MARKS[idx] if idx < len(MARKS) else "·"
            idx += 1
            head = mark + " " + HEAD_MAP[t]
            if hint:
                head += ' <span class="hint">（' + inline(hint) + "）</span>"
            parts.append("<h3>" + head + "</h3>")
            parts.append(render_body(buf))
        elif t in FOOT_KEYS:
            # 数据文件 / 源码 等落到结尾小字
            flat = " ".join(x.strip() for x in buf
                            if x.strip() and not re.fullmatch(r"-{3,}", x.strip()))
            if flat:
                tail.append("<b>" + inline(t) + "</b>：" + inline(flat))
        else:
            # 未登记的小节：保留成小标题 + 正常渲染正文（不能拍平，否则表格会散）
            cls = "sub2" if hint == "@h4" else "sub"
            show = "" if hint in ("@h3", "@h4") else hint
            sub = '<p class="%s"><strong>' % cls + inline(t) + "</strong>"
            if show:
                sub += ' <span class="hint">（' + inline(show) + "）</span>"
            parts.append(sub + "</p>")
            parts.append(render_body(buf))
    if tail:
        parts.append('<div class="foot">' + "<br>".join(tail) + "</div>")
    parts.append("</section>")
    return "".join(parts)


def main():
    if not os.path.exists(SRC):
        raise SystemExit("缺少权威来源：%s" % SRC)
    with io.open(SRC, encoding="utf-8") as f:
        md = f.read()
    secs = parse_sections(md)

    quick = []
    for t, ls in secs.items():
        if t.startswith("速查"):
            quick = ls
            break
    onel = one_liner(quick)

    # 组装导航：按分组插入标签
    nav, panels = [], []
    for gkey, gnum, gname, gsub in GROUPS:
        items = [t for t in TABS if t[3] == gkey]
        if not items:
            continue
        badge = ("<span class=\"gc\">%d</span>" % len(items)) if len(items) > 1 else ""
        nav.append('<div class="g"><div class="gh"><span class="gn">%s</span>'
                   '<b>%s</b>%s<span class="gs">%s</span></div><div class="items">'
                   % (gnum, inline(gname), badge, inline(gsub)))
        for i, (key, label, prefix, g) in enumerate(items, 1):
            cls = "tab derived" if g == "derived" else "tab"
            nav.append('<button class="%s" data-key="%s"><span class="n">%d</span>'
                       '<span>%s</span></button>' % (cls, key, i, inline(label)))
            lines = None
            for t, ls in secs.items():
                if t.startswith(prefix):
                    lines = ls
                    break
            if lines is None:
                raise SystemExit("总表缺少章节：%s" % prefix)
            panels.append(build_panel(key, label, lines, onel.get(key, ""),
                                      "derived" if g == "derived" else "",
                                      '%s · <b>%s</b>' % (gnum, inline(gname))))
        nav.append("</div></div>")

    n_native = len([t for t in TABS if t[3] == "native"])
    n_derived = len([t for t in TABS if t[3] == "derived"])
    n_dev = len([t for t in TABS if t[3] == "dev"])
    n_core = len([t for t in TABS if t[3] == "core"])

    parts = [
        "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<title>选股逻辑与条件 · 7 个原生策略 + 1 个衍生组合 + 开发规格</title>\n<style>", CSS, "</style>\n</head>\n<body>",
        "<header><h1>选股逻辑与条件 · %d 个原生策略 + %d 个衍生组合" % (n_native, n_derived),
        "<small>每个 tab：怎么选股 / 怎么买 / 怎么卖 / 实测 / 评分%s · " % (" / 开发规格" if n_dev else ""),
        "<a href=\"index.html\">← 返回信号看板</a> · ",
        time.strftime("%Y-%m-%d %H:%M"), "</small></h1></header>",
        '<div class="shell">',
        '<aside class="side"><nav>' + "".join(nav) + "</nav>",
        '<div class="sfoot">共 %d 节 · 净口径已扣 0.3%% 双边<br>' % len(TABS),
        '<a href="index.html">← 信号看板</a> · <a href="#read">从头读</a></div></aside>',
        "<main><div class=\"wrap\">" + "".join(panels),
        '<div class="foot">权威来源 <code>选股条件总表.md</code>，改条件只改该文件后重跑 '
        "<code>python scripts/build_conditions_page.py</code>。成本口径：净胜率 / 净均值均已扣 0.3% 双边成本。</div>",
        "</div></main>",
        "</div>",
        JS,
        "</body>\n</html>",
    ]
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print("已生成 %s（%d 个 tab：%d 原生 + %d 组合 + %d 规格，%d 字符）"
          % (OUT, len(TABS), n_native, n_derived, n_dev, sum(len(x) for x in parts)))


if __name__ == "__main__":
    main()
