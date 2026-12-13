@echo off
rem Update Demo Checker to the latest version on GitHub (keeps your settings, reports and demos).
cd /d "%~dp0.."
call src\pyrun.bat src\updater.py --update
pause
