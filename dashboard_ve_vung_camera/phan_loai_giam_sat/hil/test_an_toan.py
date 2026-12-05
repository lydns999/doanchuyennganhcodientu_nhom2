"""Kiem tra cac quy tac AN TOAN cua firmware that (file .ino) bang mo phong tren may tinh.
Chay:  python test_an_toan.py        (can g++; xem README_hil.txt)
Moi ca: dua kich ban tin hieu (nut dung khan, cam bien, lenh, camera) vao firmware, doc lai muc cac chan ra
(#PIN,chan,muc,ms) va ban tin $STAT/$ITEM/$ERR, roi kiem tra bang assert.
"""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hub"))
from sorting_hub import make_line, parse_line

HERE = os.path.dirname(os.path.abspath(__file__))
# Mac dinh kiem thu firmware bench_classifier; dat bien moi truong FIRMWARE=esp32all de kiem thu ban gop.
FW = os.environ.get("FIRMWARE", "bench_classifier")
INO = os.path.join(HERE, "..", "esp32", FW, FW + ".ino")
E3F, LJ, ESTOP = 32, 33, 27
MEN, IN1, IN2, SEN, SIN = 25, 26, 13, 18, 19
LG, LY, LR, BZ = 16, 17, 4, 23


def build(name, defs=()):
    exe = os.path.join(HERE, name)
    cmd = ["g++", "-O1", "-std=c++17", "-I", os.path.join(HERE, "mock")] + [f"-D{d}" for d in defs] + \
          ["-x", "c++", INO, os.path.join(HERE, "harness.cpp"), "-o", exe]
    subprocess.run(cmd, check=True)
    return exe


class Run:
    def __init__(self, exe, script, total):
        scn = os.path.join(HERE, "scn_an_toan.csv")
        with open(scn, "w") as f:
            for t, a, b in sorted(script, key=lambda x: x[0]):
                f.write(f"{t},{a},{b}\n")
        out = subprocess.run([exe, scn, str(total)], capture_output=True, text=True).stdout
        self.pins, self.stats, self.items, self.errs = {}, [], [], []
        for ln in out.splitlines():
            if ln.startswith("#PIN"):
                _, p, v, t = ln.split(",")
                self.pins.setdefault(int(p), []).append((int(t), int(v)))
            elif ln.startswith("$"):
                r = parse_line(ln)
                assert r, "ban tin sai checksum: " + ln
                if r[0] == "STAT": self.stats.append(r[1])
                elif r[0] == "ITEM": self.items.append(r[1])
                elif r[0] == "ERR": self.errs.append(r[1])

    def pin(self, p, t):                       # muc chan p tai thoi diem t
        v = None
        for tt, vv in self.pins.get(p, []):
            if tt <= t: v = vv
        return v

    def stat(self, t):                         # ban tin STAT moi nhat truoc thoi diem t (dict)
        best = None
        for s in self.stats:
            if int(s[0]) <= t: best = s
        assert best, f"chua co STAT truoc {t} ms"
        assert len(best) == 7, "STAT phai co 7 truong: " + str(best)
        return dict(ms=int(best[0]), m=int(best[1]), n=int(best[2]), kick=int(best[3]),
                    run=int(best[4]), estop=int(best[5]), fault=int(best[6]))

    def rises(self, p):
        return [t for t, v in self.pins.get(p, []) if v == 1]

    def pulses(self, p):                       # danh sach (bat dau, rong) cua cac xung tren chan p
        res, t0 = [], None
        for t, v in self.pins.get(p, []):
            if v == 1: t0 = t
            elif t0 is not None: res.append((t0, t - t0)); t0 = None
        return res


def cmd(t, c): return (t, "SER", make_line("CMD," + c))
def cam(t, c): return (t, "SER", make_line("CAM," + c))
def cfg(t, k, v): return (t, "SER", make_line(f"CFG,{k},{v}"))
def pin(t, p, v): return (t, p, v)
def blip(t, p, ms): return [pin(t, p, 0), pin(t + ms, p, 1)]      # cam bien ON roi OFF

OK = []
def ok(name): OK.append(name); print("  dat:", name)


def test_khoi_dong(exe):
    r = Run(exe, [], 1300)
    for p in (MEN, IN1, IN2, SEN, LR, BZ):
        assert r.pin(p, 100) == 0, f"chan {p} phai o muc thap khi khoi dong"
    assert r.pin(SIN, 100) == 1
    s = r.stat(1250)
    assert s["run"] == 0 and s["estop"] == 0 and s["fault"] == 0
    assert {r.pin(LY, t) for t in range(100, 1300, 50)} == {0, 1}, "chua noi camera: den vang phai nhap nhay nhac"
    ok("khoi dong: dong co, solenoid, den do, coi deu tat; STAT run=0; den vang nhap nhay vi chua noi camera")


def test_start_stop(exe):
    r = Run(exe, [cmd(500, "START"), cmd(1500, "STOP")], 2600)
    assert r.pin(MEN, 400) == 0
    assert (r.pin(MEN, 600), r.pin(IN1, 600), r.pin(IN2, 600)) == (1, 1, 0)
    assert r.stat(700)["run"] == 1 and r.pin(LG, 700) == 1
    assert r.pin(MEN, 1600) == 0 and r.pin(IN1, 1600) == 0 and r.stat(1600)["run"] == 0
    ok("START chay dong co (EN=1, IN1=1, IN2=0), STOP tat ngay, STAT bao dung")


def test_lenh_sai_checksum(exe):
    line = make_line("CMD,START"); bad = line[:-2] + ("00" if not line.endswith("00") else "FF")
    r = Run(exe, [(300, "SER", bad)], 800)
    assert r.pin(MEN, 700) == 0
    ok("lenh START sai checksum bi bo")


def test_dung_khan(exe):
    r = Run(exe, [cmd(100, "START"), pin(1000, ESTOP, 0), cmd(1100, "START"), pin(2000, ESTOP, 1),
                  cmd(2300, "START")], 2600)
    assert r.pin(MEN, 900) == 1
    assert r.pin(MEN, 1005) == 0 and r.stat(1010)["run"] == 0 and r.stat(1010)["estop"] == 1
    assert r.pin(LR, 1500) == 1, "den do phai sang khi dung khan"
    assert r.pin(MEN, 1200) == 0, "dang dung khan: START phai bi tu choi"
    assert r.pin(MEN, 2200) == 0, "nha nut dung khan: bang KHONG duoc tu chay lai"
    assert r.stat(2200)["estop"] == 0 and r.pin(LR, 2200) == 0
    assert r.pin(MEN, 2400) == 1, "sau khi nha nut, START moi chay lai"
    ok("dung khan: tat dong co ngay, tu choi START, nha nut khong tu chay, START moi chay")


def test_camera_khong_bat_buoc(exe):
    r = Run(exe, [cmd(100, "START"), cam(500, "S"), cam(700, "D"), cam(900, "S"), cmd(1500, "START")], 1700)
    assert r.pin(MEN, 300) == 1, "CAM_REQUIRED=0: chay duoc khi chua co camera"
    assert r.pin(MEN, 710) == 0, "camera da bao D thi phai dung du khong bat buoc"
    assert r.pin(MEN, 1000) == 0, "khong tu chay lai sau khi het nguy hiem"
    assert r.pin(MEN, 1600) == 1
    ok("camera khong bat buoc: chay duoc khi chua noi; khi camera bao D thi dung va khong tu chay lai")


def test_camera_bat_buoc(exe):
    sc = [cmd(100, "START"), cam(300, "S"), cmd(400, "START")]
    sc += [cam(t, "S") for t in range(500, 2001, 200)]                 # S lien tuc, lan cuoi luc 1900 ms roi im
    r = Run(exe, sc, 4200)
    assert r.pin(MEN, 200) == 0, "CAM_REQUIRED=1: chua co camera thi START bi tu choi"
    assert r.pin(MEN, 500) == 1
    assert r.pin(LR, 150) == 1, "chua co tin hieu camera: den do sang"
    assert r.pin(MEN, 2800) == 1 and r.pin(MEN, 3000) == 0, "mat tin hieu qua 1 s phai dung"
    assert r.stat(3200)["run"] == 0
    assert r.pin(MEN, 4100) == 0
    ok("camera bat buoc: tu choi START khi chua co S, dung khi mat tin hieu qua 1 s")


def test_ket_vat(exe):
    sc = [cmd(100, "START"), pin(1000, E3F, 0), pin(5000, E3F, 1), cmd(4600, "START"),
          cmd(5200, "RESET"), cmd(5300, "START")]
    r = Run(exe, sc, 5600)
    assert r.errs == [["JAM"]] and r.pin(MEN, 4100) == 0
    assert r.stat(4500)["fault"] == 1 and r.stat(4500)["run"] == 0
    assert r.pin(LY, 4500) == 1
    assert r.pin(MEN, 4700) == 0, "dang co loi: START bi tu choi"
    assert r.stat(5250)["fault"] == 0
    assert r.pin(MEN, 5400) == 1, "RESET xong, START moi chay lai"
    assert r.pin(MEN, 5250) == 0, "RESET chi xoa loi, khong tu chay"
    ok("vat ket: bao JAM, dung bang, giu loi, RESET xoa loi nhung khong tu chay")


def test_dung_bang_khong_bao_ket_gia(exe):
    r = Run(exe, [pin(1000, E3F, 0), pin(6000, E3F, 1)], 7000)
    assert r.errs == [], "bang dang dung thi khong duoc bao ket"
    ok("bang dang dung, vat nam truoc E3F lau: khong bao ket gia")


def vat_kim_loai(t):                                       # E3F 100 ms, LJ bat gan nhu cung luc
    return blip(t, E3F, 100) + blip(t + 10, LJ, 100)


def test_hang_doi_day(exe):
    sc = [cmd(100, "START"), cfg(110, "KICK", 1)]
    objs = []
    for i in range(6):
        t = 1000 + i * 700
        if i in (1, 4): sc += blip(t, E3F, 100)            # phi kim: khong day
        else: sc += vat_kim_loai(t); objs.append(t)
    r = Run(exe, sc, 7000)
    assert len(r.items) == 6, f"phai nhan du 6 vat, nhan {len(r.items)}"
    p = r.pulses(SEN)
    assert len(p) == len(objs) == 4, f"phai day dung 4 vat kim loai, day {len(p)}"
    for (t0, w), t in zip(p, objs):
        assert t + 100 + 800 - 5 <= t0 <= t + 100 + 800 + 60, f"xung lech gio: vat {t} day luc {t0}"
        assert w <= 205, "xung rong qua cau hinh"
    ok("hang doi day: 6 vat cach nhau 0,7 s deu duoc nhan, day dung 4 vat kim loai, dung gio")


def test_gioi_han_xung(exe):
    r = Run(exe, [cmd(100, "START"), cfg(110, "KICK", 1), cfg(120, "KICKPULSE", 5000)] + vat_kim_loai(1000), 3000)
    p = r.pulses(SEN)
    assert len(p) == 1 and p[0][1] <= 505, f"xung toi da 500 ms, do duoc {p}"
    ok("xung solenoid bi chan o 500 ms du $CFG dat 5000")


def test_day_bi_huy(exe):
    base = [cmd(100, "START"), cfg(110, "KICK", 1)] + vat_kim_loai(1000)
    r1 = Run(exe, base + [cmd(1500, "STOP")], 3000)
    assert r1.pulses(SEN) == [], "STOP phai xoa hang doi day"
    r2 = Run(exe, base + [pin(1500, ESTOP, 0)], 3000)
    assert r2.pulses(SEN) == [], "dung khan: khong duoc day"
    r3 = Run(exe, [cfg(110, "KICK", 1)] + vat_kim_loai(1000), 3000)
    assert r3.pulses(SEN) == [], "bang dang dung: khong duoc day"
    ok("STOP, dung khan, hoac bang dang dung: khong co xung day")


def test_thu_solenoid(exe):
    r = Run(exe, [cmd(300, "KICKTEST"), cmd(1000, "START"), cmd(1500, "KICKTEST")], 2200)
    p = r.pulses(SEN)
    assert len(p) == 1 and p[0][0] < 400, f"KICKTEST chi 1 xung khi dung, nhan {p}"
    ok("KICKTEST: 1 xung khi bang dung, bi bo qua khi bang chay")


def test_den_san_sang(exe):
    r = Run(exe, [cmd(1500, "START")], 2600)
    seen = {r.pin(LG, t) for t in range(100, 1400, 50)}
    assert seen == {0, 1}, "den xanh nhap nhay khi san sang"
    assert r.pin(LG, 1700) == 1 and r.pin(LG, 2400) == 1, "den xanh sang lien tuc khi chay"
    ok("den xanh: nhap nhay khi san sang, sang lien tuc khi chay")


def test_camera_canh_bao_w(exe):
    sc = [cam(300, "S"), cmd(400, "START")]
    sc += [cam(t, "S") for t in range(500, 1100, 200)]
    sc += [cam(t, "W") for t in range(1100, 2100, 200)]                # W: vung canh bao, van chay, den vang
    sc += [cam(t, "D") for t in range(2100, 2500, 200)]                # D: nguy hiem, dung
    r = Run(exe, sc, 3200)
    assert r.pin(MEN, 900) == 1, "dang chay voi S"
    assert r.pin(MEN, 1800) == 1 and r.stat(1900)["run"] == 1, "camera W: van chay"
    assert r.pin(LY, 1800) == 1, "camera W: den vang sang"
    assert r.pin(MEN, 2800) == 0 and r.pin(LR, 2800) == 1, "camera D: dung, den do"
    ok("camera W: van chay + den vang; D: dung + den do")


if __name__ == "__main__":
    exe0 = build("fw_test0")
    exe1 = build("fw_test1", ["CAM_REQUIRED=1"])
    print("Firmware mac dinh (CAM_REQUIRED=0):")
    for f in (test_khoi_dong, test_start_stop, test_lenh_sai_checksum, test_dung_khan, test_camera_khong_bat_buoc,
              test_ket_vat, test_dung_bang_khong_bao_ket_gia, test_hang_doi_day, test_gioi_han_xung,
              test_day_bi_huy, test_thu_solenoid, test_den_san_sang):
        f(exe0)
    print("Firmware CAM_REQUIRED=1:")
    test_camera_bat_buoc(exe1)
    if FW == "esp32all":                      # trang thai W chi co trong ban gop
        test_camera_canh_bao_w(exe1)
    for f in ("fw_test0", "fw_test1", "scn_an_toan.csv"):
        try: os.remove(os.path.join(HERE, f))
        except OSError: pass
    print(f"\nAN TOAN: TAT CA DAT ({len(OK)} ca)")
