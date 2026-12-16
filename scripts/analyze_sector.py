"""按行业分析各策略信号的成功率与收益。
输入: 行业映射(自动下载/缓存) + dashboard/data/signals*.js
输出: output/行业分析_各策略.csv, 控制台摘要
口径: 净胜率 = (ex - 0.3%) > 0 占比; 净均值 = mean(ex - 0.3)

行业源: adanos-software/free-ticker-database (github raw, tickers.csv 的 stock_sector=GICS)
用法: python scripts/analyze_sector.py
"""
import csv, json, os, sys, ssl, urllib.request
from collections import defaultdict

FEE = 0.3  # 双边成本 0.3 个百分点（ex 已是百分数）
SECTOR_CSV = 'data/ref/tickers_global.csv'  # 缓存；data/ 被 gitignore，缺失时自动下载
SECTOR_URL = ('https://raw.githubusercontent.com/adanos-software/'
              'free-ticker-database/main/data/tickers.csv')

# GICS 11 行业中文名
SEC_CN = {
    'Financials': '金融', 'Health Care': '医疗保健', 'Industrials': '工业',
    'Information Technology': '信息技术', 'Consumer Discretionary': '可选消费',
    'Materials': '原材料', 'Consumer Staples': '日常消费',
    'Communication Services': '通信服务', 'Energy': '能源',
    'Real Estate': '房地产', 'Utilities': '公用事业',
}


def ensure_sector_csv():
    """行业映射缓存不存在则自动下载（6.9MB，一次即可）。"""
    if os.path.exists(SECTOR_CSV) and os.path.getsize(SECTOR_CSV) > 1_000_000:
        return
    print(f'行业映射缓存不存在，从 GitHub 下载 -> {SECTOR_CSV}', file=sys.stderr)
    os.makedirs(os.path.dirname(SECTOR_CSV), exist_ok=True)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(SECTOR_URL, headers={'User-Agent': 'Mozilla/5.0'})
    data = urllib.request.urlopen(req, timeout=90, context=ctx).read()
    with open(SECTOR_CSV, 'wb') as f:
        f.write(data)
    print(f'下载完成 {len(data)} bytes', file=sys.stderr)


def load_sector():
    ensure_sector_csv()
    m = {}
    with open(SECTOR_CSV, encoding='utf-8', errors='ignore') as f:
        for r in csv.DictReader(f):
            sec = (r.get('stock_sector') or '').strip()
            if r.get('country_code') == 'US' and sec:
                m[r['ticker']] = SEC_CN.get(sec, sec)
    return m


def load_js(path):
    s = open(path, encoding='utf-8', errors='ignore').read()
    s = s[s.index('=') + 1:].strip().rstrip(';')
    return json.loads(s)


def net(r):
    v = r.get('ex')
    return None if v is None else float(v) - FEE


def agg(rows, sector):
    """按行业聚合, 返回 dict[ind] -> [n, wins, sum_net]"""
    d = defaultdict(lambda: [0, 0, 0.0])
    unknown = 0
    for r in rows:
        nv = net(r)
        if nv is None:
            continue
        ind = sector.get(r.get('c'), '')
        if not ind:
            unknown += 1
            ind = '未分类/ETF'
        d[ind][0] += 1
        d[ind][1] += 1 if nv > 0 else 0
        d[ind][2] += nv
    return d, unknown


def to_records(d, strategy):
    out = []
    for ind, (n, w, s) in d.items():
        out.append({'strategy': strategy, 'industry': ind, 'signals': n,
                    'win_rate': round(w / n * 100, 2), 'avg_net': round(s / n, 4)})
    return out


def main():
    sector = load_sector()
    print(f'行业映射: {len(sector)} 只代码, {len(set(sector.values()))} 个行业')
    print('行业类别:', sorted(set(sector.values())))

    specs = [
        ('V3', 'signals.js', None),
        ('K6', 'signals_k6.js', None),
        ('D1', 'signals_d1.js', None),
        ('D2', 'signals_d2.js', None),
        ('每日精选', 'signals_daily.js', None),
        ('弱市反弹', 'signals_rebound.js', None),
        ('流动性扫荡', 'signals_combo.js', 'SWEEP'),
        ('组合', 'signals_combo.js', None),
    ]
    all_recs = []
    for name, f, src in specs:
        rows = load_js('dashboard/data/' + f)
        if src:
            rows = [r for r in rows if r.get('src') == src]
        d, unknown = agg(rows, sector)
        recs = to_records(d, name)
        all_recs += recs
        tot = sum(x['signals'] for x in recs)
        cov = (tot - unknown) / tot * 100 if tot else 0
        print(f'\n=== {name}: {tot} 条, 行业覆盖 {cov:.1f}% (未分类 {unknown}) ===')
        for x in sorted(recs, key=lambda z: -z['signals'])[:12]:
            print(f"  {x['industry']:12s} {x['signals']:6d}  胜率 {x['win_rate']:5.1f}%  净均值 {x['avg_net']:+6.3f}%")

    os.makedirs('output', exist_ok=True)
    with open('output/行业分析_各策略.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=['strategy', 'industry', 'signals', 'win_rate', 'avg_net'])
        w.writeheader()
        for x in all_recs:
            w.writerow(x)
    print('\n已写 output/行业分析_各策略.csv')


if __name__ == '__main__':
    main()
