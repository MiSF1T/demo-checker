@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\progress.py %*
echo.
pause
