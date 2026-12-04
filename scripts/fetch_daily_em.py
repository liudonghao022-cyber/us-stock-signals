# -*- coding: utf-8 -*-
"""用东方财富接口增量抓取美股日线，追加到 data/bars/<代码>.csv.gz。

用法:
  python scripts/fetch_daily_em.py                # 全量增量更新
  python scripts/fetch_daily_em.py --limit 50     # 只跑前 50 只（测试）
  python scripts/fetch_daily_em.py --refresh-map  # 重建 ticker→secid 映射

设计:
  - secid 映射来自东财「美股列表」接口（13,000+ 只），缓存到 data/secid_map.json
  - 每只只取「本地最后一根之后」的数据，通常 1~3 行，很快
  - 追加时不改历史（本地 adjclose 与 close 同值，保持口径一致）
"""
import argparse
import concurrent.futures as cf
import gzip
import io
import json
import os
import sys
import threading
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MAP_FILE = "secid_map.json"
STATS = {"ok": 0, "fail": 0, "bars": 0, "skip": 0, "suspect": 0}
SUSPECT = []
LOCK = threading.Lock()


def norm(t):
    return str(t).upper().replace(".", "-").strip()


def http_json(url, timeout=20, retries=2):
    last = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.3)
    raise last


def build_map(d):
    """从东财 clist 拉全量美股代码，建立 ticker → secid。"""
    out = {}
    page = 1
    while True:
        url = ("https://push2.eastmoney.com/api/qt/clist/get?"
               f"pn={page}&pz=200&po=1&np=1&fltt=2&invt=2&fid=f3&"
               "fs=m:105,m:106,m:107&fields=f12,f13,f14")
        d0 = http_json(url)
        data = d0.get("data") or {}
        rows = data.get("diff") or []
        if not rows:
            break
        for x in rows:
            code, mkt = x.get("f12"), x.get("f13")
            if code and mkt:
                out[norm(code)] = f"{mkt}.{code}"
        total = data.get("total") or 0
        if page * 200 >= total:
            break
        page += 1
    path = os.path.join(d.data, MAP_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"secid 映射已重建：{len(out)} 只 → {path}")
    return out


def load_map(d, refresh=False):
    path = os.path.join(d.data, MAP_FILE)
    if not refresh and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return build_map(d)


def last_date(bars_dir, sym):
    p = os.path.join(bars_dir, sym.replace("/", "_") + ".csv.gz")
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            txt = f.read()
        lines = [ln for ln in txt.strip().split("\n") if ln]
        return lines[-1].split(",")[0], p, lines
    except Exception:  # noqa: BLE001
        return None, p, None


def fetch_kline(secid, beg):
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
           f"secid={secid}&klt=101&fqt=0&beg={beg}&end=20500101"
           "&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58")
    d = http_json(url)
    data = d.get("data") or {}
    return data.get("klines") or []


def one(sym, bars_dir, smap):
    last, path, lines = last_date(bars_dir, sym)
    if not last:
        with LOCK:
            STATS["skip"] += 1
        return 0
    secid = smap.get(norm(sym))
    if not secid:
        with LOCK:
            STATS["skip"] += 1
        return 0
    beg = last.replace("-", "")
    try:
        kl = fetch_kline(secid, beg)
    except Exception:  # noqa: BLE001
        with LOCK:
            STATS["fail"] += 1
        return 0
    # 本地最后一根收盘价（用于识别拆股/数据断层）
    last_close = None
    try:
        last_close = float(lines[-1].split(",")[4])
    except Exception:  # noqa: BLE001
        last_close = None

    new = []
    for k in kl:
        part = k.split(",")
        if len(part) < 6:
            continue
        dt = part[0]
        if dt <= last:
            continue
        o, c, h, l, v = part[1], part[2], part[3], part[4], part[5]
        # 断层保护：首根新价与本地最后价偏离 >25% 认为是拆股/复权口径不一致
        if last_close and not new:
            try:
                r = float(c) / last_close
                if r < 0.75 or r > 1.33:
                    with LOCK:
                        STATS["suspect"] += 1
                        SUSPECT.append(f"{sym}({last_close:.2f}->{float(c):.2f})")
                    return 0
            except Exception:  # noqa: BLE001
                pass
        new.append(f"{dt},{o},{h},{l},{c},{v},{c}")
    if not new:
        with LOCK:
            STATS["ok"] += 1
        return 0
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write("\n" + "\n".join(new))
    with LOCK:
        STATS["ok"] += 1
        STATS["bars"] += len(new)
    return len(new)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--refresh-map", action="store_true")
    a = ap.parse_args()

    d = mdirs("美股", create=True)
    bars_dir = d.bars
    smap = load_map(d, a.refresh_map)

    syms = sorted(f[:-7] for f in os.listdir(bars_dir) if f.endswith(".csv.gz"))
    if a.limit:
        syms = syms[:a.limit]
    print(f"待检查 {len(syms)} 只，workers={a.workers}", flush=True)

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, _ in enumerate(ex.map(lambda s: one(s, bars_dir, smap), syms), 1):
            if i % 200 == 0:
                print(f"  {i}/{len(syms)}  新增 {STATS['bars']} 根  失败 {STATS['fail']}",
                      flush=True)

    print(f"完成：{STATS['ok']} 成功 / {STATS['skip']} 跳过 / {STATS['fail']} 失败 / "
          f"{STATS['suspect']} 疑似拆股跳过，新增 {STATS['bars']} 根，"
          f"耗时 {time.time()-t0:.0f}s")
    if SUSPECT:
        print("  疑似拆股（需人工核对）:", ", ".join(SUSPECT[:10]))


if __name__ == "__main__":
    main()
