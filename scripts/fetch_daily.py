# -*- coding: utf-8 -*-
"""每日抓取：默认东财增量（30 秒）；--full 走 Yahoo 全量（需 VPN，约 12 分钟）。

用法:
  python scripts/fetch_daily.py            # 东财增量（日常）
  python scripts/fetch_daily.py --full     # Yahoo 全量（每周）
"""
import argparse
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

# Windows 控制台默认 GBK，打印到无法编码的字符（如 U+FFFD）会直接抛异常把整步更新搞挂
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass


def run(args, label):
    print(f"== {label} ==", flush=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([PY] + args, cwd=BASE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    out = (r.stdout or "") + (r.stderr or "")
    tail = [ln for ln in out.strip().splitlines() if ln.strip()][-3:]
    for ln in tail:
        print("   " + ln, flush=True)
    return r.returncode == 0, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--full", action="store_true", help="Yahoo 全量刷新（每周）")
    a = ap.parse_args()

    if not a.full:
        ok, out = run(["scripts/fetch_daily_em.py", "--workers", "12"], "东财增量抓取")
        import re
        m = re.search(r"失败\s*(\d+)", out or "")
        fails = int(m.group(1)) if m else 0
        if fails > 1000:
            print(f"东财失败 {fails} 只，自动回落到 Yahoo 全量…", flush=True)
            run(["scripts/fetch_history.py", "--market", "美股",
                 "--workers", str(a.workers)], "Yahoo 全量刷新")
            return 0
        return 0 if ok else 1

    ok, out = run(["scripts/fetch_history.py", "--market", "美股",
                   "--workers", str(a.workers)], "Yahoo 全量刷新")
    # 成功判定：输出里有「成功 N」
    got = 0
    for ln in out.splitlines():
        if "成功" in ln:
            import re
            m = re.search(r"成功\s*(\d+)", ln)
            if m:
                got = int(m.group(1))
    if ok and got >= 100:
        print(f"Yahoo 抓取成功：{got} 只")
        return 0

    print("Yahoo 不可用（可能没开 VPN），回落东方财富增量抓取…", flush=True)
    ok2, _ = run(["scripts/fetch_daily_em.py", "--workers", "12"], "东财增量")
    return 0 if ok2 else 1


if __name__ == "__main__":
    sys.exit(main())
