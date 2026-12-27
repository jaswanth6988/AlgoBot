@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt "pyinstaller>=6.10,<7"
if errorlevel 1 goto fail
"%PY%" -m PyInstaller --noconfirm --clean --windowed --onedir --name AlgoBot --add-data "desk\snapshots;desk\snapshots" --add-data "desk\months.json;desk" desktop.py
if errorlevel 1 goto fail
echo Built dist\AlgoBot\AlgoBot.exe. Keep the entire folder together.
pause
exit /b 0
:setup
echo Please run Start.cmd first to set up the environment.
:fail
pause
exit /b 1
