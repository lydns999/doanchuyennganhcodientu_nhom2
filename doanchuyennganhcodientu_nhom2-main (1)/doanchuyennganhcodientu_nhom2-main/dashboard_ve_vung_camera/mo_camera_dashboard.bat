@echo off
cd /d "%~dp0he_thong_bang_tai_wifi" || exit /b 1
python camera_wifi.py --ui
if errorlevel 1 pause
