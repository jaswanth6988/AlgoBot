@echo off
setlocal
cd /d "%~dp0"
title AlgoBot - NIFTY paper desk
node -e "process.exit(Number(process.versions.node.split('.')[0]) < 24 ? 1 : 0)" 2>nul
if errorlevel 1 (
  echo Install Node.js 24 LTS or newer from https://nodejs.org/ and try again.
  pause
  exit /b 1
)
node paper\local.mjs
if errorlevel 1 pause
