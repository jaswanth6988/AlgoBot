@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python paper\run.py
) else (
    py -3 paper\run.py
)
pause
