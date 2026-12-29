# -*- coding: utf-8 -*-
"""用新浪财经美股日线接口给 data/bars 补齐缺失交易日（只追加，绝不改历史）。

背景（2026-12-12）：
  - 东财 push2/push2his 被限流，secid_map.json 只覆盖约 7000/13909 只；
  - Yahoo query1/query2 全部返回 403；
  - 新浪 US_MinKService.getDailyK 可直连，且为不复权口径，与本地东财 fqt=0
    完全对齐（实测 MSFT 2026-12-02 的 OHLC 逐位一致，量差 1.7%）。

安全约束（任一不满足即跳过该只，不写文件）：
1. 同日对齐：本地末日当天的 OHLCV 必须与新浪同日一致（价差 <1%、量差 <5%）；
2. 拆股跳变：新增区间内相邻两日 close 比值落在 [0.60,1.70] 之外视为疑似
   拆股/合股，跳过并人工核对（新浪不返回拆股事件，只能靠跳变拦截）；
3. 新行写 adjclose=close —— 与东财 fqt=0 口径一致，避免拼接处假复权跳变；
4. 追加前把原文件整份备份到 archive/2026-12-12/bars_backup_sina/；
5. 幂等：末日已 >= 待补日期的自动跳过，可反复运行。

用法：
  python scripts/_sina_append.py --limit 20 --dry-run
  python scripts/_sina_append.py --workers 8
"""
import argparse
import concurrent.futures as cf
import gzip
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BARS = os.path.join(BASE, "data", "bars")
DAY = time.strftime("%Y-%m-%d")
BACKUP = os.path.join(BASE, "archive", DAY, "bars_backup_sina")
REPORT = os.path.join(BASE, "archive", DAY, "sina_append_report.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SINA_TPL = ("https://stock.finance.sina.com.cn/usstock/api/jsonp.php/"
            "var%20_x=/US_MinKService.getDailyK?symbol={sym}&___qn=3")

PRICE_TOL = 0.01
VOL_TOL = 0.05
JUMP_LO = 0.60   # close 比值下界
JUMP_HI = 1.70   # close 比值上界

_lock = threading.Lock()
STATS = {"ok": 0, "appended": 0, "bars": 0, "nonnew": 0,
         "noalign": 0, "split": 0, "nodata": 0, "fail": 0}
RECS = []


def log(msg):
    with _lock:
        print(msg, flush=True)


def sina_sym(sym):
    """本地 ticker 用 '-'（BRK-B），新浪用 '.'（BRK.B）。"""
    return sym.replace("-", ".")


def fetch(sym, tries=4):
    url = SINA_TPL.format(sym=urllib.parse.quote(sina_sym(sym)))
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": UA,
                              "Referer": "https://finance.sina.com.cn/"})
            with urllib.request.urlopen(req, timeout=40) as r:
                text = r.read().decode("utf-8", "ignore")
            m = re.search(r"var\s+_x\s*=\s*\((.*)\)\s*;", text, re.S)
            if not m:
                raise ValueError("JSONP 回调格式异常")
            doc = json.loads(m.group(1))
            if not isinstance(doc, list):
                raise ValueError("返回非数组")
            return doc
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.0 * (k + 1))
    raise last


def parse(doc):
    rows = {}
    for x in doc:
        try:
            d = x.get("d")
            if not d or len(d) != 10:
                continue
            rows[d] = dict(o=x.get("o"), h=x.get("h"), l=x.get("l"),
                           c=x.get("c"), v=x.get("v"))
        except (AttributeError, TypeError):
            continue
    return rows


def read_local(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        lines = [ln for ln in f.read().strip().split("\n") if ln.strip()]
    if len(lines) < 2:
        return None, None
    return lines, lines[-1].split(",")


def close_enough(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if a == b:
        return True
    if b == 0:
        return False
    return abs(a - b) / abs(b) <= PRICE_TOL


def vol_enough(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    if a == b:
        return True
    if b == 0:
        return a == 0
    return abs(a - b) / abs(b) <= VOL_TOL


def jump_check(lastclose, new_dates, rows):
    """返回首个疑似拆股/合股跳变 (日期, 比值)，否则 None。"""
    prev = float(lastclose or 0)
    for dt in new_dates:
        cur = float(rows[dt]["c"] or 0)
        if prev > 0 and cur > 0:
            ratio = cur / prev
            if not (JUMP_LO <= ratio <= JUMP_HI):
                return dt, ratio
        prev = cur
    return None


def one(sym, dry):
    path = os.path.join(BARS, sym + ".csv.gz")
    lines, lastrow = read_local(path)
    if not lines:
        with _lock:
            STATS["nodata"] += 1
        RECS.append({"sym": sym, "st": "本地文件无效"})
        return 0
    lastdate = lastrow[0]
    try:
        doc = fetch(sym)
    except Exception as e:  # noqa: BLE001
        with _lock:
            STATS["fail"] += 1
        RECS.append({"sym": sym, "st": "抓取失败 " + type(e).__name__})
        return 0
    rows = parse(doc)
    if not rows:
        with _lock:
            STATS["nodata"] += 1
        RECS.append({"sym": sym, "st": "新浪无数据"})
        return 0
    # ① 同日对齐校验
    ref = rows.get(lastdate)
    if not ref:
        with _lock:
            STATS["noalign"] += 1
        RECS.append({"sym": sym, "st": "新浪无 " + lastdate + " 这天"})
        return 0
    for idx, key in ((1, "o"), (2, "h"), (3, "l"), (4, "c")):
        if not close_enough(lastrow[idx], ref[key]):
            with _lock:
                STATS["noalign"] += 1
            RECS.append({"sym": sym,
                         "st": f"{key} 不对齐 本地{lastrow[idx]} vs 新浪{ref[key]}"})
            return 0
    if not vol_enough(lastrow[5], ref["v"]):
        with _lock:
            STATS["noalign"] += 1
        RECS.append({"sym": sym,
                     "st": f"成交量不对齐 本地{lastrow[5]} vs 新浪{ref['v']}"})
        return 0
    # ② 待追加行
    new_dates = sorted(d for d in rows if d > lastdate)
    if not new_dates:
        with _lock:
            STATS["nonnew"] += 1
        RECS.append({"sym": sym, "st": "无新增", "last": lastdate})
        return 0
    # ③ 拆股跳变检测
    jump = jump_check(lastrow[4], new_dates, rows)
    if jump:
        with _lock:
            STATS["split"] += 1
        RECS.append({"sym": sym,
                     "st": f"疑似拆股跳变 {jump[0]} ratio={jump[1]:.3f}",
                     "last": lastdate})
        return 0
    new = []
    for dt in new_dates:
        r = rows[dt]
        new.append("%s,%s,%s,%s,%s,%s,%s" %
                   (dt, r["o"], r["h"], r["l"], r["c"], r["v"], r["c"]))
    if dry:
        with _lock:
            STATS["appended"] += 1
            STATS["bars"] += len(new)
        RECS.append({"sym": sym, "st": "可追加", "last": lastdate,
                     "newdates": new_dates})
        return len(new)
    # ④ 备份 + 追加
    with _lock:
        os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(path, os.path.join(BACKUP, sym + ".csv.gz"))
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write("\n" + "\n".join(new))
    with _lock:
        STATS["ok"] += 1
        STATS["appended"] += 1
        STATS["bars"] += len(new)
    RECS.append({"sym": sym, "st": "已追加", "last": lastdate,
                 "newdates": new_dates})
    return len(new)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    syms = sorted(f[:-7] for f in os.listdir(BARS) if f.endswith(".csv.gz"))
    if a.limit:
        syms = syms[:a.limit]
    mode = "试运行（不写文件）" if a.dry_run else "正式追加"
    print(f"{mode}：待处理 {len(syms)} 只，workers={a.workers}", flush=True)

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(one, s, a.dry_run) for s in syms]
        for i, fu in enumerate(cf.as_completed(futs), 1):
            try:
                fu.result()
            except Exception as e:  # noqa: BLE001
                with _lock:
                    STATS["fail"] += 1
                RECS.append({"sym": "?", "st": f"未捕获异常 {type(e).__name__}: {e}"})
            if i % 200 == 0:
                el = time.time() - t0
                print(f"  {i}/{len(syms)}  已追加 {STATS['appended']} 只 / {STATS['bars']} 根  "
                      f"跳过(不对齐 {STATS['noalign']} / 拆股 {STATS['split']} / "
                      f"无数据 {STATS['nodata']} / 失败 {STATS['fail']})  {el:.0f}s",
                      flush=True)

    print("\n== 汇总 ==")
    for k, v in STATS.items():
        print(f"  {k}: {v}")
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump({"mode": mode, "stats": STATS, "records": RECS}, f,
                  ensure_ascii=False, indent=1)
    print(f"\n明细报告 → {REPORT}")
    if not a.dry_run:
        print(f"原文件备份 → {BACKUP}")


if __name__ == "__main__":
    sys.exit(main())
