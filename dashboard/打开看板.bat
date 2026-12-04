@echo off
setlocal
cd /d "%~dp0"

rem /api/bars 需要 pandas 才能按需读 data/bars/*.csv.gz。
rem 先用装了 pandas 的解释器，否则接口 500 会退回旧的静态 K 线快照，
rem 新增策略（如 D2）的信号点就会缺失 —— 表现为「左边有行、右边没图」。
where python >nul 2>nul
if not errorlevel 1 (
  python -c "import pandas" >nul 2>nul
  if not errorlevel 1 goto run_python
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import pandas" >nul 2>nul
  if not errorlevel 1 goto run_py
)
goto nopython

:run_python
python serve.py
if errorlevel 1 goto failed
exit /b 0

:run_py
py -3 serve.py
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo [ERROR] Python not found, or pandas is not installed.
echo Install: py -3 -m pip install pandas numpy
echo Then run: py -3 serve.py
echo.
pause
exit /b 1

:failed
echo.
echo [ERROR] serve.py failed to start.
echo Run it manually to see the error:  py -3 serve.py
echo.
pause
exit /b 1
