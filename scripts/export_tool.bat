@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\export_tool.py
echo.
pause
