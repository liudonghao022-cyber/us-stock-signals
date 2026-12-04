@echo off
setlocal
cd /d "%~dp0"

rem Start the local dashboard server (needed for the Update button)
where python >nul 2>nul
if errorlevel 1 goto trypy
python serve.py
if errorlevel 1 goto failed
exit /b 0

:trypy
where py >nul 2>nul
if errorlevel 1 goto nopython
py -3 serve.py
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo [ERROR] Python not found on PATH.
echo Install Python 3, or run: python serve.py
echo.
pause
exit /b 1

:failed
echo.
echo [ERROR] serve.py failed to start.
echo Run it manually to see the error:  python serve.py
echo.
pause
exit /b 1
