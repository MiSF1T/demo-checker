@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" get_latest.py %*
echo.
pause
