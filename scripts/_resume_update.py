# -*- coding: utf-8 -*-
"""从 update_daily.py 的指定步骤区间续跑（断点恢复用）。

用法: python scripts/_resume_update.py 12 29
      表示重跑第 12..29 步（1-based，编号与 --skip-fetch 模式一致）。
"""
import io
import json
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from lib.paths import mdirs  # noqa: E402

STATUS = os.path.join(mdirs("美股", create=True).output, "更新状态.json")
PY = sys.executable

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

# 先解析命令行参数（必须在覆盖 sys.argv 之前）
_args = sys.argv[1:]
start = int(_args[0]) if len(_args) >= 1 else 12
end = int(_args[1]) if len(_args) >= 2 else 29

# 复用主脚本的 STEPS（传入 --skip-fetch 让步骤编号一致）
sys.argv = ["update_daily.py", "--skip-fetch"]
_upd_path = os.path.join(BASE, "scripts", "update_daily.py")
_g = {"__file__": _upd_path, "__name__": "update_daily_for_steps",
      "__builtins__": __builtins__}
exec(compile(open(_upd_path, encoding="utf-8").read().split("def write")[0],
             _upd_path, "exec"), _g)
STEPS = _g["STEPS"]


def write(st):
    with io.open(STATUS, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    t0 = time.time()
    st = {"running": True, "ok": None, "step": "", "step_index": start,
          "total_steps": len(STEPS), "message": f"续跑 {start}..{end}…",
          "started": time.strftime("%Y-%m-%d %H:%M:%S"), "resume": True}
    write(st)
    for i in range(start, end + 1):
        name, cmd, timeout = STEPS[i - 1]
        st.update({"step": name, "step_index": i, "message": f"正在{name}…"})
        write(st)
        try:
            r = subprocess.run([PY] + cmd, cwd=BASE, capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               timeout=timeout,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            if r.returncode != 0:
                tail = (r.stderr or r.stdout or "").strip().splitlines()
                raise RuntimeError(f"{name} 失败：{tail[-1] if tail else '未知错误'}")
        except subprocess.TimeoutExpired:
            st.update({"running": False, "ok": False,
                       "message": f"{name} 超时（>{timeout}s）",
                       "elapsed": round(time.time() - t0, 1)})
            write(st)
            return 1
        except Exception as e:  # noqa: BLE001
            st.update({"running": False, "ok": False, "message": str(e),
                       "elapsed": round(time.time() - t0, 1)})
            write(st)
            return 1
    st.update({"running": False, "ok": True,
               "message": f"续跑成功：第 {start}..{end} 步完成",
               "elapsed": round(time.time() - t0, 1),
               "finished": time.strftime("%Y-%m-%d %H:%M:%S")})
    write(st)
    print(st["message"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
