# -*- coding: utf-8 -*-
"""双向校验：每日精选列表 <-> K 线标记。"""
import json, os, re, sys
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DD = os.path.join(BASE, "dashboard", "data")

def load_js(p, var):
    s = open(p, encoding="utf-8").read()
    i = s.index("=") + 1
    return json.loads(s[i:].rstrip().rstrip(";"))

sig = load_js(os.path.join(DD, "signals_daily.js"), "__SIGNALS_DAILY")
want = {}
for r in sig:
    want.setdefault(r["c"], set()).add(r["d"])
print(f"列表 {len(sig)} 条，{len(want)} 只票，{len({r['d'] for r in sig})} 天")

miss_list, miss_mark, nofile = [], [], []
for code, dates in want.items():
    p = os.path.join(DD, "bars", code.replace("/", "_") + ".js")
    if not os.path.exists(p):
        nofile.append(code); continue
    s = open(p, encoding="utf-8").read()
    j = json.loads(s[s.index("=")+1:].rstrip().rstrip(";"))
    k = j["k"]                       # 日期数组
    got = {m["t"] for m in j.get("m", []) if m.get("st") in ("daily", "rebound")}
    for dt in dates:
        if dt not in got:
            miss_list.append((code, dt, dt in k))
    for dt in got:
        if dt not in dates:
            miss_mark.append((code, dt))
print(f"无 K 线文件: {len(nofile)} {nofile[:5]}")
print(f"列表有、标记缺: {len(miss_list)}  （其中日期不在K线窗口内 {sum(1 for x in miss_list if not x[2])}）")
print(miss_list[:10])
print(f"标记有、列表无: {len(miss_mark)} {miss_mark[:10]}")
