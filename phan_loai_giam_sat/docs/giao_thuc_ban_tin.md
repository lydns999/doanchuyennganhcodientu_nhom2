# Giao thức bản tin ESP32 và máy tính

Khuôn dạng: `$<NỘI_DUNG>*<CS>` kết thúc bằng xuống dòng. `CS` là XOR các ký tự giữa `$` và `*`, viết hex 2 chữ số, chữ hoa. Bản tin sai CS bị bỏ và được đếm là bản tin lỗi.

Dự án đã bỏ PLC: ESP32 điều khiển trực tiếp relay băng chuyền và solenoid đẩy, nên trạng thái băng và lệnh điều khiển đi qua ESP32.

## ESP32 gửi lên máy tính

| Bản tin | Khuôn dạng | Ý nghĩa |
|---|---|---|
| ITEM | `$ITEM,<id>,<M\|N>,<e3f_ms>,<lj_ms>,<millis>*CS` | Một vật đã phân loại. M kim loại, N phi kim. `e3f_ms` thời gian E3F bật, `lj_ms` thời gian LJ12A3 bật |
| STAT | `$STAT,<millis>,<cntM>,<cntN>,<kick>,<run>,<estop>,<fault>*CS` | Trạng thái, gửi mỗi 1 giây, đồng thời là heartbeat (quá 3 giây không có thì giao diện báo mất ESP32) |
| ERR | `$ERR,JAM*CS` | Vật kẹt quá `MAX_OBJ_MS` |

Các trường của STAT:

| Trường | Giá trị | Ghi chú |
|---|---|---|
| `kick` | 0 hoặc 1 | Cơ cấu đẩy đang được phép hoạt động |
| `run` | 0 hoặc 1 | Rơ le băng chuyền đang đóng (băng đang chạy) |
| `estop` | 0 hoặc 1 | Nút dừng khẩn đang bấm (đọc điện áp sau nút qua opto hoặc cầu phân áp) |
| `fault` | 0 hoặc 1 | ESP32 đang giữ lỗi (vật kẹt) cho tới khi nhận RESET |

Bốn trường đầu là bản cũ. Ba trường `run`, `estop`, `fault` là tùy chọn: firmware cũ chỉ gửi 4 trường vẫn chạy, giao diện hiện "chưa rõ" cho các trạng thái còn thiếu. Nếu không có `fault`, giao diện coi là có lỗi trong 30 giây sau `ERR,JAM`.

Ví dụ: `$ITEM,57,M,260,180,123456*7C`, `$STAT,123456,31,26,1,1,0,0*CS`.

## Máy tính gửi xuống ESP32

| Bản tin | Khuôn dạng | Ý nghĩa |
|---|---|---|
| CMD | `$CMD,<START\|STOP\|RESET\|KICKTEST>*CS` | Yêu cầu từ giao diện. `KICKTEST` chỉ qua cổng USB, để thử solenoid khi băng đang dừng (1 xung) |
| CAM | `$CAM,<S\|D>*CS` | Tín hiệu camera: S an toàn, D nguy hiểm. Đường truyền camera tới ESP32 chưa chốt; firmware đã sẵn sàng nhận |
| CFG | `$CFG,<KEY>,<VALUE>*CS` | KEY: DEBOUNCE (ms), KICKDELAY (ms), KICKPULSE (ms, tối đa 500), LJGUARD (ms), KICK (0/1), KICKCLS (1 đẩy kim loại, 0 đẩy phi kim), SPEED (10 đến 100, % PWM băng), RESET (đặt lại bộ đếm). Giá trị ngoài khoảng cho phép bị ép về khoảng đó |

Quy tắc bắt buộc cho firmware (giao diện chỉ là yêu cầu, không phải đường an toàn):
- START chỉ được chấp nhận khi camera báo an toàn, nút dừng khẩn đã nhả và không có lỗi. Nếu không, bỏ qua lệnh.
- STOP luôn được chấp nhận.
- RESET chỉ xóa lỗi, không tự chạy băng. Muốn chạy phải có START.
- Khi camera báo nguy hiểm hoặc mất tín hiệu quá 1 giây, hoặc nút dừng khẩn bấm, ESP32 tự cắt relay băng và không tự chạy lại.
- Nút dừng khẩn cứng cắt nguồn 24V của tải, độc lập với phần mềm.
- Firmware (`esp32/bench_classifier/`) đã làm đủ các quy tắc trên và được kiểm tra bằng mô phỏng (`hil/test_an_toan.py`, 13 ca). Quy tắc camera: nếu `CAM_REQUIRED = 1` (trong `pins.h`) thì chỉ chạy khi camera báo S liên tục; nếu `= 0` (chưa nối camera, thử trên bàn) thì vẫn chạy được, nhưng camera đã gửi D là dừng. **Khi nối camera thật phải đặt `CAM_REQUIRED = 1`.**
- Vật chặn cảm biến E3F quá 3 giây (tính lúc băng chạy) là kẹt: dừng băng, giữ lỗi đến khi RESET.
- Solenoid chỉ chạy khi băng đang chạy và nút dừng khẩn nhả. Xung tối đa 500 ms, nghỉ tối thiểu 300 ms giữa hai lần, nên hai vật cần cách nhau ít nhất khoảng 0,5 s. Hàng đợi 8 lần đẩy theo thứ tự vào trước ra trước. Thời điểm đẩy tính theo thời gian (không phải theo vị trí), nên tỉ lệ đẩy trúng phụ thuộc tốc độ băng (xem `tools/timing_sim.py`).

## Hai đường truyền

| Đường | Cách dùng |
|---|---|
| USB serial | `python server.py --serial COM6`. Máy tính ghi `$CMD...` xuống cổng, ESP32 đọc từng dòng |
| Wi-Fi | ESP32 `POST /api/line`, thân là một hoặc nhiều dòng bản tin. Phản hồi: `{"ok":true,"cmd":"START"}`, `cmd` rỗng nếu không có lệnh. ESP32 chỉ cần gửi lên, không cần chạy server |

## Trạng thái an toàn từ chương trình camera

Chương trình camera ghi ký tự `D` (nguy hiểm) hoặc `S` (an toàn) khoảng 10 lần mỗi giây. Giao diện nhận cùng thông tin đó qua `POST /api/ai` (nội dung `D` hoặc `S`, hoặc JSON `{"state":"D"}`) để hiển thị. Quá 1 giây không nhận được, giao diện hiện MẤT TÍN HIỆU CAMERA và xem như nguy hiểm.

Giao diện chỉ hiển thị trạng thái này. ESP32 phải nhận D hoặc S trực tiếp từ chương trình camera (cổng riêng hoặc Wi-Fi) và tự áp dụng quy tắc 1 giây. Cần chốt cách nối này với người phụ trách camera.

## API của máy chủ

| Đường dẫn | Mô tả |
|---|---|
| `GET /stream` | Trạng thái toàn bộ, đẩy 2 lần mỗi giây (SSE) |
| `GET /api/state` | Cùng nội dung, lấy một lần |
| `GET /api/items?limit=N` | N vật gần nhất (tối đa 5000), dùng cho tab Phân tích |
| `GET /api/export.csv` | File CSV đang ghi |
| `POST /api/line` | ESP32 qua Wi-Fi gửi bản tin, nhận lệnh trong phản hồi |
| `POST /api/cmd` | `{"cmd":"START"}`; trả 409 và `reason` nếu bị chặn |
| `POST /api/ai` | Trạng thái camera `D` hoặc `S` |
| `POST /api/truth` | `{"cls":"M","material":"nhôm"}` thêm nhãn tay; `{"cls":"X"}` ghi một vật bị bỏ sót; `{"undo":true}` hủy nhãn cuối; `{"auto":"nhôm"}` tự gắn nhãn theo vật liệu đang thả, `{"auto":null}` quay lại nhập tay |
| `POST /api/reset` | Đặt lại bộ đếm và kiểm định (file CSV giữ nguyên) |
| `POST /api/sim` | Chỉ khi chạy `--sim`: `{"ev":"danger"\|"estop"\|"esp"\|"jam"\|"auto","on":true}` |

Dữ liệu giả lập ghi vào `events_sim.csv`, dữ liệu thật vào `events.csv`.
