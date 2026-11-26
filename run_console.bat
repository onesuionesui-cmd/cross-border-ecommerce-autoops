@echo off
setlocal
cd /d "%~dp0"

if not exist "app\ecom_console.py" goto :nofile

where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" pyw -3 "app\ecom_console.py"
  exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw "app\ecom_console.py"
  exit /b 0
)

where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "app\ecom_console.py"
  exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
  python "app\ecom_console.py"
  exit /b 0
)

echo [ERROR] Python not found.
echo Install Python 3.9+ with tcl/tk enabled, then run this file again.
pause
exit /b 1

:nofile
echo [ERROR] app\ecom_console.py not found.
echo Keep this file in the repository root, next to the app folder.
pause
exit /b 1