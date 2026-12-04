# -*- coding: utf-8 -*-
"""从根目录「选股条件总表.md」生成 dashboard/条件说明.html。

单一来源：改条件只改 选股条件总表.md，重跑本脚本即可。
scripts/update_daily.py 的第 63 步会自动调用，页面永远跟总表同步。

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

# 看板深链：index.html 会跳 条件说明.html#v3 / #k7 / #k6 / #d1 / #daily / #d2
ANCHOR_RULES = [
    ("V3 多头策略", "v3"),
    ("K7 箱体突破", "k7"),
    ("K6 早晨之星", "k6"),
    ("D1 ·", "d1"),
    ("D2 ·", "d2"),
    ("每日精选（趋势", "daily"),
    ("弱市反弹（逆势", "rebound"),
    ("出场规则对照", "exit"),
    ("已知偏差与交易成本", "cost"),
    ("旧文档勘误", "errata"),
]
NAV_SHORT = {
    "v3": "V3 多头", "k7": "K7 突破回踩", "k6": "K6 早晨之星",
    "d1": "D1 回踩", "d2": "D2 缠绕", "daily": "每日精选",
    "rebound": "弱市反弹", "exit": "出场规则", "cost": "成本与偏差",
    "errata": "旧文档勘误",
}

CSS = """
  :root{--bg:#f6f7f9;--panel:#fff;--line:#e3e6ec;--text:#1f2430;--muted:#6b7280;
        --accent:#2563eb;--warn:#f59e0b}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font:14px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
  header{padding:16px 24px;background:var(--panel);border-bottom:1px solid var(--line)}
  h1{margin:0;font-size:18px}
  h1 small{font-weight:400;color:var(--muted);font-size:12px;margin-left:10px}
  .nav{display:flex;flex-wrap:wrap;gap:6px;padding:10px 24px;background:var(--panel);
       border-bottom:1px solid var(--line);position:sticky;top:0;z-index:10}
  .nav a{font-size:12.5px;color:var(--muted);text-decoration:none;padding:4px 10px;
         border:1px solid var(--line);border-radius:14px;background:#fafbfd;white-space:nowrap}
  .nav a:hover{color:var(--accent);border-color:var(--accent);background:#eef6ff}
  main{max-width:1080px;margin:0 auto;padding:18px 24px 60px}
  section{background:var(--panel);border:1px solid var(--line);border-radius:10px;
          padding:16px 18px;margin-bottom:16px;scroll-margin-top:64px}
  section.focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(37,99,235,.12)}
  h2{font-size:16px;margin:0 0 12px;padding-left:9px;border-left:3px solid var(--accent)}
  h3{font-size:14px;margin:18px 0 8px;color:#374151}
  p{margin:7px 0}
  table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}
  th,td{border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
  th{background:#fafbfd;font-weight:600;color:#4b5563;white-space:nowrap}
  tr:nth-child(even) td{background:#fcfdff}
  code,.f{font-family:Consolas,"Cascadia Mono",monospace;font-size:12.5px;background:#f6f8fb;
          border:1px solid #e8edf5;border-radius:4px;padding:1px 5px}
  pre{background:#f8fafc;border:1px solid var(--line);border-radius:8px;padding:10px 12px;
      overflow-x:auto;font:12.5px/1.75 Consolas,"Cascadia Mono",monospace;margin:8px 0}
  ul{margin:7px 0;padding-left:22px}
  li{margin:3px 0}
  .note{color:#92400e;background:#fff7e6;border:1px solid #fde68a;border-radius:8px;
        padding:8px 12px;font-size:12.5px;margin:8px 0}
  .intro{color:#1e3a8a;background:#eef6ff;border:1px solid #bfdbfe;border-radius:8px;
         padding:10px 14px;font-size:13px;margin-bottom:16px}
  a{color:var(--accent)}
"""

JS = """
<script>
(function(){
  function focus(){
    var h = decodeURIComponent(location.hash.slice(1));
    if(!h) return;
    document.querySelectorAll('section.focus').forEach(function(e){e.classList.remove('focus')});
    var el = document.getElementById(h);
    if(el){ el.classList.add('focus'); el.scrollIntoView({block:'start'}); }
  }
  focus();
  window.addEventListener('hashchange', focus);
})();
</script>
"""


def anchor_for(title, used):
    for key, aid in ANCHOR_RULES:
        if key in title and aid not in used:
            return aid
    base = "sec" + str(len(used) + 1)
    used.add(base)
    return base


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
               lambda m: "<code>" + codes[int(m.group(1))] + "</code>", s)
    return s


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
    out = []
    for c in s.split("|"):
        c = re.sub(r"\x02(\d+)\x02", lambda m: prot[int(m.group(1))], c)
        out.append(c.strip())
    return out


def is_sep(line):
    return all(re.fullmatch(r":?-{2,}:?", c) for c in cells(line) if c != "")


def render_table(rows):
    body = rows[1:]
    if body and is_sep(body[0]):
        body = body[1:]
    h = "<table><thead><tr>" + "".join("<th>" + inline(c) + "</th>" for c in cells(rows[0])) + "</tr></thead><tbody>"
    for r in body:
        h += "<tr>" + "".join("<td>" + inline(c) + "</td>" for c in cells(r)) + "</tr>"
    return h + "</tbody></table>"


def convert(md):
    lines = md.splitlines()
    sections = []
    intro = []
    title = None
    anchor_id = None
    body = []
    used = set()
    i, n = 0, len(lines)

    while i < n:
        line = lines[i]
        target = intro if title is None else body

        if line.startswith("# "):
            i += 1
            continue
        if line.startswith("## "):
            if title is not None:
                sections.append((title, anchor_id, "".join(body)))
            title = line[3:].strip()
            anchor_id = anchor_for(title, used)
            used.add(anchor_id)
            body = []
            i += 1
            continue
        if line.startswith("### "):
            target.append("<h3>" + inline(line[4:].strip()) + "</h3>")
            i += 1
            continue
        if re.fullmatch(r"-{3,}", line.strip()) or line.strip() == "":
            i += 1
            continue
        if line.lstrip().startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].lstrip().startswith("```"):
                buf.append(html.escape(lines[i], quote=False))
                i += 1
            i += 1
            target.append("<pre>" + "\n".join(buf) + "</pre>")
            continue
        if line.lstrip().startswith("> "):
            buf = []
            while i < n and lines[i].lstrip().startswith("> "):
                buf.append(inline(lines[i].lstrip()[2:].strip()))
                i += 1
            target.append("<div class=\"note\">" + "<br>".join(buf) + "</div>")
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            target.append(render_table(rows))
            continue
        if line.lstrip().startswith("- "):
            items = []
            while i < n and lines[i].lstrip().startswith("- "):
                items.append("<li>" + inline(lines[i].lstrip()[2:].strip()) + "</li>")
                i += 1
            target.append("<ul>" + "".join(items) + "</ul>")
            continue
        target.append("<p>" + inline(line.strip()) + "</p>")
        i += 1

    if title is not None:
        sections.append((title, anchor_id, "".join(body)))
    return "".join(intro), sections


def short_label(title, aid):
    if aid in NAV_SHORT:
        return NAV_SHORT[aid]
    return re.sub(r"^\d+\.\s*", "", title)


def main():
    if not os.path.exists(SRC):
        raise SystemExit("缺少权威来源：%s" % SRC)
    with io.open(SRC, encoding="utf-8") as f:
        md = f.read()
    intro, sections = convert(md)

    nav = ['<nav class="nav"><a href="#top">总览</a>']
    for t, a, _ in sections:
        nav.append('<a href="#%s">%s</a>' % (a, inline(short_label(t, a))))
    nav.append("</nav>")

    parts = [
        "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<title>美股 选股条件总表</title>\n<style>", CSS, "</style>\n</head>\n<body>",
        "<header id=\"top\"><h1>美股 选股条件总表",
        "<small><a href=\"index.html\">← 返回信号看板</a> · 由 <code>选股条件总表.md</code> 自动生成 · ",
        time.strftime("%Y-%m-%d %H:%M"), "</small></h1></header>",
        "".join(nav),
        "<main>",
        "<div class=\"intro\">" + intro + "</div>",
    ]
    for t, a, h in sections:
        parts.append('<section id="%s"><h2>%s</h2>%s</section>' % (a, inline(t), h))
    parts.append("</main>")
    parts.append(JS)
    parts.append("</body>\n</html>")

    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print("已生成 %s（%d 个章节，%d 字符）" % (OUT, len(sections), sum(len(x) for x in parts)))


if __name__ == "__main__":
    main()
