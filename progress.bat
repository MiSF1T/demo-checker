@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" progress.py %*
echo.
pause
