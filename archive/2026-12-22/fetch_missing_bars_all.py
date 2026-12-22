# -*- coding: utf-8 -*-
"""补抓 signals_all.csv 中本地 bars 全缺的标的（新浪日线，不复权口径，与 data/bars 一致）。"""
import sys, os, csv, gzip, collections, concurrent.futures as cf
BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import _sina_append as m

SRC = os.path.join(BASE, 'archive', '2026-12-22', 'signals_all.csv')
BARSDIR = os.path.join(BASE, 'data', 'bars')
TMP = os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')
os.makedirs(TMP, exist_ok=True)

rows = [r for r in csv.DictReader(open(SRC, encoding='utf-8-sig')) if r['status'] == 'SELECTED']
ex = set(f[:-7] for f in os.listdir(BARSDIR) if f.endswith('.csv.gz'))
tm = set(f[:-7] for f in os.listdir(TMP) if f.endswith('.csv.gz'))
need = sorted({r['symbol'].split(':')[-1] for r in rows} - ex - tm)
print('需补抓标的', len(need), flush=True)


def one(t):
    try:
        doc = m.fetch(t, 4)
        d = m.parse(doc)
        if not d:
            return 'nodata'
        with gzip.open(os.path.join(TMP, t + '.csv.gz'), 'wt', encoding='utf-8') as f:
            f.write('date,open,high,low,close,volume,adjclose\n')
            for dt in sorted(d):
                x = d[dt]
                f.write(f"{dt},{x['o']},{x['h']},{x['l']},{x['c']},{x['v']},{x['c']}\n")
        return 'ok'
    except Exception:
        return 'fail'


c = collections.Counter()
with cf.ThreadPoolExecutor(max_workers=6) as ex2:
    for i, r in enumerate(ex2.map(one, need), 1):
        c[r] += 1
        if i % 100 == 0:
            print(f'进度 {i}/{len(need)} {dict(c)}', flush=True)
print('完成', dict(c), flush=True)
