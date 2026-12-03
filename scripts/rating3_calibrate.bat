@echo off
cd /d "%~dp0.."
if not exist proDemo mkdir proDemo
call src\pyrun.bat src\rating3_calibrate.py --auto %*
echo.
pause
