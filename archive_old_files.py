# -*- coding: utf-8 -*-
"""把不再使用的文件归档到 archive/ 下，保留当前流水线所需文件。

分类：
  archive/旧版本数据/   v0/v1 信号、旧版回测结果
  archive/中间数据/     实验结果、被取代的 CSV
  archive/一次性脚本/   诊断/实验脚本
  archive/备份/         index.html 备份、临时探针
  archive/日志/         运行日志
"""
import os
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "output")
ARC = os.path.join(BASE, "archive")

MOVES = {
    "旧版本数据": [
        ("output", "signals_v1.csv"),
        ("output", "signals_v3_k7.csv"),
        ("output", "全部信号_V0.csv"),
        ("output", "全部信号_V3.csv"),
        ("output", "全部信号.csv"),
        ("output", "信号标记.csv"),
        ("output", "回测结果_V0.xlsx"),
        ("output", "回测结果_V3.xlsx"),
        ("output", "回测报告_V0.md"),
        ("output", "回测报告_V3.md"),
        ("output", "每日明细_V3.csv"),
        ("output", "每日股单_前5_V0.csv"),
        ("output", "每日股单_前5_V3.csv"),
        ("output", "每日股单_前5.csv"),
        ("output", "排除后信号.csv"),
        ("output", "归因累积.pkl"),
    ],
    "中间数据": [
        ("output", "_signals_unfiltered.csv"),
        ("output", "信号退出明细_NoTP.csv"),
        ("output", "信号退出明细_TP10.csv"),
        ("output", "信号退出明细_UF.csv"),
        ("output", "市场状态_ew.csv"),
        ("output", "市场状态_spy.csv"),
        ("output", "资金曲线_仓位对比.csv"),
        ("output", "仓位规则对比.csv"),
        ("output", "提收益方案对比.csv"),
        ("output", "MA200口径对比.csv"),
    ],
    "一次性脚本": [
        ("scripts", "attribution.py"),
        ("scripts", "diag_bias.py"),
        ("scripts", "diag_position.py"),
        ("scripts", "diag_signal_pos.py"),
        ("scripts", "exclusion_test.py"),
        ("scripts", "exclusion_variants.py"),
        ("scripts", "funnel.py"),
        ("scripts", "gen_formula_doc.py"),
        ("scripts", "k6_only.py"),
        ("scripts", "verify_signal.py"),
        ("scripts", "variant_scan.py"),
        ("scripts", "sizing_scan.py"),
        ("scripts", "ma200_compare.py"),
        ("scripts", "all_signals_sim.py"),
        ("", "sync_docs.py"),
        ("", "fix_dist_panel.py"),
        ("", "test_linkage.py"),
    ],
    "备份": [
        ("dashboard", "index.html.bak"),
        ("dashboard", "index.html.bak2"),
        ("", "_refs.py"),
        ("", "_probe.py"),
    ],
}

moved, missing = 0, 0
for cat, items in MOVES.items():
    dst_dir = os.path.join(ARC, cat)
    os.makedirs(dst_dir, exist_ok=True)
    for sub, name in items:
        src = os.path.join(BASE, sub, name) if sub else os.path.join(BASE, name)
        if not os.path.exists(src):
            missing += 1
            continue
        dst = os.path.join(dst_dir, name)
        if os.path.exists(dst):
            os.remove(dst)
        shutil.move(src, dst)
        moved += 1
        print(f"  移动 {os.path.join(sub, name) if sub else name} → archive/{cat}/")

# 日志
logs_src = os.path.join(BASE, "logs")
logs_dst = os.path.join(ARC, "日志")
if os.path.isdir(logs_src):
    os.makedirs(logs_dst, exist_ok=True)
    n = 0
    for f in os.listdir(logs_src):
        p = os.path.join(logs_src, f)
        if os.path.isfile(p):
            shutil.move(p, os.path.join(logs_dst, f))
            n += 1
    os.rmdir(logs_src)
    print(f"  移动 {n} 个日志 → archive/日志/")

print(f"\n完成：移动 {moved} 个文件，{missing} 个不存在")
