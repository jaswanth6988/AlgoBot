@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -c "import numpy" >nul 2>&1
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
echo AlgoBot / simulated trades only
echo 1. Run a synthetic demo
echo 2. Reproduce historical index results from GitHub
echo 3. Watch NIFTY50 using INDstocks market data
choice /c 123 /n /m "Select 1, 2 or 3: "
if errorlevel 3 goto watch
if errorlevel 2 goto replay
.venv\Scripts\python.exe -m algo demo --open
goto done
:replay
.venv\Scripts\python.exe -m algo benchmark --open
goto done
:watch
.venv\Scripts\python.exe -m algo watch NIFTY50
goto done
:fail
echo Install Python 3.11 or 3.12 with the Windows py launcher and check network access.
:done
pause
