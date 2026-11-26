@echo off
setlocal
cd /d "%~dp0"

if not exist "opsboard\main.py" goto :nofile

where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" pyw -3 "opsboard\main.py"
  exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw "opsboard\main.py"
  exit /b 0
)

where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "opsboard\main.py"
  exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
  python "opsboard\main.py"
  exit /b 0
)

echo [ERROR] Python not found.
echo Install Python 3.9+ with tcl/tk enabled, then run this file again.
pause
exit /b 1

:nofile
echo [ERROR] opsboard\main.py not found.
echo Keep this file in the repository root, next to the opsboard folder.
pause
exit /b 1