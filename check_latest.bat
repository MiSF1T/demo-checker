@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" check_demo.py --latest %*
echo.
pause
