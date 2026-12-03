@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\rerun_all.py %*
echo.
pause
