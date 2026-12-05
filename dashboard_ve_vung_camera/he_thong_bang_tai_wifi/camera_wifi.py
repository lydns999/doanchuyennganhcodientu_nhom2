"""
He thong canh bao vung nguy hiem - phan laptop
Webcam (dat nhin tu tren xuong) -> YOLOv8 -> doi chieu voi cac vung do nguoi dung ve
-> gui ky tu S/W/D cho ESP32 qua UDP/Wi-Fi

Phim tat tren cua so camera:
  d      : ve vung DANGER  (click chuot trai de them dinh da giac)
  w      : ve vung WARNING
  Enter  : chot vung dang ve (can it nhat 3 dinh), tu dong luu vao zones.json
  u      : bo dinh vua them
  x      : xoa tat ca cac vung
  f      : bat/tat toan man hinh
  ESC/q  : thoat

Cai dat:  pip install ultralytics
Chay:     python camera_wifi.py
"""

import zone_store
import os
import sys
import time

import cv2
import numpy as np
import socket
import threading
import urllib.request

DASHBOARD_URL = "http://127.0.0.1:8765"

class DashboardPreview:
    """Chỉ giữ khung mới nhất; HTTP và nén JPEG chạy ngoài vòng gửi UDP."""
    def __init__(self):
        self.cv = threading.Condition()
        self.latest = None
        self.closed = False
        self.next_frame = 0
        self.last_state = None
        self.worker = threading.Thread(target=self.run, daemon=True)
        self.worker.start()

    def publish(self, frame, state):
        now = time.monotonic()
        if now < self.next_frame and state == self.last_state and frame is not None:
            return
        self.next_frame = now + 0.15
        self.last_state = state
        with self.cv:
            self.latest = (None if frame is None else frame.copy(), state, now)
            self.cv.notify()

    def close(self):
        with self.cv:
            self.latest = (None, "D", time.monotonic())
            self.closed = True
            self.cv.notify()
        self.worker.join(timeout=2)

    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.latest is not None)
                frame, state, stamp = self.latest
                self.latest = None
                closing = self.closed
            data = b""
            try:
                if frame is not None:
                    h, w = frame.shape[:2]
                    if w > 800:
                        frame = cv2.resize(frame, (800, max(1, h * 800 // w)))
                    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if not ok:
                        continue
                    data = jpg.tobytes()
                if time.monotonic() - stamp < 0.8:
                    req = urllib.request.Request(DASHBOARD_URL + "/api/camera", data=data,
                        headers={"Content-Type": "image/jpeg", "X-Camera-State": state})
                    with urllib.request.urlopen(req, timeout=0.5) as resp:
                        resp.read()
            except (OSError, cv2.error):
                pass
            if closing:
                return

import torch
from ultralytics import YOLO

# ======================= CAU HINH =======================
ESP32_IP = ""           # De trong de nhap IP tu Serial Monitor khi chay
CAM_PORT = 42170

CAM_INDEX = 0           # 0 thuong la camera laptop, 1 la C270 cam ngoai
FRAME_W, FRAME_H = 1280, 720   # C270 toi da 1280x720; neu may cham thi dat lai 640, 480
START_FULLSCREEN = True        # mo cua so toan man hinh; nhan f de bat/tat

MODEL_PATH = "yolov8n.pt"  # Model COCO mac dinh: lop 0 la nguoi. Doi neu dung model rieng.
CONF = 0.5
IMG_SIZE = 640
TARGET_CLASSES = [0]   # None = moi lop. Test voi yolov8n.pt thi dat [0] (person)

# Ban tay tinh la "nam trong vung" khi phan dien tich khung bao nam trong vung >= gia tri nay
OVERLAP_MIN = 0.05

SEND_INTERVAL = 0.1     # gui trang thai moi 0,1 giay (heartbeat)
RELEASE_FRAMES = 5      # so khung hinh lien tiep de ha muc nguy hiem xuong
MAX_CAM_FAILS = 100     # so lan doc camera loi lien tiep truoc khi thoat

WINDOW = "Danger zone"
# ========================================================

PRIORITY = {"S": 0, "W": 1, "D": 2}
COLORS = {"S": (0, 200, 0), "W": (0, 255, 255), "D": (0, 0, 255)}  # BGR


# ----------------------- Wi-Fi UDP -----------------------
def send(sock, state):
    if sock is None:
        return True
    try:
        sock.send(state.encode("ascii"))
        return True
    except OSError as e:
        print(f"Loi gui Wi-Fi: {e}")
        return False


# ----------------------- Vung -----------------------
# Vung luu theo toa do chuan hoa (0-1) nen khong phu thuoc do phan giai.
def to_px(poly, w, h):
    return np.array([[int(x * w), int(y * h)] for x, y in poly], dtype=np.int32)


def build_masks(zones, w, h):
    masks = {}
    for z in ("D", "W"):
        m = np.zeros((h, w), dtype=np.uint8)
        for poly in zones[z]:
            cv2.fillPoly(m, [to_px(poly, w, h)], 255)
        masks[z] = m
    return masks


def zone_of_box(masks, x1, y1, x2, y2):
    h, w = masks["D"].shape
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return "S"
    area = (x2 - x1) * (y2 - y1)
    for z in ("D", "W"):  # Danger uu tien truoc Warning
        roi = masks[z][y1:y2, x1:x2]
        if cv2.countNonZero(roi) / area >= OVERLAP_MIN:
            return z
    return "S"


class ZoneEditor:
    def __init__(self):
        self.mode = None
        self.points = []
        self.view = (0, 0, FRAME_W, FRAME_H)  # (ox, oy, rong, cao) cua anh trong cua so

    def start(self, mode):
        self.mode = mode
        self.points = []
        print(f"Dang ve vung {'DANGER' if mode == 'D' else 'WARNING'}: click de them dinh, Enter de chot")

    def on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and self.mode:
            ox, oy, vw, vh = self.view
            u, v = (x - ox) / vw, (y - oy) / vh
            if 0 <= u <= 1 and 0 <= v <= 1:
                self.points.append((u, v))

    def undo(self):
        if self.points:
            self.points.pop()

    def finish(self, zones):
        """Tra ve True neu them duoc 1 vung moi."""
        ok = False
        if self.mode and len(self.points) >= 3:
            try:
                zones.update(zone_store.update_zones(self.mode, self.points))
                ok = True
            except (OSError, ValueError) as exc:
                print(exc)
                return False
        elif self.mode:
            print("Can it nhat 3 dinh de tao vung.")
        self.mode, self.points = None, []
        return ok

    def cancel(self):
        self.mode, self.points = None, []


def draw_zones(frame, zones, editor):
    h, w = frame.shape[:2]
    overlay = frame.copy()
    for z in ("D", "W"):
        for poly in zones[z]:
            cv2.fillPoly(overlay, [to_px(poly, w, h)], COLORS[z])
    cv2.addWeighted(overlay, 0.25, frame, 0.75, 0, frame)
    for z in ("D", "W"):
        for poly in zones[z]:
            cv2.polylines(frame, [to_px(poly, w, h)], True, COLORS[z], 2)
    if editor.mode and editor.points:
        col = COLORS[editor.mode]
        pts = to_px(editor.points, w, h)
        cv2.polylines(frame, [pts], False, col, 2)
        for p in pts:
            cv2.circle(frame, tuple(int(v) for v in p), 4, col, -1)


def render(frame, editor):
    """Phong to khung hinh vua cua so (giu ti le), tra ve anh de hien thi."""
    h, w = frame.shape[:2]
    try:
        _, _, ww, wh = cv2.getWindowImageRect(WINDOW)
    except cv2.error:
        ww, wh = 0, 0
    if ww <= 0 or wh <= 0:
        editor.view = (0, 0, w, h)
        return frame
    scale = min(ww / w, wh / h)
    nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
    ox, oy = (ww - nw) // 2, (wh - nh) // 2
    canvas = np.zeros((wh, ww, 3), dtype=np.uint8)
    canvas[oy:oy + nh, ox:ox + nw] = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    editor.view = (ox, oy, nw, nh)
    return canvas


# ----------------------- Loc trang thai -----------------------
class StateFilter:
    """Len muc nguy hiem hon: ap dung ngay.
    Ha xuong muc an toan hon: phai thay on dinh `release_frames` khung hinh lien tiep."""

    def __init__(self, release_frames):
        self.release_frames = release_frames
        self.state = "D"        # khoi dong o trang thai an toan nhat (dung)
        self.candidate = None
        self.count = 0

    def update(self, raw):
        if PRIORITY[raw] > PRIORITY[self.state]:
            self.state = raw
            self.candidate, self.count = None, 0
        elif raw == self.state:
            self.candidate, self.count = None, 0
        else:
            if raw == self.candidate:
                self.count += 1
            else:
                self.candidate, self.count = raw, 1
            if self.count >= self.release_frames:
                self.state = raw
                self.candidate, self.count = None, 0
        return self.state


# ----------------------- Main -----------------------
def main():
    host = ESP32_IP or input("IP ESP32 (Enter = chi thu camera tren laptop): ").strip()
    sock = None
    if host:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect((host, CAM_PORT))
    send(sock, "D")

    device = 0 if torch.cuda.is_available() else "cpu"
    use_half = device != "cpu"
    print("Chay YOLO tren:", "GPU" if use_half else "CPU")

    model = YOLO(MODEL_PATH)
    model.predict(
        np.zeros((FRAME_H, FRAME_W, 3), dtype=np.uint8),
        imgsz=IMG_SIZE, device=device, half=use_half, verbose=False,
    )

    cap = cv2.VideoCapture(CAM_INDEX, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
    if not cap.isOpened():
        print(f"Khong mo duoc camera so {CAM_INDEX}. Thu doi CAM_INDEX.")
        send(sock, "D")
        if sock is not None:
            sock.close()
        sys.exit(1)

    zone_version = zone_store.revision()
    zones = zone_store.read_zones()
    editor = ZoneEditor()
    show_editor = "--ui" not in sys.argv
    fullscreen = False
    if show_editor:
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(WINDOW, editor.on_mouse)
    preview = DashboardPreview()

    masks = None
    mask_size = None
    sf = StateFilter(RELEASE_FRAMES)
    last_sent, last_state = 0.0, None
    cam_fails = 0
    fps, t_prev = 0.0, time.monotonic()
    dirty = True

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                # Mat hinh = khong the biet co nguoi hay khong -> bao nguy hiem
                cam_fails += 1
                preview.publish(None, "D")
                sf.update("D")
                if not send(sock, "D"):
                    break
                if cam_fails > MAX_CAM_FAILS:
                    print("Camera loi lien tuc, thoat.")
                    break
                time.sleep(0.05)
                continue
            cam_fails = 0

            h, w = frame.shape[:2]
            current_version = zone_store.revision()
            if zone_version != current_version:
                zones = zone_store.read_zones()
                zone_version = current_version
                dirty = True
            if dirty or mask_size != (w, h):
                masks = build_masks(zones, w, h)
                mask_size = (w, h)
                dirty = False

            # Nhan dien tren khung hinh goc (chua ve de len)
            result = model.predict(
                frame, conf=CONF, imgsz=IMG_SIZE, device=device,
                half=use_half, classes=TARGET_CLASSES, verbose=False,
            )[0]

            raw = "S"
            boxes = []
            for box in result.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                z = zone_of_box(masks, x1, y1, x2, y2)
                boxes.append((x1, y1, x2, y2, z))
                if PRIORITY[z] > PRIORITY[raw]:
                    raw = z

            state = sf.update(raw if zones["D"] else "D")

            now = time.monotonic()
            if state != last_state or now - last_sent >= SEND_INTERVAL:
                if not send(sock, state):
                    break
                last_sent, last_state = now, state

            # ---- Hien thi ----
            draw_zones(frame, zones, editor)
            for x1, y1, x2, y2, z in boxes:
                cv2.rectangle(frame, (x1, y1), (x2, y2), COLORS[z], 2)

            fps = 0.9 * fps + 0.1 * (1.0 / max(now - t_prev, 1e-6))
            t_prev = now
            cv2.putText(frame, f"State: {state}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, COLORS[state], 2)
            cv2.putText(frame, f"{fps:.0f} FPS", (w - 90, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            if not zones["D"]:
                cv2.putText(frame, "CHUA CO VUNG D: nhan d de ve, Enter de luu", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
            if editor.mode:
                name = "DANGER" if editor.mode == "D" else "WARNING"
                cv2.putText(frame, f"Dang ve {name}: click them dinh, Enter chot",
                            (10, h - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLORS[editor.mode], 2)
            preview.publish(frame, state)
            if not show_editor:
                continue
            cv2.putText(frame, "d:Danger w:Warning Enter:chot u:undo x:xoa f:toan man hinh q:thoat",
                        (10, h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
            cv2.imshow(WINDOW, render(frame, editor))

            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                break
            elif key == ord("d"):
                editor.start("D")
            elif key == ord("w"):
                editor.start("W")
            elif key in (13, 10):
                if editor.finish(zones):
                    dirty = True
            elif key == ord("u"):
                editor.undo()
            elif key == ord("f"):
                fullscreen = not fullscreen
                cv2.setWindowProperty(
                    WINDOW, cv2.WND_PROP_FULLSCREEN,
                    cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL,
                )
            elif key == ord("x"):
                zones = zone_store.update_zones()
                editor.cancel()
                dirty = True
    finally:
        # Thoat chuong trinh = dung o trang thai an toan
        for _ in range(3 if sock is not None else 0):
            try:
                sock.send(b"D")
            except OSError:
                break
            time.sleep(0.02)
        preview.close()
        cap.release()
        if sock is not None:
            sock.close()
        if show_editor:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

