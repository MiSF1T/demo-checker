@echo off
cd /d "%~dp0.."
if not exist proDemo mkdir proDemo
call src\pyrun.bat src\pro_playbook.py %*
echo.
pause
