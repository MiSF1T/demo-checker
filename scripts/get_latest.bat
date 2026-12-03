@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\get_latest.py %*
echo.
pause
