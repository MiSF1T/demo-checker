@echo off
cd /d "%~dp0"
title Demo Checker
call "%~dp0pyrun.bat" app.py %*
if errorlevel 1 pause
