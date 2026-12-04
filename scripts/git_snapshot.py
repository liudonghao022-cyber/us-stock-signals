# -*- coding: utf-8 -*-
"""生成 DATA_STATE.md：当前代码跑出来的数据指纹。

用途：代码回滚后，用它确认 output/ 里的数据是不是配套的那一份。
      md5 对不上 = 数据是另一版脚本的产物，必须重跑。

用法：
  python scripts/git_snapshot.py          # 刷新 DATA_STATE.md
  python scripts/git_snapshot.py --check  # 只校验，与 DATA_STATE.md 不一致则退出码 1
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "output")
DASH = os.path.join(BASE, "dashboard", "data")
DOC = os.path.join(BASE, "DATA_STATE.md")

# 关键数据文件（其余 csv 不追踪，避免噪声）
KEYS = [
    "每日精选_最终.csv",
    "每日精选_模型_信号.csv",
    "每日精选_最新.csv",
    "signals_v3.csv",
    "D1_MA60回踩_信号.csv",
    "benchmark_forward.csv",
    "市场状态.csv",
]
# 需要记录行数的
ROWCOUNT = {"每日精选_最终.csv", "每日精选_模型_信号.csv", "signals_v3.csv", "D1_MA60回踩_信号.csv"}


def md5(p, limit=None):
    h = hashlib.md5()
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def rows(p):
    n = 0
    with open(p, "rb") as f:
        for _ in f:
            n += 1
    return max(n - 1, 0)          # 去表头


def last_date(p):
    """取 csv 里出现过的最大日期（行序不一定是时间序，必须扫全表取 max）。"""
    best = ""
    try:
        with open(p, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                for m in re.finditer(r"\d{4}-\d{2}-\d{2}", line):
                    if m.group(0) > best:
                        best = m.group(0)
    except Exception:
        pass
    return best or "?"


def collect():
    info = {}
    for k in KEYS:
        p = os.path.join(OUT, k)
        if not os.path.exists(p):
            info[k] = {"存在": False}
            continue
        d = {"存在": True, "md5": md5(p)[:12], "大小MB": round(os.path.getsize(p) / 1048576, 2)}
        if k in ROWCOUNT:
            d["行数"] = rows(p)
        d["末日期"] = last_date(p)
        info[k] = d

    bi = os.path.join(DASH, "build_info.js")
    if os.path.exists(bi):
        s = io.open(bi, encoding="utf-8").read()
        m = re.search(r"(\d{12,})", s)
        info["build_info"] = {"构建戳": m.group(1) if m else "?"}
    return info


def render(info):
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = ["# 数据状态指纹", "",
         f"生成时间：{now}",
         "",
         "> 由 `scripts/git_snapshot.py` 自动生成，**不要手改**。",
         "> 代码回滚后先跑 `python scripts/git_snapshot.py --check`：",
         "> 全部一致 = 数据与代码配套；不一致 = 数据是另一版脚本的产物，需重跑。",
         "",
         "| 文件 | 行数 | md5 | 末日期 | 大小 |",
         "|---|---|---|---|---|"]
    for k in KEYS:
        d = info.get(k, {})
        if not d.get("存在"):
            L.append(f"| {k} | — | — | — | 缺失 |")
            continue
        L.append(f"| {k} | {d.get('行数', '—')} | `{d['md5']}` | {d['末日期']} | {d['大小MB']} MB |")
    bi = info.get("build_info", {})
    L += ["", f"看板构建戳：`{bi.get('构建戳', '?')}`", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    a = ap.parse_args()

    info = collect()
    if a.check:
        if not os.path.exists(DOC):
            print("！DATA_STATE.md 不存在，先跑一次不带 --check 的")
            return 1
        old = io.open(DOC, encoding="utf-8").read()
        bad = 0
        for k in KEYS:
            d = info.get(k, {})
            if not d.get("存在"):
                print(f"  缺失  {k}")
                bad += 1
                continue
            if f"`{d['md5']}`" not in old:
                print(f"  变了  {k}  md5={d['md5']}  行数={d.get('行数', '—')}")
                bad += 1
        print("全部一致，数据与 DATA_STATE.md 记录的版本配套" if bad == 0
              else f"\n{int(bad)} 个文件与记录不符 → 数据是另一版脚本的产物，需重跑对应脚本")
        return 0 if bad == 0 else 1

    io.open(DOC, "w", encoding="utf-8").write(render(info))
    print(f"已写入 {DOC}")
    for k in KEYS:
        d = info.get(k, {})
        if d.get("存在"):
            print(f"  {k:<28} {d.get('行数', '—'):>7} 行  {d['md5']}  {d['末日期']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
