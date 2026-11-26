@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto nopy
py -3 -m PyInstaller --version >nul 2>nul
if errorlevel 1 goto noinst
echo Building OpsBoard.exe ...
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name OpsBoard --paths "%CD%" --distpath "%CD%\dist" --workpath "%CD%\build" --specpath "%CD%\build" --hidden-import opsboard.connectors.ozon --hidden-import opsboard.connectors.wb --hidden-import opsboard.connectors.yandex --hidden-import opsboard.connectors.trendyol --hidden-import opsboard.connectors.kaspi --hidden-import opsboard.connectors.uzum --hidden-import opsboard.connectors.csv_import opsboard\main.py
if errorlevel 1 goto failed
echo.
echo Built: %CD%\dist\OpsBoard.exe
pause
exit /b 0

:nopy
echo Python not found. Install Python 3.9+ and enable "Add python.exe to PATH".
pause
exit /b 1

:noinst
echo PyInstaller not installed. Run: py -3 -m pip install pyinstaller
pause
exit /b 1

:failed
echo Build failed. See the output above.
pause
exit /b 1
