@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "models\yolo26n.pt" goto setup
if not exist "models\yolov8s-worldv2.pt" goto setup
".venv\Scripts\python.exe" -c "import cv2, PIL, ultralytics, torch" >nul 2>&1
if errorlevel 1 goto setup
goto run
:setup
echo Installing dependencies and the object detection model...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
  echo Setup failed. Check your internet connection and the message above.
  pause
  exit /b 1
)
:run
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
