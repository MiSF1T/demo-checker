@echo off
rem Drag a reports zip onto this file, or: scripts\import_reports.bat path\to\demo-checker_reports.zip
cd /d "%~dp0.."
call src\pyrun.bat src\reports_io.py import %*
echo.
pause
