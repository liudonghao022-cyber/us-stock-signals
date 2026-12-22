# -*- coding: utf-8 -*-
"""补抓 signals_2026.csv 中本地 bars 缺失的标的（新浪日线，与本地不复权口径一致）。"""
import sys, os, csv, gzip, collections, concurrent.futures as cf
BASE = r'E:\THS OPC\日常对话\运营功能之收费选股指标\美股'
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import _sina_append as m

SRC = r'C:\Users\Mr.Liu\WorkBuddy\2026-12-05-15-35-17\signals_2026.csv'
BARSDIR = os.path.join(BASE, 'data', 'bars')
TMP = os.path.join(BASE, 'archive', '2026-12-22', 'tmp_bars')
os.makedirs(TMP, exist_ok=True)

rows = [r for r in csv.DictReader(open(SRC, encoding='utf-8-sig')) if r['status'] == 'SELECTED']
ex = set(f[:-7] for f in os.listdir(BARSDIR) if f.endswith('.csv.gz'))
need = sorted({r['symbol'].split(':')[-1] for r in rows if r['symbol'].split(':')[-1] not in ex}
              - {f[:-7] for f in os.listdir(TMP) if f.endswith('.csv.gz')})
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
        if i % 200 == 0:
            print(f'进度 {i}/{len(need)} {dict(c)}', flush=True)
print('完成', dict(c), flush=True)
