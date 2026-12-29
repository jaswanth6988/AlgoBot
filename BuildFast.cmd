@echo off
setlocal
cd /d "%~dp0ticks\native"
where cl >nul 2>&1
if errorlevel 1 goto gcc
cl /std:c++17 /O2 /EHsc /LD book.cpp /link /OUT:book.dll
exit /b %errorlevel%
:gcc
where g++ >nul 2>&1
if errorlevel 1 goto fallback
g++ -std=c++17 -O3 -shared -static-libstdc++ -static-libgcc book.cpp -o book.dll
exit /b %errorlevel%
:fallback
echo Install x64 Visual Studio C++ Build Tools and run from the x64 developer prompt.
echo The desktop also runs without a compiler using the Python engine.
pause
exit /b 1
