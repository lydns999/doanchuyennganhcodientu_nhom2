# Sơ đồ đấu nối ESP32, L298N, cảm biến, nút dừng khẩn

Chân ESP32 gom trong `esp32/bench_classifier/pins.h`. Đổi dây thì chỉ sửa file đó.

## Bảng chân

| Chức năng | GPIO | Nối với | Ghi chú |
|---|---|---|---|
| E3F | 32 | Dây đen của E3F-DS30C4, **qua cầu chia áp** (xem mục Cảm biến) | Có vật = mức thấp |
| LJ12A3 | 33 | Dây đen của LJ12A3-4-Z/BX, **qua cầu chia áp** | Có kim loại = mức thấp |
| Dừng khẩn | 27 | Tiếp điểm NO của LA38, đầu kia xuống GND | Bấm nút = mức thấp. Khi nâng lên dùng rơ-le thì đổi `ESTOP_ACTIVE_LEVEL` |
| Động cơ ENA | 25 | L298N #1, chân ENA (PWM 5 kHz) | Rút jumper ENA |
| Động cơ IN1, IN2 | 26, 13 | L298N #1, IN1, IN2 | |
| Solenoid ENB | 18 | L298N #1, chân ENB | Rút jumper ENB. Chân xung |
| Solenoid IN3 | 19 | L298N #1, IN3 | Firmware đặt HIGH cố định. IN4 nối GND của module |
| Đèn xanh | 16 | L298N #2, IN1 | Tải nối từ OUT1 xuống GND |
| Đèn vàng | 17 | L298N #2, IN2 | OUT2 |
| Đèn đỏ | 4 | L298N #2, IN3 | OUT3 |
| Còi | 23 | L298N #2, IN4 | OUT4; dây đỏ vào OUT4, dây đen xuống GND |

Không dùng các chân 0, 1, 2, 3, 5, 6 đến 12, 14, 15 và 34 đến 39 (chân khởi động, cổng nạp, flash, chân chỉ đọc).

## Nguồn 24V

```
Nguồn 24V ── cầu chì 5A ──┬──────────────────────────► L298N #2 (VS): đèn, còi (vẫn có điện khi dừng khẩn)
                           ├──► mạch hạ áp 24V→5V ──► ESP32 (5V/VIN), chân 5V của cả hai L298N, 
                           ├──► cấp cho 2 cảm biến (nâu +24V, xanh 0V)
                           └──► nút dừng khẩn LA38 (NC) ──► L298N #1 (VS): động cơ + solenoid
GND chung: nguồn 24V, ESP32, hai L298N, hai cảm biến.
```

- Cả hai module L298N: **rút jumper 5V-EN** (nguồn 24V trên 12V), cấp 5V từ mạch hạ áp vào chân 5V của module.
- L298N #1: rút jumper ENA và ENB. L298N #2: giữ hai jumper ENA, ENB.
- Động cơ nối OUT1, OUT2. Solenoid nối OUT3, OUT4 (một chiều: gắn thêm diode 1N4007 song song cuộn, vạch bạc về phía +).
- Nút dừng khẩn cắt nguồn L298N #1 bằng tiếp điểm NC. Đây là đường an toàn thật, không đi qua ESP32.
- Nút dừng khẩn tạm thời cắt thẳng dòng động cơ (dưới khoảng 1,5A). Khi có rơ-le 24V, cho tiếp điểm NC của nút nối tiếp **cuộn rơ-le**, tiếp điểm rơ-le cắt nguồn L298N #1.

## Cảm biến có điện trở kéo lên bên trong (loại của dự án)

Đo thực tế cả hai cảm biến (E3F-DS30C4 và LJ12A3-4-Z/BX): có vật thì dây đen về 0V, không có vật thì khoảng 22 đến 24V. Nghĩa là đầu ra là NPN có điện trở kéo lên +24V ngay trong cảm biến. Mức logic đúng như thiết kế (thấp = có vật), nhưng lúc rảnh trên dây có 22V, nên **không nối thẳng vào GPIO**.

```
Dây đen ──[ 68 kΩ ]──┬── GPIO32 (hoặc GPIO33)
                     │
                  [ 10 kΩ ]
                     │
                    GND
```

- Lúc rảnh chân GPIO nhận khoảng 2,8V (mức cao), lúc có vật về 0V (mức thấp). Firmware dùng `INPUT` (`SENSOR_PIN_MODE` trong `pins.h`), không bật kéo lên trong.
- **Đo trước khi cắm vào ESP32:** nối cầu chia áp vào dây đen, đo giữa điểm giữa hai điện trở và GND lúc không có vật. Kết quả phải trong khoảng 2,6V đến 3,3V.
  - Dưới 2,6V (điện trở kéo lên bên trong lớn): đổi 68 kΩ thành 47 kΩ.
  - Trên 3,3V (điện trở kéo lên nhỏ): đổi 68 kΩ thành 100 kΩ.
- Làm cầu chia áp giống hệt cho cả hai cảm biến (E3F vào GPIO32, LJ12A3 vào GPIO33). Mỗi cầu đo riêng trước khi cắm vào ESP32.

## An toàn khi đấu và khi nạp code

- Gắn điện trở kéo xuống 10 kΩ (4,7 kΩ đến 47 kΩ đều được) từ mỗi chân GPIO 25, 26, 13, 18, 19, 16, 17, 4, 23 xuống GND. Khi ESP32 reset hoặc đang nạp, các chân thả nổi sẽ không làm động cơ hay solenoid giật.
- Không nối dây 24V trực tiếp vào chân GPIO.
- Khi nạp code qua USB, rút dây 5V từ mạch hạ áp ra khỏi ESP32 (hoặc gắn diode Schottky nối tiếp ở đầu ra 5V).
- Không cấp điện solenoid liên tục: firmware giới hạn xung 500 ms.
- Lần đầu cấp điện: tháo dây động cơ và solenoid khỏi L298N #1, kiểm tra từng bước bằng `hil/test_an_toan.py` (mô phỏng) rồi mới nối tải.

## Trình tự thử trên bàn (không có băng chuyền)

1. Chỉ cấp 5V cho ESP32 (USB), nạp firmware, mở Serial Monitor 115200: phải thấy `$STAT,...` mỗi giây, `run=0`.
2. Đưa vật qua E3F và LJ12A3: phải thấy `$ITEM,...` với M hoặc N đúng.
3. Bấm nút dừng khẩn: `$STAT` báo `estop=1`, đèn đỏ sáng.
4. Cấp 24V, gửi `$CMD,START*CS` (hoặc nút START trên giao diện): động cơ quay, đèn xanh sáng. Bấm dừng khẩn: động cơ dừng, nhả nút: không tự chạy.
5. Gửi `$CMD,KICKTEST*CS` khi băng dừng: solenoid đẩy 1 xung.
