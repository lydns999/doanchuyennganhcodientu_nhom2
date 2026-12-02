DASHBOARD GIAM SAT VA DIEU KHIEN BANG CHUYEN
============================================
Chi dung thu vien chuan cua Python 3 (pyserial chi can khi noi ESP32 bang cap USB).
Thu muc nay can nam canh thu muc hub (server.py doc ../hub/sorting_hub.py).

1) Xem thu ngay, khong can phan cung
   - Bam dup chay_demo.bat  (hoac: python server.py --sim, roi mo http://localhost:8000)
   - Hoac bam dup index.html: tu chay demo trong trinh duyet (khong can Python).
   - Co dai vang "DU LIEU GIA LAP" tren cung. So lieu gia lap ghi vao events_sim.csv, khong lan voi du lieu that.
   - Tab "Ket noi" co cong cu trinh dien: nguoi vao vung nguy hiem, nhan dung khan, vat ket, mat ESP32.

2) Noi ESP32 that
   a) Cap USB:   chay_that.bat, nhap cong COM (hoac: python server.py --serial COM6). Can: pip install pyserial
   b) Wi-Fi:     chay_that.bat, de trong o COM. ESP32 POST ban tin toi http://<IPv4 may>:8000/api/line
                 Phan hoi cua server co the kem lenh cho ESP32: {"ok":true,"cmd":"START"|"STOP"|"RESET"|""}
   Du lieu that ghi vao events.csv. Nut "Xuat CSV" tai file nay.

3) Nhan trang thai tu chuong trinh camera (Phu)
   Them vao vong lap, cung cho dang ghi D/S:
       import requests
       try:
           requests.post("http://localhost:8000/api/ai", data=b"D" if danger else b"S", timeout=0.05)
       except Exception:
           pass
   Qua 1 giay khong co ky tu nao: giao dien bao MAT TIN HIEU CAMERA va xem nhu nguy hiem.

4) Dieu khien START / STOP / RESET
   - Giao dien chi gui YEU CAU toi ESP32. START bi khoa khi camera khong bao an toan, khi dung khan dang bam,
     khi co loi, hoac khi chua ket noi ESP32. STOP luon bam duoc khi ESP32 con ket noi.
   - ESP32 PHAI tu kiem tra camera va dung khan truoc khi chay. Nut dung khan that la nut cung noi voi tu dien,
     khong nam tren man hinh.
   - Firmware chua gui truong run/estop/fault trong $STAT thi giao dien hien "chua ro" va cac nut khong co tac dung that.

5) Kiem dinh do chinh xac
   - Tab Kiem dinh: bam vat lieu dang tha (hoac phim t i a d p g). Moi vat qua cam bien duoc gan nhan theo vat lieu do.
   - Hoac chuyen sang "Nhap tay": bam M / N truoc moi vat, X khi vat bi bo sot, Z de huy nhan.
   - Sau khi do: python ../tools/analyze.py events.csv

Phim tat: 1 den 5 doi tab, F toan man hinh, S am bao.
Kiem thu: python test_server.py   (cd ../hub && python test_hub.py)
Phai de cua so den mo trong luc dung; dong cua so la tat may chu.
