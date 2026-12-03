@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" export_tool.py
echo.
pause
