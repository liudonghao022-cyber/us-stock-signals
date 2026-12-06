# -*- coding: utf-8 -*-
"""美股 股票池抓取（本项目专用）-> ../data/universe.csv"""
import json
import os
import re
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
}


def http_get(url, timeout=60, retry=3, referer=None):
    last = None
    for i in range(retry):
        try:
            h = dict(UA)
            if referer:
                h["Referer"] = referer
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.2 * (i + 1))
    raise last


def main():
    rows = []
    doc = json.loads(http_get("https://www.sec.gov/files/company_tickers_exchange.json").decode("utf-8", "ignore"))
    idx = {f: i for i, f in enumerate(doc["fields"])}
    bad = re.compile(r"[^A-Za-z0-9\-\.]")
    seen = set()
    for row in doc["data"]:
        tick = str(row[idx["ticker"]]).strip()
        exc = str(row[idx["exchange"]]).strip()
        name = str(row[idx["name"]]).strip()
        if not tick or bad.search(tick):
            continue
        if exc not in ("NYSE", "Nasdaq", "NYSE American", "NYSEArca", "Cboe BZX",
                       "Nasdaq Global", "Nasdaq Capital"):
            continue
        sym = tick.replace(".", "-").upper()
        if sym in seen:
            continue
        seen.add(sym)
        rows.append({"symbol": sym, "ticker": tick, "name": name, "board": exc})
    d = mdirs(create=True)
    with open(d.universe, "w", encoding="utf-8-sig", newline="") as f:
        f.write("symbol,ticker,name,market,board\n")
        for r in rows:
            nm = r["name"].replace(",", " ").replace('"', "")
            f.write(f'{r["symbol"]},{r["ticker"]},"{nm}",美股,{r["board"]}\n')
    print(f"写入 {d.universe} 共 {len(rows)} 行")
    from collections import Counter
    print(Counter(r["board"] for r in rows))


if __name__ == "__main__":
    main()
