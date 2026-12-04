MO PHONG CAM BIEN + FIRMWARE ESP32 TREN MAY TINH
================================================
Muc dich: kiem tra logic phan loai va cac quy tac AN TOAN cua firmware that (esp32/bench_classifier/*.ino, khong sua)
khi chua co phan cung. Cam bien gia -> tin hieu co nhieu/bounce -> firmware chay trong thoi gian ao -> ban tin -> hub.

Yeu cau: Python 3 va g++ (Linux/macOS co san; Windows: cai MSYS2 hoac chay trong WSL).

Bien dich firmware (1 lan, trong thu muc hil):
  g++ -O1 -std=c++17 -I mock -x c++ ../esp32/bench_classifier/bench_classifier.ino harness.cpp -o fw_sim

1) Do chinh xac phan loai (10 kich ban: nhieu, toc do, khoang cach cam bien, bat day...):
     python3 run_hil.py
2) Quy tac an toan (13 ca: dung khan, camera, vat ket, hang doi day, gioi han xung...):
     python3 test_an_toan.py          (tu bien dich; khong can buoc bien dich o tren)

Thay doi tham so ky thuat: sua dict B trong run_hil.py (v toc do mm/s, d_mm khoang cach E3F-LJ,
l_mm chieu dai vat, p_al xac suat LJ nhan nhom, glitch_per_s nhieu).
Chan ESP32 va tuy chon CAM_REQUIRED / USE_WIFI nam trong esp32/bench_classifier/pins.h (run_hil.py dung PIN_SOL_EN = 18
va test_an_toan.py dung cac so chan o dau file; doi chan o pins.h thi doi theo o day).
Gioi han: chi kiem tra logic, khong mo hinh duoc dien, do nhay that cua cam bien, hinh hoc chum tia, nhiem tu cua cuon day.
Phan Wi-Fi (wifi_link.h) khong chay trong mo phong; mo phong dung cong Serial gia.
Gia dinh khi do chinh xac: vat cach nhau du xa de LJ12A3 chi thay vat dang xet.

Ban gop (esp32/esp32all/esp32all.ino): kiem thu bang  set FIRMWARE=esp32all  roi  python test_an_toan.py   (Windows)
                                                       FIRMWARE=esp32all python3 test_an_toan.py        (Linux/macOS)
Ban gop co them ca "camera W" (14 ca). Phan nhan UDP that (wifi_link.h) chi kiem tra cu phap, chua chay tren ESP32.
