# -*- coding: utf-8 -*-
"""拉取 AInvest 策略广场「美股八策略历史信号」全量明细。

接口文档: https://openapi.apipost.net/swagger/v3/75b134dca872000?locale=zh-cn
鉴权: extquote.ainvest.com 的 strategy-square 网关要求 AInvest 登录态 cookie。
      未登录时访问 www.ainvest.com 首页会签发匿名访客 cookie（userid/sessionid/sess_tk 等），
      带这套 cookie 即可通过网关（响应头 X-Stargate-Auth-Status: AUTH_OK）。

用法:
    python scripts/fetch_ainvest_signals.py --start 2021-01-04 --end 2026-12-28 \
        --out output/ainvest_us_signals.csv
"""
import argparse
import csv
import http.cookiejar
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://extquote.ainvest.com/strategy-square/api/strategy-marketplace/us-signals"
HOME = "https://www.ainvest.com/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
FIELDS = [
    "strategyCode", "symbol", "securityType", "source", "marketState", "status",
    "positionStatus", "entryWay", "exitReason", "signalDate", "entryDate",
    "exitDate", "lastCheckedDate", "hit", "selected", "rank", "comboRank",
    "holdingDays", "maxHoldingDays", "isProfit", "signalTakeProfitPct",
    "signalStopLossPct", "takeProfitPct", "stopLossPct", "returnPct", "score",
]


def make_opener():
    ctx = ssl._create_unverified_context()
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        urllib.request.HTTPCookieProcessor(cj),
    )
    opener.addheaders = [("User-Agent", UA)]
    return opener


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-01-04")
    ap.add_argument("--end", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="output/ainvest_us_signals.csv")
    ap.add_argument("--page-size", type=int, default=200)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-pages", type=int, default=0, help="0=全部")
    args = ap.parse_args()

    opener = make_opener()
    # 1) 拿匿名访客 cookie
    with opener.open(HOME, timeout=30) as r:
        r.read(100)
    cj = None
    for h in opener.handlers:
        if hasattr(h, "cookiejar"):
            cj = h.cookiejar
    print("cookies:", sorted(c.name for c in cj) if cj else [], flush=True)

    def fetch(params):
        url = BASE + "?" + urllib.parse.urlencode(params)
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={
                    "Accept": "application/json",
                    "Origin": "https://www.ainvest.com",
                    "Referer": "https://www.ainvest.com/",
                })
                with opener.open(req, timeout=40) as r:
                    return json.loads(r.read())
            except Exception as e:
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))

    p0 = {"startDate": args.start, "endDate": args.end, "page": 1, "pageSize": args.page_size}
    first = fetch(p0)
    data = first["data"]
    total = data["total"]
    n_pages = (total + args.page_size - 1) // args.page_size
    if args.max_pages:
        n_pages = min(n_pages, args.max_pages)
    print(f"total={total} pages={n_pages} scope={data.get('scope')}", flush=True)

    pages = {1: data["items"]}
    t0 = time.time()

    def job(pg):
        r = fetch({**p0, "page": pg})
        return pg, r["data"].get("items", [])

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for pg, items in ex.map(job, range(2, n_pages + 1)):
            pages[pg] = items
            if pg % 50 == 0:
                print(f"  fetched {pg}/{n_pages} ({time.time()-t0:.0f}s)", flush=True)

    rows = []
    for pg in range(1, n_pages + 1):
        rows.extend(pages.get(pg, []))
    print(f"got {len(rows)} rows, {time.time()-t0:.0f}s", flush=True)

    import os
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in FIELDS})
    print("saved", args.out, flush=True)


if __name__ == "__main__":
    main()
