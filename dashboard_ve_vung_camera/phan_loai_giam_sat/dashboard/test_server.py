"""Kiem thu logic server (khong can mang that): ghep nhan, tu gan nhan, ma tran, Wilson, het han,
STAT -> trang thai bang chuyen, lien dong lenh START/STOP/RESET, cong COM, ESP32 Wi-Fi qua HTTP."""
import json
import os
import tempfile
import threading
import time
import urllib.request
import urllib.error

import server
from sorting_hub import make_line


def new_state():
    return server.State(os.path.join(tempfile.mkdtemp(), "e.csv"))


def stat(run=0, estop=0, fault=0, ms=1000):
    return make_line(f"STAT,{ms},0,0,1,{run},{estop},{fault}")


def test_labels():
    st = new_state()
    # 1) nhap tay, ghep dung thu tu: 3 nhan (M, N, M) -> 3 ITEM (M, N, N): dung 2/3
    for c, m in (("M", "thép"), ("N", "nhựa"), ("M", "nhôm")):
        assert st.add_label(c, m)
    for i, c in enumerate("MNN", 1):
        st.feed(make_line(f"ITEM,{i},{c},250,{150 if c == 'M' else 0},{i * 1000}"))
    e = st.snapshot()["eval"]
    assert e["n"] == 3 and e["correct"] == 2 and e["matrix"]["MN"] == 1, e
    assert e["per_mat"]["nhôm"] == {"n": 1, "ok": 0}, e["per_mat"]
    assert set(server.MATERIALS) <= set(e["per_mat"]), "phai co du 6 vat lieu, ke ca vat lieu chua do"
    # 2) nhan khong hop le, huy, bo sot
    assert not st.add_label("Q") and not st.undo_label()
    st.add_label("M", "thép")
    assert st.undo_label() and st.snapshot()["eval"]["queue"] == 0
    st.add_label("X")
    assert st.snapshot()["eval"]["misses"] == 1
    # 3) ITEM khong co nhan van dem nhung khong tinh kiem dinh
    before = st.snapshot()["counts"]["total"]
    st.feed(make_line("ITEM,9,M,200,100,9000"))
    s = st.snapshot()
    assert s["counts"]["total"] == before + 1 and s["eval"]["n"] == 3
    # 4) nhan het han
    server.LABEL_TTL_S = 0.05
    st.add_label("N", "gỗ")
    time.sleep(0.12)
    assert st.snapshot()["eval"]["queue"] == 0
    server.LABEL_TTL_S = 90
    # 5) ban tin sai checksum va ban tin hong
    st.feed("$ITEM,1,M,1,1,1*00")
    st.feed(make_line("ITEM,abc,M,1,1,1"))
    st.feed(make_line("ITEM,5,Q,1,1,1"))
    assert st.snapshot()["counts"]["bad"] == 3
    # 6) AI: D/S, rac, mat tin hieu
    assert st.set_ai("D") and st.snapshot()["ai"]["state"] == "DANGER"
    assert not st.set_ai("x")
    server.AI_STALE_S = 0.05
    time.sleep(0.1)
    assert st.snapshot()["ai"]["state"] == "STALE"
    server.AI_STALE_S = 1.0
    # 7) csv co cot material va cls_true
    st.hub._f.flush()
    rows = open(st.csv_path, encoding="utf-8").read().splitlines()
    assert rows[0].endswith("cls_true,material") and rows[1].endswith(",M,thép"), rows[:2]
    # 8) Wilson 190/200 qua eval
    st.reset()
    for i in range(200):
        t = "M" if i % 2 == 0 else "N"
        sysc = t if i >= 10 else ("N" if t == "M" else "M")
        st.add_label(t, "thép")
        st.feed(make_line(f"ITEM,{i},{sysc},250,0,{i}"))
    e = st.snapshot()["eval"]
    assert e["n"] == 200 and e["correct"] == 190 and 0.91 < e["lo"] < 0.92 and 0.97 < e["hi"] < 0.98, e
    print("  nhan, kiem dinh, Wilson: dat")


def test_auto_label():
    st = new_state()
    assert st.set_auto("nhôm") and st.snapshot()["eval"]["auto"] == "nhôm"
    st.feed(make_line("ITEM,1,M,250,150,1000"))      # nhom, he thong bao dung
    st.feed(make_line("ITEM,2,N,250,0,2000"))        # nhom, he thong bao nham
    e = st.snapshot()["eval"]
    assert e["matrix"] == {"MM": 1, "MN": 1, "NM": 0, "NN": 0}, e
    assert e["per_mat"]["nhôm"] == {"n": 2, "ok": 1}, e
    assert st.set_auto("nhựa")
    st.feed(make_line("ITEM,3,N,250,0,3000"))
    assert st.snapshot()["eval"]["matrix"]["NN"] == 1
    assert not st.set_auto("vang") and st.snapshot()["eval"]["auto"] == "nhựa"
    h = st.snapshot()["history"][0]
    assert h["truth"] == "N" and h["mat"] == "nhựa", h
    assert st.set_auto(None) and st.snapshot()["eval"]["auto"] is None
    st.feed(make_line("ITEM,4,M,250,150,4000"))      # het tu gan nhan, khong co nhan tay
    assert st.snapshot()["eval"]["n"] == 3
    assert len(st.items_list(10)) == 4 and st.snapshot()["seq"] == 4
    print("  tự gắn nhãn theo vật liệu: đạt")


def test_control():
    st = new_state()
    ok, why = st.command("START")
    assert not ok and why == "Chưa kết nối ESP32", (ok, why)
    ok, why = st.command("XOA")
    assert not ok
    st.feed(stat(run=0))
    c = st.snapshot()["ctl"]
    assert c["run"] is False and c["estop"] is False and c["fault"] is False
    assert not c["can"]["start"] and c["why"]["start"] == "Camera chưa báo an toàn"
    assert not c["can"]["stop"] and c["why"]["stop"] == "Băng chuyền đã dừng"
    st.set_ai("S")
    assert st.snapshot()["ctl"]["can"]["start"]
    ok, why = st.command("START")
    assert ok and list(st.cmd_queue) == ["START"], (ok, why)
    assert st.snapshot()["ctl"]["pending"]["cmd"] == "START"
    assert st.command("START")[0] and list(st.cmd_queue) == ["START"], "khong xep lenh trung"
    assert st.take_cmd() == "START" and st.take_cmd() == ""
    st.feed(stat(run=1))                              # ESP32 xac nhan
    s = st.snapshot()
    assert s["ctl"]["pending"] is None and s["ctl"]["run"] is True
    assert s["ctl"]["can"]["stop"] and not s["ctl"]["can"]["start"]
    # nguy hiem: chan START nhung STOP van duoc
    st.set_ai("D")
    st.feed(stat(run=0))
    c = st.snapshot()["ctl"]
    assert not c["can"]["start"] and c["why"]["start"] == "Camera chưa báo an toàn"
    st.set_ai("S")
    # nut dung khan
    st.feed(stat(run=0, estop=1))
    c = st.snapshot()["ctl"]
    assert c["estop"] is True and c["why"]["start"] == "Nút dừng khẩn đang bấm"
    assert any("dừng khẩn" in e["text"] for e in st.snapshot()["events"])
    # loi: START bi chan, RESET duoc
    st.feed(stat(run=0, estop=0, fault=1))
    c = st.snapshot()["ctl"]
    assert c["fault"] and not c["can"]["start"] and c["can"]["reset"], c
    assert c["why"]["start"] == "Đang có lỗi, bấm RESET trước"
    ok, _ = st.command("RESET")
    assert ok and st.take_cmd() == "RESET"
    st.feed(stat(run=0, fault=0))
    c = st.snapshot()["ctl"]
    assert not c["fault"] and c["can"]["start"] and c["pending"] is None
    # lenh khong duoc xac nhan
    server.CMD_CONFIRM_S = 0.05
    st.command("START")
    time.sleep(0.1)
    assert st.snapshot()["ctl"]["pending"] is None
    assert any("không xác nhận" in e["text"] for e in st.snapshot()["events"])
    server.CMD_CONFIRM_S = 4.0
    # firmware cu khong bao fault: suy ra tu ERR,JAM
    st2 = new_state()
    st2.feed(make_line("STAT,1000,0,0,1"))
    assert st2.snapshot()["ctl"]["run"] is None and not st2.snapshot()["ctl"]["fault"]
    st2.feed(make_line("ERR,JAM"))
    assert st2.snapshot()["ctl"]["fault"] and st2.snapshot()["counts"]["jams"] == 1
    # mat ESP32
    server.ESP_STALE_S = 0.05
    time.sleep(0.1)
    assert not st.snapshot()["esp"]["connected"] and not st.snapshot()["ctl"]["can"]["stop"]
    server.ESP_STALE_S = 3.0
    print("  lệnh START/STOP/RESET và liên động: đạt")


def test_serial_writer():
    st = new_state()
    sent = []
    st.writer = sent.append
    st.feed(stat(run=0))
    st.set_ai("S")
    assert st.command("START")[0]
    assert len(sent) == 1 and sent[0].startswith("$CMD,START*") and not st.cmd_queue, sent
    body, _, cs = sent[0][1:].rpartition("*")
    assert server.parse_line(sent[0]) == ("CMD", ["START"])
    st.writer = lambda line: (_ for _ in ()).throw(OSError("rut cap"))
    st.feed(stat(run=1))
    ok, why = st.command("STOP")
    assert not ok and "rut cap" in why, (ok, why)
    print("  cổng COM: đạt")


def test_http():
    st = new_state()
    server.Handler.state = st
    srv = server.QuietServer(("127.0.0.1", 0), server.Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    def post(path, body):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    code, j = post("/api/cmd", {"cmd": "START"})
    assert code == 409 and j["reason"] == "Chưa kết nối ESP32", (code, j)
    # ESP32 noi Wi-Fi: gui STAT + ITEM, nhan lenh trong phan hoi
    body = (stat(run=0) + "\n" + make_line("ITEM,1,M,250,150,1000") + "\n").encode()
    code, j = post("/api/line", body)
    assert code == 200 and j == {"ok": True, "cmd": ""}, j
    assert st.mode == "wifi"
    post("/api/ai", b"S")
    code, j = post("/api/cmd", {"cmd": "START"})
    assert code == 200 and j["ok"], (code, j)
    code, j = post("/api/line", stat(run=0).encode())
    assert j["cmd"] == "START", j
    code, j = post("/api/line", stat(run=1).encode())
    assert j["cmd"] == ""
    code, j = post("/api/truth", {"auto": "thép"})
    assert code == 200 and st.auto == "thép"
    code, j = post("/api/truth", {"auto": "vàng"})
    assert code == 400
    code, j = post("/api/sim", {"ev": "danger"})
    assert code == 400, "chi bo gia lap moi nhan /api/sim"
    with urllib.request.urlopen(base + "/api/items?limit=10", timeout=3) as r:
        j = json.loads(r.read())
    assert j["seq"] == 1 and j["items"][0]["id"] == 1
    with urllib.request.urlopen(base + "/api/state", timeout=3) as r:
        s = json.loads(r.read())
    assert s["mode"] == "wifi" and s["simulated"] is False and s["ctl"]["run"] is True
    srv.shutdown()
    print("  HTTP (/api/line, /api/cmd, /api/truth, /api/items, /api/state): đạt")


def test_sim():
    """Chay bo gia lap that vai giay: ESP32 gia lap phai nhan lenh va tuan thu luat an toan."""
    st = new_state()
    threading.Thread(target=server.sim_thread, args=(st,), daemon=True).start()
    t0 = time.time()
    while time.time() - t0 < 5 and not st.snapshot()["esp"]["connected"]:
        time.sleep(0.1)
    s = st.snapshot()
    assert s["simulated"] and s["esp"]["connected"] and s["ctl"]["run"] is True, s["ctl"]
    st.sim["auto"] = False
    st.sim_event({"ev": "danger"})
    time.sleep(1.5)
    s = st.snapshot()
    assert s["ai"]["state"] == "DANGER" and s["ctl"]["run"] is False, s["ctl"]
    st.sim["danger_until"] = 0
    time.sleep(1.5)
    assert st.snapshot()["ctl"]["run"] is False, "khong tu chay lai khi tat che do tu dong"
    assert st.command("START")[0]
    time.sleep(1.5)
    assert st.snapshot()["ctl"]["run"] is True
    st.sim_event({"ev": "estop", "on": True})
    time.sleep(1.3)
    c = st.snapshot()["ctl"]
    assert c["estop"] is True and c["run"] is False
    st.sim_event({"ev": "estop", "on": False})
    st.sim_event({"ev": "jam"})
    time.sleep(1.5)
    c = st.snapshot()["ctl"]
    assert c["fault"] and c["can"]["reset"] and not c["can"]["start"], c
    assert st.command("RESET")[0]
    time.sleep(1.5)
    assert not st.snapshot()["ctl"]["fault"]
    st.set_auto("nhôm")
    n0 = st.snapshot()["eval"]["n"]
    st.command("START")
    t0 = time.time()
    while time.time() - t0 < 8 and st.snapshot()["eval"]["n"] == n0:
        time.sleep(0.2)
    h = st.snapshot()["history"][0]
    assert h["mat"] == "nhôm" and h["truth"] == "M", h
    print("  bộ giả lập tuân thủ lệnh và luật an toàn: đạt")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            print(name)
            fn()
    print("server: TAT CA DAT")


if __name__ == "__main__":
    main()
