import time
import cv2
import serial
from ultralytics import YOLO

PORT = "COM3"        # xem trong Device Manager hoặc Arduino IDE
CAM_INDEX = 1        # C270
MODEL_PATH = "best.pt"
CONF = 0.5

# Vùng theo chiều dọc khung hình (0 = trên cùng, gần băng tải)
DANGER_Y = 0.33
WARNING_Y = 0.66

ser = serial.Serial(PORT, 115200, timeout=0.01)
time.sleep(2)  # chờ ESP32 reset sau khi mở cổng

model = YOLO(MODEL_PATH)
cap = cv2.VideoCapture(CAM_INDEX, cv2.CAP_DSHOW)

def zone_of(cy_ratio):
    if cy_ratio < DANGER_Y:
        return "D"
    if cy_ratio < WARNING_Y:
        return "W"
    return "S"

PRIORITY = {"S": 0, "W": 1, "D": 2}
last_send = 0

while True:
    ok, frame = cap.read()
    if not ok:
        break
    h, w = frame.shape[:2]

    state = "S"
    for r in model(frame, conf=CONF, verbose=False)[0].boxes:
        x1, y1, x2, y2 = r.xyxy[0].tolist()
        z = zone_of(((y1 + y2) / 2) / h)
        if PRIORITY[z] > PRIORITY[state]:
            state = z

    if time.time() - last_send > 0.1:
        ser.write(state.encode())
        last_send = time.time()
        while ser.in_waiting:
            print(ser.readline().decode(errors="ignore").strip())

    cv2.line(frame, (0, int(h * DANGER_Y)), (w, int(h * DANGER_Y)), (0, 0, 255), 1)
    cv2.line(frame, (0, int(h * WARNING_Y)), (w, int(h * WARNING_Y)), (0, 255, 255), 1)
    cv2.putText(frame, state, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
    cv2.imshow("Danger zone", frame)
    if cv2.waitKey(1) & 0xFF == 27:  # ESC
        break

ser.write(b"D")
cap.release()
ser.close()
cv2.destroyAllWindows()