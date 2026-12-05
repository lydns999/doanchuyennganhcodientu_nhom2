"""Server dashboard: nhan ban tin, gom so lieu, day xuong trinh duyet qua SSE, chuyen lenh xuong ESP32.

Chay thu (khong can phan cung):   python server.py --sim
ESP32 noi cap USB:                python server.py --serial COM6
ESP32 noi Wi-Fi:                  python server.py            (ESP32 POST ban tin toi /api/line)
Mo trinh duyet:                   http://localhost:8000

Chi dung thu vien chuan cua Python (pyserial chi can khi dung --serial).

AN TOAN: dashboard khong nam trong duong dung an toan. Nut dung khan la nut cung. Lenh START/STOP tu
giao dien chi la YEU CAU gui toi ESP32; ESP32 phai tu kiem tra tin hieu camera va dung khan truoc khi chay.
Du lieu gia lap duoc ghi vao events_sim.csv, du lieu that vao events.csv (khong tron lan).
"""
import argparse
import json
import os
import random
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "hub"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "he_thong_bang_tai_wifi"))
import zone_store
from sorting_hub import Hub, parse_line, make_line, wilson  # noqa: E402

BIN_S = 10            # do rong moi cot bieu do (giay)
N_BINS = 60           # 60 cot = 10 phut
AI_STALE_S = 1.0      # qua nguong nay khong co ky tu D/S tu AI thi coi la MAT TIN HIEU (xem nhu nguy hiem)
ESP_STALE_S = 3.0     # qua nguong nay khong co STAT tu ESP32 thi bao mat ket noi
LABEL_TTL_S = 90      # nhan dap an (nhap tay) cho khop voi ITEM toi da bao lau
TARGET_N = 200        # so mau toi thieu cho chi tieu do chinh xac
TARGET_ACC = 0.95
PER_MAT_TARGET = 30   # so mau moi vat lieu de so lieu co y nghia
CMD_CONFIRM_S = 4.0   # cho ESP32 xac nhan lenh toi da bao lau
FAULT_HOLD_S = 30.0   # firmware cu khong bao loi trong STAT: coi la con loi trong khoang nay sau ERR,JAM
MAX_ITEMS = 5000

MATERIALS = ("thép", "inox", "nhôm", "đồng", "nhựa", "gỗ")
METAL_MATS = ("thép", "inox", "nhôm", "đồng")
CMDS = ("START", "STOP", "RESET")


class State:
    def __init__(self, csv_path):
        self.lock = threading.RLock()
        self.hub = Hub(csv_path)
        self.csv_path = csv_path
        self.mode = "idle"                 # idle | sim | serial | wifi
        self.t0 = time.time()
        self.writer = None                 # ham ghi 1 dong xuong ESP32 (chi khi noi serial)
        self.cmd_queue = deque()           # lenh cho ESP32 lay qua Wi-Fi hoac bo gia lap
        self.pending = None                # lenh da gui, dang cho ESP32 xac nhan
        self.reset_counts()
        self.esp_ts = 0.0
        self.kick = None                   # co day dang bat (tu STAT)
        self.run = None                    # bang chuyen dang chay (tu STAT), None = firmware chua bao
        self.estop = None                  # nut dung khan dang bam (tu STAT)
        self.fault_flag = None             # co loi (tu STAT)
        self.last_jam = 0.0
        self.camera_frame = b""
        self.camera_time = 0.0
        self.ai_ch = None                  # 'S' / 'D' / None
        self.ai_ts = 0.0
        self.ai_since = 0.0
        self.events = deque(maxlen=40)
        self.labels = deque()              # hang doi nhan nhap tay: (cls, material, thoi_diem)
        self.auto = None                   # vat lieu dang tha (tu gan nhan), None = nhap tay
        self.sim = {"danger_until": 0.0, "estop": False, "esp_on": True, "jam": False, "auto": True}
        self.reset_eval()

    # ---------- khoi tao so lieu ----------
    def reset_eval(self):
        self.matrix = {"MM": 0, "MN": 0, "NM": 0, "NN": 0}   # khoa = that + he_thong
        self.per_mat = {}
        self.misses = 0
        self.labels.clear()

    def reset_counts(self):
        self.metal = self.nonmetal = self.bad = self.jams = 0
        self.history = deque(maxlen=40)
        self.items = deque(maxlen=MAX_ITEMS)
        self.seq = 0
        self.bins = {}
        self.recent = deque(maxlen=600)

    def log(self, level, text):
        self.events.appendleft({"t": time.strftime("%H:%M:%S"), "level": level, "text": text})

    # ---------- nhan ban tin ----------
    def feed(self, line):
        r = parse_line(line)
        with self.lock:
            if r is None:
                if line.strip():
                    self.bad += 1
                return
            kind, f = r
            now = time.time()
            if kind == "ITEM" and len(f) >= 5:
                self._on_item(f, line, now)
            elif kind == "STAT":
                self._on_stat(f, now)
            elif kind == "ERR":
                if f and f[0] == "JAM":
                    self.jams += 1
                    self.last_jam = now
                    self.log("warn", "ESP32 báo vật kẹt")
                else:
                    self.log("warn", "Lỗi từ ESP32: " + (f[0] if f else "?"))

    def _on_item(self, f, line, now):
        try:
            item_id, cls, e3f, lj = int(f[0]), f[1], int(f[2]), int(f[3])
        except ValueError:
            self.bad += 1
            return
        if cls not in ("M", "N"):
            self.bad += 1
            return
        self._expire_labels(now)
        truth, mat = "", ""
        if self.auto:                                   # tu gan nhan theo vat lieu dang tha
            truth, mat = ("M" if self.auto in METAL_MATS else "N"), self.auto
        elif self.labels:                               # nhan nhap tay
            truth, mat, _ = self.labels.popleft()
        if truth:
            self.matrix[truth + cls] += 1
            pm = self.per_mat.setdefault(mat or "(chưa chọn)", [0, 0])
            pm[1] += 1
            pm[0] += (truth == cls)
        self.hub.feed(line, cls_true=truth, material=mat)
        if cls == "M":
            self.metal += 1
        else:
            self.nonmetal += 1
        b = int(now // BIN_S) * BIN_S
        d = self.bins.setdefault(b, [0, 0])
        d[0 if cls == "M" else 1] += 1
        self.recent.append(now)
        rec = {"id": item_id, "t": time.strftime("%H:%M:%S"), "cls": cls, "e3f": e3f, "lj": lj,
               "truth": truth, "mat": mat}
        self.history.appendleft(rec)
        self.items.append(rec)
        self.seq += 1

    def _on_stat(self, f, now):
        was_run = self.run
        self.esp_ts = now
        self.kick = (f[3] == "1") if len(f) > 3 else None
        if len(f) > 4:
            self.run = f[4] == "1"
        if len(f) > 5:
            e = f[5] == "1"
            if self.estop is not None and e != self.estop:
                self.log("danger" if e else "ok", "Nút dừng khẩn được bấm" if e else "Nút dừng khẩn đã nhả")
            self.estop = e
        if len(f) > 6:
            fl = f[6] == "1"
            if self.fault_flag is not None and fl != self.fault_flag:
                self.log("warn" if fl else "ok", "ESP32 báo có lỗi" if fl else "Lỗi đã được xóa")
            self.fault_flag = fl
        if was_run is not None and self.run is not None and was_run != self.run:
            self.log("ok" if self.run else "warn", "Băng chuyền chạy" if self.run else "Băng chuyền dừng")
        self._check_pending(now)

    def _expire_labels(self, now):
        while self.labels and now - self.labels[0][2] > LABEL_TTL_S:
            self.labels.popleft()
            self.log("warn", "Một nhãn đáp án quá hạn (không có vật khớp), đã bỏ")

    # ---------- trang thai dan xuat ----------
    def _fault(self, now):
        if self.fault_flag is not None:
            return self.fault_flag
        return bool(self.last_jam and now - self.last_jam < FAULT_HOLD_S)

    def _ai(self, now):
        age = now - self.ai_ts if self.ai_ts else None
        if self.ai_ch is None:
            return "NONE", age
        if age is not None and age > AI_STALE_S:
            return "STALE", age
        return {"D": "DANGER", "W": "WARNING", "S": "SAFE"}[self.ai_ch], age

    def _can(self, now):
        esp = bool(self.esp_ts and now - self.esp_ts < ESP_STALE_S)
        ai = self._ai(now)[0]
        fault = self._fault(now)
        why = {"start": "", "stop": "", "reset": ""}
        if not esp:
            why = {k: "Chưa kết nối ESP32" for k in why}
        else:
            if self.estop:
                why["start"] = "Nút dừng khẩn đang bấm"
            elif ai != "SAFE":
                why["start"] = "Camera chưa báo an toàn"
            elif fault:
                why["start"] = "Đang có lỗi, bấm RESET trước"
            elif self.run:
                why["start"] = "Băng chuyền đang chạy"
            if self.run is False:
                why["stop"] = "Băng chuyền đã dừng"
            if not fault:
                why["reset"] = "Không có lỗi cần xóa"
            elif self.estop:
                why["reset"] = "Nhả nút dừng khẩn trước"
            elif ai != "SAFE":
                why["reset"] = "Camera chưa báo an toàn"
        return {"can": {k: why[k] == "" for k in why}, "why": why}

    def _check_pending(self, now):
        p = self.pending
        if not p:
            return
        done = {"START": self.run is True, "STOP": self.run is False, "RESET": not self._fault(now)}[p["cmd"]]
        if done:
            self.log("ok", f"ESP32 đã xác nhận lệnh {p['cmd']}")
            self.pending = None
        elif now - p["t"] > CMD_CONFIRM_S:
            self.log("warn", f"ESP32 không xác nhận lệnh {p['cmd']}")
            self.pending = None

    # ---------- lenh dieu khien ----------
    def command(self, cmd):
        """Tra ve (ok, ly_do). Chan theo lien dong de nguoi dung khong bam nham; ESP32 van phai tu kiem tra."""
        cmd = (cmd or "").upper()
        if cmd not in CMDS:
            return False, "Lệnh không hợp lệ"
        with self.lock:
            now = time.time()
            c = self._can(now)
            if not c["can"][cmd.lower()]:
                return False, c["why"][cmd.lower()]
            if self.writer:
                try:
                    self.writer(make_line("CMD," + cmd))
                except Exception as e:                      # cong COM bi rut giua chung
                    return False, "Không ghi được xuống cổng COM: " + str(e)
            elif cmd not in self.cmd_queue:
                self.cmd_queue.append(cmd)
            self.pending = {"cmd": cmd, "t": now}
            self.log("info", f"Đã gửi lệnh {cmd}")
            return True, ""

    def take_cmd(self):
        with self.lock:
            return self.cmd_queue.popleft() if self.cmd_queue else ""

    # ---------- nhan dap an ----------
    def add_label(self, cls, material=""):
        cls = (cls or "").upper()[:1]
        with self.lock:
            if cls == "X":                      # vat da tha nhung he thong khong phat hien
                self.misses += 1
                self.log("warn", "Ghi nhận 1 vật bị bỏ sót")
                return True
            if cls not in ("M", "N"):
                return False
            if len(self.labels) >= 5:
                self.log("warn", "Đang có 5 nhãn chờ khớp: kiểm tra có vật bị bỏ sót không")
            self.labels.append((cls, (material or "")[:20], time.time()))
            return True

    def undo_label(self):
        with self.lock:
            if self.labels:
                self.labels.pop()
                return True
            return False

    def set_auto(self, material):
        with self.lock:
            if material in (None, "", "off"):
                if self.auto:
                    self.log("info", "Tắt tự gắn nhãn, chuyển sang nhập tay")
                self.auto = None
                return True
            if material not in MATERIALS:
                return False
            if material != self.auto:
                self.log("info", f"Đang thả: {material} (tự gắn nhãn {'kim loại' if material in METAL_MATS else 'phi kim'})")
            self.auto = material
            self.labels.clear()
            return True

    def eval_snapshot(self):
        mm, mn, nm, nn = (self.matrix[k] for k in ("MM", "MN", "NM", "NN"))
        n = mm + mn + nm + nn
        ok = mm + nn
        lo, hi = wilson(ok, n)
        pm = {m: {"n": 0, "ok": 0} for m in MATERIALS}
        for k, v in self.per_mat.items():
            pm[k] = {"n": v[1], "ok": v[0]}
        return {"n": n, "correct": ok, "acc": (ok / n) if n else None, "lo": lo, "hi": hi,
                "matrix": {"MM": mm, "MN": mn, "NM": nm, "NN": nn}, "per_mat": pm,
                "queue": len(self.labels), "misses": self.misses, "auto": self.auto,
                "target_n": TARGET_N, "target_acc": TARGET_ACC, "per_target": PER_MAT_TARGET}

    # ---------- AI (camera) ----------
    def set_ai(self, ch):
        ch = (ch or "").upper()[:1]
        if ch not in ("S", "W", "D"):
            return False
        with self.lock:
            now = time.time()
            if ch != self.ai_ch:
                self.ai_since = now
                self.log({"D":"danger", "W":"warn", "S":"ok"}[ch],
                         {"D":"Camera: vùng nguy hiểm", "W":"Camera: vùng cảnh báo", "S":"Camera: vùng an toàn"}[ch])
            self.ai_ch, self.ai_ts = ch, now
        return True

    # ---------- bo gia lap: su kien tu giao dien ----------
    def sim_event(self, j):
        with self.lock:
            if self.mode != "sim":
                return False
            ev, s, now = j.get("ev"), self.sim, time.time()
            if ev == "danger":
                s["danger_until"] = now + 6
            elif ev == "estop":
                s["estop"] = bool(j.get("on"))
            elif ev == "esp":
                s["esp_on"] = bool(j.get("on"))
            elif ev == "jam":
                s["jam"] = True
            elif ev == "auto":
                s["auto"] = bool(j.get("on"))
            else:
                return False
            return True

    # ---------- xuat so lieu ----------
    def items_list(self, limit):
        with self.lock:
            return list(self.items)[-limit:]

    def snapshot(self):
        with self.lock:
            now = time.time()
            self._expire_labels(now)
            self._check_pending(now)
            ai, ai_age = self._ai(now)
            esp_ok = bool(self.esp_ts and now - self.esp_ts < ESP_STALE_S)
            cur = int(now // BIN_S) * BIN_S
            bins = []
            for i in range(N_BINS):
                t = cur - (N_BINS - 1 - i) * BIN_S
                m, n = self.bins.get(t, [0, 0])
                bins.append({"t": t, "m": m, "n": n})
            c = self._can(now)
            pend = {"cmd": self.pending["cmd"], "age": now - self.pending["t"]} if self.pending else None
            return {
                "now": now, "mode": self.mode, "simulated": self.mode == "sim", "uptime": now - self.t0,
                "esp": {"connected": esp_ok, "age": (now - self.esp_ts) if self.esp_ts else None, "kick": self.kick},
                "ai": {"state": ai, "age": ai_age, "since": (now - self.ai_since) if self.ai_since else None},
                "ctl": {"run": self.run, "estop": self.estop, "fault": self._fault(now), "pending": pend,
                        "can": c["can"], "why": c["why"]},
                "counts": {"metal": self.metal, "nonmetal": self.nonmetal, "total": self.metal + self.nonmetal,
                           "bad": self.bad, "jams": self.jams},
                "rate": sum(1 for x in self.recent if now - x <= 60), "bins": bins, "seq": self.seq,
                "history": list(self.history)[:40], "events": list(self.events)[:40],
                "eval": self.eval_snapshot(),
            }

    def reset(self):
        with self.lock:
            self.reset_counts()
            self.reset_eval()
            self.log("info", "Đã đặt lại bộ đếm và kiểm định (file CSV vẫn giữ nguyên)")


# ============ nguon du lieu ============
def sim_thread(st):
    """Bo gia lap ESP32 + camera: STAT, ITEM, ky tu D/S. Nhan lenh START/STOP/RESET nhu ESP32 that."""
    rng = random.Random()
    st.mode = "sim"
    s = st.sim
    run, fault, restart = True, False, False
    esp_ms, t_prev = 0, time.time()
    t_next_item, t_next_stat = t_prev + 2, 0
    next_danger = t_prev + rng.uniform(20, 35)
    safe_since = t_prev
    item_id = cnt_m = cnt_n = 0
    while True:
        now = time.time()
        esp_ms += int((now - t_prev) * 1000)
        t_prev = now
        if s["auto"] and now >= next_danger:
            s["danger_until"] = now + rng.uniform(4, 7)
            next_danger = now + rng.uniform(25, 50)
        danger = now < s["danger_until"]
        st.set_ai("D" if danger else "S")
        estop, esp_on = s["estop"], s["esp_on"]
        while True:                                       # lenh tu giao dien
            c = st.take_cmd()
            if not c:
                break
            if not esp_on:
                continue
            if c == "START" and not danger and not estop and not fault:
                run, restart = True, False
            elif c == "STOP":
                run, restart = False, False
            elif c == "RESET" and not danger and not estop:
                fault = False
        if s["jam"]:
            s["jam"] = False
            if esp_on:
                fault, run, restart = True, False, False
                st.feed(make_line("ERR,JAM"))
        if danger or estop:                               # luat an toan cua ESP32 gia lap
            if run:
                run = False
            restart = s["auto"]
            safe_since = now
        elif restart and now - safe_since > 3 and not fault:
            run, restart = True, False
        if esp_on and now >= t_next_stat:
            st.feed(make_line(f"STAT,{esp_ms},{cnt_m},{cnt_n},1,{int(run)},{int(estop)},{int(fault)}"))
            t_next_stat = now + 1
        if esp_on and run and not danger and not estop and not fault and now >= t_next_item:
            item_id += 1
            mat = st.auto or rng.choice(["thép", "thép", "inox", "nhôm", "nhôm", "đồng", "nhựa", "nhựa", "gỗ"])
            true_metal = mat in METAL_MATS
            p_detect = {"thép": 1.0, "inox": 0.95, "nhôm": 0.72, "đồng": 0.7}.get(mat, 0.01)   # gia dinh cua bo gia lap
            metal = rng.random() < p_detect
            if not st.auto:
                st.add_label("M" if true_metal else "N", mat)       # nguoi do go dap an truoc khi tha vat
            e3f = rng.randint(180, 320)
            lj = rng.randint(100, e3f) if metal else 0
            st.feed(make_line(f"ITEM,{item_id},{'M' if metal else 'N'},{e3f},{lj},{esp_ms}"))
            cnt_m += metal
            cnt_n += (not metal)
            t_next_item = now + rng.uniform(2.2, 4.2)
        time.sleep(0.1)


def serial_thread(st, port, baud):
    try:
        import serial
    except ImportError:
        st.log("danger", "Chưa cài pyserial: pip install pyserial")
        print("Can cai pyserial: pip install pyserial")
        return
    st.mode = "serial"
    while True:
        try:
            with serial.Serial(port, baud, timeout=1) as s:
                st.writer = lambda line, _s=s: _s.write((line + "\n").encode("ascii"))
                st.log("ok", f"Đã mở {port}")
                while True:
                    line = s.readline().decode("ascii", errors="ignore")
                    if line:
                        st.feed(line)
        except Exception as e:  # mat ket noi: thu lai
            st.writer = None
            st.log("warn", f"Mất cổng {port}: {e}")
            time.sleep(2)


# ============ HTTP ============
class QuietServer(ThreadingHTTPServer):
    """Trinh duyet dong tab hoac tai lai trang se cat ket noi: day la binh thuong, khong in traceback."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    state: State = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        st = self.state
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif u.path == "/camera.jpg":
            with st.lock:
                frame = st.camera_frame if time.monotonic() - st.camera_time < AI_STALE_S else b""
            self._send(200 if frame else 204, frame, "image/jpeg")
        elif u.path == "/api/state":
            self._send(200, json.dumps(st.snapshot()))
        elif u.path == "/api/items":
            try:
                limit = max(1, min(MAX_ITEMS, int(parse_qs(u.query).get("limit", ["500"])[0])))
            except ValueError:
                limit = 500
            self._send(200, json.dumps({"seq": st.seq, "items": st.items_list(limit)}))
        elif u.path == "/api/export.csv":
            st.hub._f.flush()
            with open(st.csv_path, "rb") as f:
                self._send(200, f.read(), "text/csv; charset=utf-8",
                           {"Content-Disposition": 'attachment; filename="events.csv"'})
        elif u.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(("data: " + json.dumps(st.snapshot()) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(0.5)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        else:
            self._send(404, '{"error":"not found"}')

    def _json(self, raw):
        try:
            j = json.loads(raw.decode("utf-8") or "{}")
            return j if isinstance(j, dict) else {}
        except Exception:
            return {}

    def do_POST(self):
        st = self.state
        n = int(self.headers.get("Content-Length") or 0)
        if urlparse(self.path).path == "/api/camera" and not 0 <= n <= 512000:
            self._send(413, "{}")
            return
        if urlparse(self.path).path == "/api/zones":
            if not 0 < n <= 32000:
                self.close_connection = True
                self._send(413, "{}")
                return
            if self.headers.get_content_type() != "application/json":
                self.close_connection = True
                self._send(415, "{}")
                return
        raw = self.rfile.read(n) if n else b""
        path = urlparse(self.path).path
        if path == "/api/line":
            # ESP32 noi Wi-Fi: gui cac dong ban tin; phan hoi co the kem 1 lenh cho ESP32
            with st.lock:
                if st.mode == "idle":
                    st.mode = "wifi"
                    st.log("ok", "ESP32 gửi dữ liệu qua Wi-Fi")
            for ln in raw.decode("ascii", errors="ignore").splitlines():
                if ln.strip():
                    st.feed(ln)
            self._send(200, json.dumps({"ok": True, "cmd": st.take_cmd()}))
        elif path == "/api/zones":
            with st.lock:
                live = st.mode != "sim" and st.camera_frame and time.monotonic() - st.camera_time < AI_STALE_S
            if not live:
                self._send(409, json.dumps({"error": "Chờ camera trực tiếp rồi lưu lại."}))
                return
            data = self._json(raw)
            try:
                kind, points = data.get("kind"), data.get("points")
                zone_store.validate_polygon(kind, points)
                zone_store.update_zones(kind, points)
            except ValueError as exc:
                self._send(400, json.dumps({"error": str(exc)}))
                return
            except OSError:
                self._send(500, json.dumps({"error": "Không ghi được zones.json."}))
                return
            self._send(200, '{"ok":true}')
        elif path == "/api/cmd":
            ok, why = st.command(self._json(raw).get("cmd"))
            self._send(200 if ok else 409, json.dumps({"ok": ok, "reason": why}))
        elif path == "/api/camera":
            ch = self.headers.get("X-Camera-State")
            if ch not in ("S", "W", "D") or (not raw and ch != "D") or (raw and not (raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"))):
                self._send(400, "{}")
                return
            with st.lock:
                if st.mode == "sim":
                    self._send(409, "{}")
                    return
                st.camera_frame = raw
                st.camera_time = time.monotonic()
                st.set_ai(ch)
            self._send(200, "{}")
        elif path == "/api/ai":
            # Chap nhan {"state":"D"} / {"ch":"S"} hoac chuoi tho "D" / "S"
            ch = ""
            try:
                j = json.loads(raw.decode("utf-8") or "{}")
                ch = j.get("state") or j.get("ch") or ""
            except Exception:
                ch = raw.decode("ascii", errors="ignore").strip()
            ok = st.set_ai(ch)
            self._send(200 if ok else 400, json.dumps({"ok": ok}))
        elif path == "/api/truth":
            j = self._json(raw)
            if "auto" in j:
                ok = st.set_auto(j.get("auto"))
            elif j.get("undo"):
                ok = st.undo_label()
            else:
                ok = st.add_label(j.get("cls"), j.get("material", ""))
            self._send(200 if ok else 400, json.dumps({"ok": ok}))
        elif path == "/api/sim":
            ok = st.sim_event(self._json(raw))
            self._send(200 if ok else 400, json.dumps({"ok": ok}))
        elif path == "/api/reset":
            st.reset()
            self._send(200, '{"ok":true}')
        else:
            self._send(404, '{"error":"not found"}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="dung bo gia lap (ghi events_sim.csv)")
    ap.add_argument("--serial", metavar="COM", help="cong serial cua ESP32, vi du COM6 hoac /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--csv", default=None, help="file CSV (mac dinh: events_sim.csv khi --sim, events.csv khi khac)")
    a = ap.parse_args()
    csv_path = a.csv or os.path.join(HERE, "events_sim.csv" if a.sim else "events.csv")
    st = State(csv_path)
    Handler.state = st
    if a.sim:
        threading.Thread(target=sim_thread, args=(st,), daemon=True).start()
    elif a.serial:
        threading.Thread(target=serial_thread, args=(st, a.serial, a.baud), daemon=True).start()
    else:
        st.log("info", "Chờ ESP32 gửi dữ liệu qua Wi-Fi (POST /api/line) hoặc chạy với --serial COMx, --sim")
    srv = QuietServer(("0.0.0.0", a.port), Handler)
    srv.daemon_threads = True
    print(f"Dashboard: http://localhost:{a.port}   (Ctrl+C de dung)   CSV: {csv_path}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        st.hub.close()


if __name__ == "__main__":
    main()

