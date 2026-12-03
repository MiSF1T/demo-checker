@echo off
rem Runs a Python script of this tool with a Python version the demo parser supports.
rem Prefers a Python that already has the libraries; otherwise installs them (first run only).
setlocal
set "PY="
for %%V in (3.13 3.12 3.11 3.10 3.14) do (
  if not defined PY (py -%%V -c "import demoparser2, pandas, numpy" >nul 2>&1 && set "PY=py -%%V")
)
if not defined PY (python -c "import demoparser2, pandas, numpy" >nul 2>&1 && set "PY=python")
if defined PY goto run

rem Nothing ready yet: pick a supported version and install the libraries into it.
for %%V in (3.13 3.12 3.11 3.10) do (
  if not defined PY (py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V")
)
if not defined PY set "PY=python"
echo.
echo  First run: installing the libraries for %PY% ...
echo.
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto nopy
%PY% -c "import demoparser2" >nul 2>&1 || goto nopy

:run
%PY% %*
exit /b %errorlevel%

:nopy
echo.
echo  ------------------------------------------------------------------------------
echo   The demo parser (demoparser2) has no build for this Python version yet.
echo   Install Python 3.13 from https://www.python.org/downloads/  (scroll to
echo   "Looking for a specific release?"), tick "Add python.exe to PATH", then run
echo   this again. It can be installed next to your current Python; the tool will
echo   pick 3.13 by itself.
echo  ------------------------------------------------------------------------------
echo.
exit /b 1
