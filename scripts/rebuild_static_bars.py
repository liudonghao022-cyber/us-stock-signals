# -*- coding: utf-8 -*-
"""批量重建静态 K 线快照（供 file:// 打开看板用），口径与 serve.py /api/bars 完全一致。

为什么需要：dashboard/data/bars/<code>.js 是早期用旧行情冻结的（窗口到 2024-07-12），
而 signals*.js 已更新到 2026-12。file:// 打开时前端只能读这些静态文件，
于是「左边表格有 2026 信号、右边 K 线窗口没有那一天」。本脚本用 serve._payload_std()
同一逻辑，按每只股票全部信号日 ±120 根重新切片最新 csv.gz，原地覆盖静态快照。

用法: python scripts/rebuild_static_bars.py [--dry]
"""
import io
import json
import os
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "dashboard"))
import serve  # noqa: E402

DBARS = os.path.join(BASE, "dashboard", "data", "bars")


def main():
    dry = "--dry" in sys.argv
    idx = serve._build_bar_index()
    print("索引 %d 只股票（来自 8 个 signals*.js）" % len(idx), flush=True)
    ok = missing = 0
    widened = 0
    t0 = time.time()
    for code in sorted(idx):
        payload = serve._payload_std(code, idx[code])
        if payload is None:
            missing += 1
            continue
        p = os.path.join(DBARS, str(code).replace("/", "_") + ".js")
        old_lo = old_hi = None
        if os.path.exists(p):
            try:
                s = io.open(p, encoding="utf-8").read()
                old = json.loads(s[s.index("=") + 1:s.rindex(";")])
                ob = old.get("bars") or []
                if ob:
                    old_lo, old_hi = ob[0][0], ob[-1][0]
            except Exception:  # noqa: BLE001
                pass
        new_lo = payload["bars"][0][0]
        new_hi = payload["bars"][-1][0]
        if old_hi and new_hi > old_hi:
            widened += 1
        if not dry:
            with io.open(p, "w", encoding="utf-8") as f:
                f.write("window.__BARPAYLOAD=")
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
                f.write(";")
        ok += 1
        if ok <= 3 or ok % 1000 == 0:
            print("  %s: %d 根 %s~%s%s" % (
                code, len(payload["bars"]), new_lo, new_hi,
                " (原至 %s)" % old_hi if old_hi else ""), flush=True)
    print("完成：重建 %d / 缺行情 %d / 扩展窗口 %d，耗时 %.1fs%s"
          % (ok, missing, widened, time.time() - t0, "（dry-run，未写入）" if dry else ""))


if __name__ == "__main__":
    main()
