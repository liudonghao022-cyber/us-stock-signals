@echo off
setlocal
cd /d "%~dp0.."

rem Weekly full refresh from Yahoo (needs VPN). Run every Saturday.
where python >nul 2>nul
if errorlevel 1 goto nopython
python scripts\update_daily.py --full >> output\weekly_update.log 2>&1
exit /b %errorlevel%

:nopython
echo [ERROR] python not found >> output\weekly_update.log
exit /b 1
