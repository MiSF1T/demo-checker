@echo off
cd /d "%~dp0"
if not exist proDemo mkdir proDemo
call "%~dp0pyrun.bat" rating3_calibrate.py --auto %*
echo.
pause
