# -*- coding: utf-8 -*-
"""看板本地服务：python dashboard/serve.py

- 静态文件服务（127.0.0.1）
- GET  /api/bars?code=X  按需返回该股 K 线 + 信号标记（替代预生成的 data/bars/*.js）
- POST /api/update  触发每日更新（后台线程跑 scripts/update_daily.py）
- GET  /api/status  返回更新进度（读 output/更新状态.json）
"""
import csv
import gzip
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(ROOT)
MARK = "信号看板"
DEFAULT_PORT = 8790
STATUS = os.path.join(BASE, "output", "更新状态.json")
UPDATE_SCRIPT = os.path.join(BASE, "scripts", "update_daily.py")
BARS_DIR = os.path.join(BASE, "data", "bars")

if BASE not in sys.path:
    sys.path.insert(0, BASE)

_lock = threading.Lock()
_busy = {"on": False}
# K 线按需缓存：code -> 已序列化 JSON bytes（本机写 4,903 个 js 要 2 小时，
# 按需读一次 csv.gz 只要 ~20ms，缓存后重复点同一只股票是 0 成本）
_BAR_CACHE = {}
_BAR_INDEX = {"d": None}
BAR_CACHE_MAX = 60
BARS_PAD = 120   # K 线窗口：最早/最晚信号日前后各留多少根（与 lib/barfeed.PAD 一致）

# 看板信号数据源 = 左侧表格的数据源。索引直接用它们构建，
# 保证「左侧表格里有的每一行，右侧 K 线索引必然有」（含反弹独立、高胜率组合）。
SIG_JS = [
    ("signals.js", "__SIGNALS"),
    ("signals_k6.js", "__SIGNALS_K6"),
    ("signals_d1.js", "__SIGNALS_D1"),
    ("signals_d2.js", "__SIGNALS_D2"),
    ("signals_daily.js", "__SIGNALS_DAILY"),
    ("signals_rebound.js", "__SIGNALS_REBOUND"),
    ("signals_combo.js", "__SIGNALS_COMBO"),
]


def _read_js_array(path):
    s = io.open(path, encoding="utf-8").read()
    return json.loads(s[s.index("=") + 1:s.rindex(";")])


def _build_bar_index():
    """{code: {"n": 名称, "m": [标记...]}}，覆盖看板全部 8 个策略。纯标准库，无 pandas。"""
    idx = {}
    for fn, _ in SIG_JS:
        p = os.path.join(ROOT, "data", fn)
        if not os.path.exists(p):
            continue
        try:
            arr = _read_js_array(p)
        except Exception:  # noqa: BLE001
            continue
        for r in arr:
            code = str(r.get("c") or "").strip()
            d = str(r.get("d") or "").strip()
            if not code or not d:
                continue
            ent = idx.setdefault(code, {"n": str(r.get("n") or ""), "m": {}})
            if not ent["n"] and r.get("n"):
                ent["n"] = str(r["n"])
            lbl = str(r.get("tp") or "信号")
            if r.get("s") not in (None, ""):
                lbl += " · %s分" % r["s"]
            # 用 date 作键去重：同一天多条信号只需一个标记来定窗口，
            # 图上的实际标记由前端从当前策略 RAW 重建（见 index.html loadChart）。
            ent["m"][d] = {
                "t": d, "x": lbl, "lbl": lbl,
                "st": "rebound" if r.get("st") == "rebound" else "trend",
                "s": r.get("s") or 0, "en": str(r.get("e") or ""),
            }
    return {c: {"n": v["n"] or c, "m": sorted(v["m"].values(), key=lambda z: z["t"])}
            for c, v in idx.items()}


def _load_bars_std(code):
    """读 data/bars/<code>.csv.gz，按 adjclose/close 复权 O/H/L。返回 [[date,o,h,l,c,v],...]。"""
    p = os.path.join(BARS_DIR, str(code).replace("/", "_") + ".csv.gz")
    if not os.path.exists(p):
        return None
    rows = {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                cl = float(row.get("close") or 0)
                if cl <= 0:
                    continue
                ac = float(row.get("adjclose") or cl)
                fct = ac / cl
                d = str(row["date"])
                rows[d] = [d, round(float(row.get("open") or 0) * fct, 2),
                           round(float(row.get("high") or 0) * fct, 2),
                           round(float(row.get("low") or 0) * fct, 2),
                           round(ac, 2), int(float(row.get("volume") or 0))]
            except (ValueError, TypeError, KeyError):
                continue
    return [rows[k] for k in sorted(rows)]


def _payload_std(code, entry):
    """按该 code 全部信号日切片 K 线（含前后 PAD），保证每行信号都落在图上。"""
    bars = _load_bars_std(code)
    if not bars:
        return None
    marks = entry.get("m") or []
    pos = {b[0]: i for i, b in enumerate(bars)}
    idxs = [pos[m["t"]] for m in marks if m["t"] in pos]
    if not idxs:
        return None
    lo = max(0, min(idxs) - BARS_PAD)
    hi = min(len(bars), max(idxs) + BARS_PAD + 1)
    sel = bars[lo:hi]
    keep = {b[0] for b in sel}
    return {"k": code, "n": entry.get("n", code), "bars": sel,
            "m": [m for m in marks if m["t"] in keep]}


def my_title():
    try:
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            head = f.read(4096)
        m = re.search(r"<title>(.*?)</title>", head, re.S)
        return m.group(1).strip() if m else ""
    except Exception:  # noqa: BLE001
        return ""


MY_TITLE = my_title() or MARK


def read_status():
    try:
        with io.open(STATUS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {"running": False, "ok": None, "message": "还没有更新记录"}


def _run_and_clear():
    try:
        run_update()
    finally:
        _busy["on"] = False


def run_update():
    try:
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        subprocess.run([sys.executable, UPDATE_SCRIPT], cwd=BASE, timeout=3600, env=env)
    except Exception as e:  # noqa: BLE001
        try:
            with io.open(STATUS, "w", encoding="utf-8") as f:
                json.dump({"running": False, "ok": False, "message": f"启动失败：{e}"},
                          f, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            pass
    finally:
        reset_bars_cache()   # 更新后信号变了，旧 K 线/标记不能再用


def reset_bars_cache():
    with _lock:
        _BAR_CACHE.clear()
        _BAR_INDEX["d"] = None


def _bar_index():
    """{code: {"n","m"}}：全策略信号标记索引（首次请求时构建，之后常驻）。
    以看板信号 js 为源，纯标准库实现：不依赖 pandas/numpy，且天然覆盖全部 8 个策略。"""
    with _lock:
        if _BAR_INDEX["d"] is not None:
            return _BAR_INDEX["d"]
    idx = _build_bar_index()
    with _lock:
        _BAR_INDEX["d"] = idx
    return idx


def bars_json(code):
    """返回 (json bytes, 状态)。命中缓存直接给字节，避免重复序列化。"""
    with _lock:
        hit = _BAR_CACHE.get(code)
    if hit is not None:
        return hit, 200
    ent = _bar_index().get(code)
    if not ent:
        return json.dumps({"error": f"没有 {code} 的信号记录"}, ensure_ascii=False).encode("utf-8"), 404
    p = _payload_std(code, ent)
    if p is None:
        return json.dumps({"error": f"缺少 {code} 的行情文件"}, ensure_ascii=False).encode("utf-8"), 404
    body = json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with _lock:
        if len(_BAR_CACHE) >= BAR_CACHE_MAX:
            _BAR_CACHE.clear()
        _BAR_CACHE[code] = body
    return body, 200


# 5 年接口信号看板：按需读未复权日线（与回放口径一致），覆盖 data/bars + 补抓目录
BARS5Y_DIRS = [os.path.join(BASE, "data", "bars"),
               os.path.join(BASE, "archive", "2026-12-22", "tmp_bars")]
_BARS5Y_CACHE = {}


def bars5y_json(code):
    """返回 {k, bars:[[date,o,h,l,c,v],...]}，未复权，与 5 年回放/信号价一致。"""
    with _lock:
        hit = _BARS5Y_CACHE.get(code)
    if hit is not None:
        return hit, 200
    safe = str(code).replace("/", "_").replace("\\", "_")
    rows = []
    for d in BARS5Y_DIRS:
        p = os.path.join(d, safe + ".csv.gz")
        if not os.path.exists(p):
            continue
        with gzip.open(p, "rt", encoding="utf-8", errors="ignore") as f:
            for row in csv.DictReader(f):
                try:
                    rows.append([row["date"], round(float(row["open"]), 4),
                                 round(float(row["high"]), 4), round(float(row["low"]), 4),
                                 round(float(row["close"]), 4),
                                 int(float(row.get("volume") or 0))])
                except (ValueError, TypeError, KeyError):
                    continue
        break
    if not rows:
        return json.dumps({"error": f"缺少 {code} 的行情文件"}, ensure_ascii=False).encode("utf-8"), 404
    body = json.dumps({"k": code, "bars": rows}, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    with _lock:
        if len(_BARS5Y_CACHE) >= 80:
            _BARS5Y_CACHE.clear()
        _BARS5Y_CACHE[code] = body
    return body, 200


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0] == "/api/update":
            with _lock:
                if _busy["on"]:
                    self._json({"started": False, "message": "已经在更新中，请稍候"})
                    return
                _busy["on"] = True
            threading.Thread(target=_run_and_clear, daemon=True).start()
            self._json({"started": True, "message": "已开始更新"})
            return
        self._json({"error": "unknown endpoint"}, 404)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/bars":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code = (q.get("code") or [""])[0].strip()
            if not code:
                self._json({"error": "缺少 code"}, 400)
                return
            try:
                body, code_http = bars_json(code)
            except Exception as e:  # noqa: BLE001
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)
                return
            self.send_response(code_http)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionError, OSError):
                pass      # 浏览器切走/刷新会主动断开，不是错误
            return
        if path == "/api/bars5y":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code = (q.get("code") or [""])[0].strip()
            if not code:
                self._json({"error": "缺少 code"}, 400)
                return
            try:
                body, code_http = bars5y_json(code)
            except Exception as e:  # noqa: BLE001
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)
                return
            self.send_response(code_http)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionError, OSError):
                pass
            return
        if path == "/api/status":
            self._json(read_status())
            return
        if path == "/api/info":
            self._json(info_payload())
            return
        if path == "/api/latest":
            try:
                import pandas as pd
                s = pd.read_csv(os.path.join(BASE, "output", "signals_v3.csv"),
                                dtype={"code": str}, usecols=["date"])
                self._json({"latest": str(s["date"].max()), "n": int(len(s))})
            except Exception as e:  # noqa: BLE001
                self._json({"error": str(e)}, 500)
            return
        super().do_GET()


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except Exception:  # noqa: BLE001
        return 0


def _last_bar_date(code="SPY"):
    """读某个标的最后一行日期（行情最新到哪天）。"""
    p = os.path.join(BASE, "data", "bars", code + ".csv.gz")
    try:
        import gzip
        with gzip.open(p, "rt", encoding="utf-8") as f:
            lines = [ln for ln in f.read().strip().split("\n") if ln]
        return lines[-1].split(",")[0]
    except Exception:  # noqa: BLE001
        return ""


def _latest_signal_date():
    """各策略里最新的信号日。V3 有 MA200 过滤，弱市可能几个月不出信号，
    所以取多策略最大值。用标准库读，避免无 pandas 时 /api/info 500。"""
    import csv
    cands = [
        os.path.join(BASE, "output", "signals_v3.csv"),
        os.path.join(BASE, "output", "D1_MA60回踩_信号.csv"),
        os.path.join(BASE, "output", "每日精选_最终.csv"),
        os.path.join(BASE, "output", "弱市反弹_最终.csv"),
    ]
    best = ""
    for p in cands:
        try:
            with io.open(p, encoding="utf-8-sig") as f:
                rd = csv.DictReader(f)
                v = max((r.get("date", "") for r in rd), default="")
            if v > best:
                best = v
        except Exception:  # noqa: BLE001
            continue
    return best


def _counts():
    """各策略的信号条数 + 最新信号日（标准库读，无 pandas 也能用）。"""
    import csv
    out = {"v3": 0, "k7": 0, "k6": 0, "rebound": 0, "latest": ""}

    def rows(path):
        try:
            with io.open(path, encoding="utf-8-sig") as f:
                return list(csv.DictReader(f))
        except Exception:  # noqa: BLE001
            return []

    d = rows(os.path.join(BASE, "output", "signals_v3.csv"))
    out["v3"] = len(d)
    out["k7"] = sum(1 for r in d if "突破回踩" in str(r.get("pattern", "")))
    if d:
        out["latest"] = max(r.get("date", "") for r in d)
    out["k6"] = len(rows(os.path.join(BASE, "output", "早晨之星", "signals_k6.csv")))
    out["rebound"] = len(rows(os.path.join(BASE, "output", "弱市反弹_最终.csv")))
    return out


def info_payload():
    import time
    st = read_status()
    files = [
        os.path.join(BASE, "output", "signals_v3.csv"),
        os.path.join(BASE, "output", "早晨之星", "signals_k6.csv"),
        os.path.join(BASE, "dashboard", "data", "signals.js"),
    ]
    t = max(_mtime(f) for f in files)
    return {
        "last_update": time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "",
        "last_update_ts": t,
        "market_date": _last_bar_date(),
        "signal_date": _latest_signal_date(),
        "running": bool(st.get("running")),
        "message": st.get("message", ""),
        "today": time.strftime("%Y-%m-%d"),
        "counts": _counts(),
    }


def is_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/index.html", timeout=1.5) as r:
            txt = r.read(8192).decode("utf-8", "ignore")
            return (MY_TITLE in txt) and (MARK in txt)
    except Exception:  # noqa: BLE001
        return False


def pick_port(start=DEFAULT_PORT, tries=20):
    for p in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return start


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0, help="强制指定端口")
    args = ap.parse_args()

    if args.port:
        port = args.port
    else:
        if is_running(DEFAULT_PORT):
            url = f"http://127.0.0.1:{DEFAULT_PORT}/index.html"
            print(f"看板已在运行: {url}")
            webbrowser.open(url)
            return 0
        port = pick_port(DEFAULT_PORT)
    url = f"http://127.0.0.1:{port}/index.html"
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"看板已启动: {url}")
    print("关掉这个窗口（或 Ctrl+C）即停止服务")
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
