@echo off
setlocal
cd /d "%~dp0"
title AlgoBot Desktop
if exist ".venv\Scripts\python.exe" goto ready
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3 -m venv .venv
if errorlevel 1 goto fail
goto ready
:fallback
python -m venv .venv
if errorlevel 1 goto fail
:ready
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys,tkinter;sys.exit(sys.version_info<(3,10))"
if errorlevel 1 goto fail
"%PY%" -c "import numpy,websockets; assert websockets.__version__.split('.')[0]=='16'" >nul 2>&1
if not errorlevel 1 goto run
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
:run
set "PAGE="
if /I "%~1"=="--depth" set "PAGE=--depth"
"%PY%" -m desk %PAGE%
if errorlevel 1 goto fail
exit /b 0
:fail
echo AlgoBot could not start. Check the message above.
echo Use Python 3.11 or 3.12 with Tcl/Tk and an internet connection on first setup.
pause
exit /b 1
