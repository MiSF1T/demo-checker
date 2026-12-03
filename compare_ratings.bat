@echo off
cd /d "%~dp0"
call "%~dp0pyrun.bat" compare_ratings.py %*
echo.
pause
