MO PHONG CAM BIEN + FIRMWARE ESP32 TREN MAY TINH
================================================
Muc dich: kiem tra logic phan loai (file .ino that, khong sua) khi chua co phan cung.
Cam bien gia -> tin hieu co nhieu/bounce -> firmware chay trong thoi gian ao -> ban tin $ITEM -> hub -> thong ke.

Yeu cau: Python 3 va g++ (Linux/macOS co san; Windows: cai MSYS2 hoac chay trong WSL).

Bien dich firmware (1 lan):
  g++ -O1 -std=c++17 -I mock -x c++ ../esp32/bench_classifier/bench_classifier.ino harness.cpp -o fw_sim

Chay cac kich ban:
  python3 run_hil.py

Thay doi tham so: sua dict B trong run_hil.py (v toc do mm/s, d_mm khoang cach E3F-LJ,
l_mm chieu dai vat, p_al xac suat LJ nhan nhom, glitch_per_s nhieu).
Gioi han: chi kiem tra logic, khong mo hinh duoc dien, do nhay that cua cam bien, hinh hoc chum tia.
Gia dinh mot vat tai mot thoi diem.
