@echo off
setlocal
cd /d "%~dp0"

if not exist "app\ecom_console.py" (
  echo [错误] 未找到 app\ecom_console.py
  echo 请确认本文件与 app 目录在同一层。
  pause
  exit /b 1
)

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

where python >nul 2>&1
if %errorlevel%==0 (
  python "app\ecom_console.py"
  exit /b 0
)

echo [错误] 没有找到 Python。
echo 请安装 Python 3.9 或更高版本（安装时勾选 tcl/tk），然后重新双击本文件。
pause
exit /b 1
