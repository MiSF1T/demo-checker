@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" rerun_all.py %*
echo.
pause
