@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
set COM=
set /p COM=Nhap cong COM cua ESP32 (vi du COM6). De trong neu ESP32 gui qua Wi-Fi: 
start "" http://localhost:8000
if "%COM%"=="" goto wifi
%PY% -m pip install pyserial -q
%PY% server.py --serial %COM%
goto end
:wifi
echo.
echo ESP32 phai gui ban tin toi  http://IPv4-cua-may-nay:8000/api/line
echo Go ipconfig de xem IPv4. Cho phep Python qua tuong lua khi Windows hoi (mang Private).
echo.
%PY% server.py
:end
pause
