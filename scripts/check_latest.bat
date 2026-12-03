@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\check_demo.py --latest %*
echo.
pause
