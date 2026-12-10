@echo off
cd /d "%~dp0.."
call src\pyrun.bat src\reports_io.py export %*
echo.
pause
