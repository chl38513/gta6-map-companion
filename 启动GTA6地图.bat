@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 GTA 6 本地离线互动地图 (http://127.0.0.1:8765) ...
if exist "runtime\python\python.exe" (
    "runtime\python\python.exe" app.py
) else if exist "..\Save Garage\app\python\python.exe" (
    "..\Save Garage\app\python\python.exe" app.py
) else (
    python app.py
)
pause
