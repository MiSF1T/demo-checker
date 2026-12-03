@echo off
cd /d "%~dp0"
title Demo Checker
call src\pyrun.bat src\app.py %*
if errorlevel 1 pause
