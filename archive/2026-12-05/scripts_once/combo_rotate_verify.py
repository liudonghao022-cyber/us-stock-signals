# -*- coding: utf-8 -*-
"""轮转取法的补充验证：① D1 优先但不轮转；② D1 评分是否真有区分度。"""
import csv
import io
import sys
from collections import defaultdict

sys.path.insert(0, "scripts")
import importlib.util as iu  # noqa: E402

spec = iu.spec_from_file_location("crt", "scripts/combo_rotate_test.py")
crt = iu.module_from_spec(spec)
spec.loader.exec_module(crt)

with io.open("output/benchmark_forward.csv", encoding="utf-8-sig") as f:
    cal = sorted({r["date"] for r in csv.DictReader(f) if r.get("date")})
calset = set(cal)

pools = crt.load_pools()
byday = defaultdict(list)
for st in crt.ORDER:
    for r in pools[st]:
        if r.get("d") in calset and r.get("ex") is not None:
            byday[r["d"]].append((st, r))


def norm(st, r):
    rec = {"src": st, "code": r["c"], "date": r["d"], "entry_date": r["e"],
           "entry": float(r["en"]), "exit_ret": float(r["ex"]), "exit_day": int(r["exd"])}
    for k in range(1, 31):
        rec["d%d" % k] = r.get("r%d" % k)
    return rec


def group(rows):
    cnt = defaultdict(int)
    for r in rows:
        cnt[r["src"]] += 1
    return " ".join(f"{k}{v/len(rows)*100:.0f}%" for k, v in sorted(cnt.items(), key=lambda x: -x[1])[:4])


print("=== A) 优先级 D1→D2→K6→V3→K7→DAILY→REBOUND，一次取满 N（不轮转）")
print(f"{'N':>3}{'条数':>8}{'净胜率':>9}{'净均值':>9}{'资金总':>10}{'年化':>8}{'回撤':>8}  来源")
for n in (3, 5, 8, 10):
    rows = []
    for d in sorted(byday):
        per = defaultdict(list)
        for st, r in byday[d]:
            per[st].append(r)
        got = []
        for st in crt.ORDER:
            key = (lambda r: (-float(r.get("s") or 0), -float(r.get("en") or 0)))
            if st == "D1":
                key = (lambda r: (-crt.d1_score(r), -float(r.get("en") or 0)))
            got += [(st, r) for r in sorted(per.get(st, []), key=key)]
            if len(got) >= n:
                break
        for st, r in got[:n]:
            if r.get("en") is None or r.get("ex") is None or r.get("exd") is None:
                continue
            rows.append(norm(st, r))
    s = crt.stats(rows)
    f = crt.sim(rows, cal)
    print(f"{n:>3}{s['n']:>8,}{s['win']:>8.2f}%{s['mean']:>+8.3f}%{f['total']:>+9.1f}%"
          f"{f['cagr']:>7.2f}%{f['dd']:>7.1f}%  {group(rows)}")

print("\n=== B) D1 按评分分 5 档（净口径 0.3%）")
rs = [r for r in pools["D1"] if r.get("d") in calset and r.get("ex") is not None]
for r in rs:
    r["_sc"] = crt.d1_score(r)
rs.sort(key=lambda r: -r["_sc"])
k = len(rs) // 5
print(f"{'档':<5}{'条数':>8}{'评分区间':>16}{'净胜率':>9}{'净均值':>9}")
for i in range(5):
    seg = rs[i * k:(i + 1) * k] if i < 4 else rs[4 * k:]
    net = [r["ex"] - 0.3 for r in seg]
    rng = f"{seg[-1]['_sc']:.1f} ~ {seg[0]['_sc']:.1f}"
    print(f"Q{i+1:<4}{len(seg):>8}{rng:>16}"
          f"{sum(1 for v in net if v > 0) / len(net) * 100:>8.2f}%{sum(net) / len(net):>+8.3f}%")

print("\n=== C) 各策略单打基线")
for st in crt.ORDER:
    seg = [r for r in pools[st] if r.get("d") in calset and r.get("ex") is not None]
    net = [r["ex"] - 0.3 for r in seg]
    print(f"  {crt.NAME[st]:<14}{len(seg):>8,}  净胜率 {sum(1 for v in net if v > 0) / len(net) * 100:5.2f}%"
          f"  净均值 {sum(net) / len(net):+.3f}%")
