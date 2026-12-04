@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\rerender.py %*
echo.
pause
