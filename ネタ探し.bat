@echo off
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python neta.py serve
) else (
  py neta.py serve
)
pause
