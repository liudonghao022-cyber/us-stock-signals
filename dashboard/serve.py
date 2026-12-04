# -*- coding: utf-8 -*-
"""看板本地服务：python dashboard/serve.py

- 静态文件服务（127.0.0.1）
- GET  /api/bars?code=X  按需返回该股 K 线 + 信号标记（替代预生成的 data/bars/*.js）
- POST /api/update  触发每日更新（后台线程跑 scripts/update_daily.py）
- GET  /api/status  返回更新进度（读 output/更新状态.json）
"""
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
    """{code: {"n","m"}}：全策略信号标记索引（首次请求时构建，约 2s，之后常驻）。"""
    with _lock:
        if _BAR_INDEX["d"] is not None:
            return _BAR_INDEX["d"]
    from lib import barfeed
    from lib.paths import mdirs
    idx = barfeed.build_marks_index(mdirs("美股", create=False))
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
    from lib import barfeed
    p = barfeed.payload(code, BARS_DIR, ent)
    if p is None:
        return json.dumps({"error": f"缺少 {code} 的行情文件"}, ensure_ascii=False).encode("utf-8"), 404
    body = json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with _lock:
        if len(_BAR_CACHE) >= BAR_CACHE_MAX:
            _BAR_CACHE.clear()
        _BAR_CACHE[code] = body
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
    """三条策略里最新的信号日。V3 有 MA200 市场过滤，弱市可能几个月不出信号，
    只看 V3 会让人误以为数据没更新，所以取三者的最大值。"""
    import pandas as pd
    cands = [
        (os.path.join(BASE, "output", "signals_v3.csv"), "date"),
        (os.path.join(BASE, "output", "D1_MA60回踩_信号.csv"), "date"),
        (os.path.join(BASE, "output", "每日精选_最终.csv"), "date"),
    ]
    best = ""
    for p, col in cands:
        try:
            d = pd.read_csv(p, dtype=str, usecols=[col])
            v = str(d[col].max())
            if v > best:
                best = v
        except Exception:  # noqa: BLE001
            continue
    return best


def _counts():
    """三条策略的信号条数 + 最新信号日。"""
    import pandas as pd
    out = {"v3": 0, "k7": 0, "k6": 0, "latest": ""}
    try:
        d = pd.read_csv(os.path.join(BASE, "output", "signals_v3.csv"),
                        dtype={"code": str}, usecols=["date", "pattern"])
        out["v3"] = int(len(d))
        out["k7"] = int(d["pattern"].astype(str).str.contains("突破回踩").sum())
        out["latest"] = str(d["date"].max())
    except Exception:  # noqa: BLE001
        pass
    try:
        k = pd.read_csv(os.path.join(BASE, "output", "早晨之星", "signals_k6.csv"),
                        dtype={"code": str})
        out["k6"] = int(len(k))
    except Exception:  # noqa: BLE001
        pass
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
