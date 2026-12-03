@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\compare_ratings.py %*
echo.
pause
