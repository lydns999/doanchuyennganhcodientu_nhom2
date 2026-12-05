// Tuy chon: sao chep file nay thanh config.h (cung thu muc) roi dien thong tin cua ban.
// KHONG up config.h len GitHub (da co trong .gitignore). Khong co config.h van chay duoc:
// ESP32 tu phat Wi-Fi "BangTai-ESP32" (mat khau BangTaiCam24) de nhan camera, khong gui len giao dien.
//
// Che do 1 - ESP32 tu phat Wi-Fi: de WIFI_SSID rong. Laptop noi vao Wi-Fi cua ESP32; camera_wifi.py gui UDP toi 192.168.4.1.
// Che do 2 - qua router: dien WIFI_SSID, WIFI_PASS. Camera va may chay giao dien cung mang do.
// SERVER_IP: dia chi IPv4 may chay dashboard\server.py (go ipconfig); de rong neu chi dung camera/Serial Monitor.
// Luu y: o che do 1 laptop noi Wi-Fi cua ESP32 nen thuong khong co Internet; dashboard van chay duoc neu SERVER_IP la IP cua laptop trong mang do (192.168.4.x).
#define WIFI_SSID   "ayaya"
#define WIFI_PASS   "phu190820005"
#define SERVER_IP   "10.211.47.151"
#define SERVER_PORT 8765
