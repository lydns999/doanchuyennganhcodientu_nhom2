"""Mo phong ca cam bien + chay firmware that tren may tinh + hub. Khong can phan cung.
Chay:  python run_hil.py        (can g++ de bien dich; xem README_hil.txt)
"""
import random, subprocess, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hub"))
from sorting_hub import Hub, make_line, wilson

PIN_E3F, PIN_LJ = 32, 33          # NPN: ON = muc 0 (LOW)
PIN_SOL_EN = 18                   # chan xung solenoid (xem esp32/bench_classifier/pins.h)

def build_scenario(n, v, d_mm, l_mm, p_al, bounce, glitch_per_s, seed, kick=False, gap=(3500, 5500)):
    """Tra ve (danh sach dong kich ban, danh sach dap an, tong ms). v mm/s, d_mm khoang cach E3F-LJ."""
    rng = random.Random(seed); ev = []; truth = []; wins = []
    def sw(t, pin, on):                       # doi muc co bounce o canh
        lvl = 0 if on else 1
        if bounce:
            for _ in range(rng.randint(0, 3)):
                ev.append((t, pin, 1 - lvl)); t += rng.randint(1, 2)
                ev.append((t, pin, lvl)); t += rng.randint(1, 2)
        ev.append((t, pin, lvl))
    ev.append((0, "SER", make_line("CMD,START")))        # bang dang chay
    if kick: ev.append((0, "SER", make_line("CFG,KICK,1")))
    ev.append((0, PIN_E3F, 1)); ev.append((0, PIN_LJ, 1))
    t = 1000
    mats = [("thep", True, 1.0)] * 4 + [("nhom", True, p_al)] * 2 + [("nhua", False, 0)] * 2 + [("go", False, 0)] * 2
    for i in range(n):
        t += rng.randint(*gap)
        name, is_metal, p_det = rng.choice(mats)
        dur = int(l_mm / v * 1000); off = int(d_mm / v * 1000)
        sw(t, PIN_E3F, True); sw(t + dur, PIN_E3F, False)
        if is_metal and rng.random() < p_det:
            sw(t + off, PIN_LJ, True); sw(t + off + dur, PIN_LJ, False)
        truth.append(("M" if is_metal else "N", name, t, t + dur + off))
        wins.append((t - 400, t + dur + off + 400))
    total = t + 6000
    if glitch_per_s:                          # xung nhieu ngan tren E3F, ngoai luc co vat
        g = 0
        while g < total:
            g += int(rng.expovariate(glitch_per_s) * 1000)
            if any(a <= g <= b for a, b in wins): continue
            ev.append((g, PIN_E3F, 0)); ev.append((g + rng.randint(3, 10), PIN_E3F, 1))
    return ev, truth, total

def run(label, **kw):
    ev, truth, total = build_scenario(**kw)
    with open("scn.csv", "w") as f:
        for t, p, x in ev: f.write(f"{t},{p},{x}\n")
    out = subprocess.run(["./fw_sim", "scn.csv", str(total)], capture_output=True, text=True).stdout
    hub = Hub(os.devnull); items = []; kicks = 0
    from sorting_hub import parse_line
    for ln in out.splitlines():
        if ln.startswith("#PIN") and ln.split(",")[1] == str(PIN_SOL_EN) and ln.split(",")[2] == "1": kicks += 1
        r = parse_line(ln) if ln.startswith("$") else None
        if r and r[0] == "ITEM":
            hub.feed(ln); items.append((r[1][1], int(r[1][4])))
    hub.close()
    n = len(truth); used = set(); ok = 0; miss = 0; per = {}
    for cls, name, t0, t1 in truth:
        cand = [i for i, (c, ms) in enumerate(items) if i not in used and t0 <= ms <= t1 + 600]
        per.setdefault(name, [0, 0]); per[name][1] += 1
        if not cand: miss += 1; continue
        used.add(cand[0]); good = items[cand[0]][0] == cls; ok += good; per[name][0] += good
    extra = len(items) - len(used)
    lo, hi = wilson(ok, n)
    print(f"{label:<40} dung={ok:3d}/{n} ({ok/n*100:5.1f}%) CI95 {lo*100:4.1f}-{hi*100:4.1f}%  bo sot={miss:2d} ITEM thua={extra:2d}"
          + (f" xung day={kicks}/{sum(1 for x in truth if x[0]=='M')} kim loai" if kw.get('kick') else ""))
    got = items
    return per, got, truth

if __name__ == "__main__":
    B = dict(n=200, v=150, d_mm=15, l_mm=40, p_al=1.0, bounce=True, glitch_per_s=0.0, seed=1)
    run("1. Ly tuong (nhom nhan 100%)", **B)
    run("2. Nhieu xung ngan 2/s tren E3F", **{**B, "glitch_per_s": 2.0})
    run("3. Nhom chi nhan 70%", **{**B, "p_al": 0.7})
    run("4. Bang nhanh 300 mm/s", **{**B, "v": 300})
    run("5. Bang cham 60 mm/s", **{**B, "v": 60})
    run("6. Hai cam bien lech 40 mm", **{**B, "d_mm": 40})
    run("6b. Hai cam bien lech 80 mm", **{**B, "d_mm": 80})
    run("7. Vat ngan 15 mm (toc do 150)", **{**B, "l_mm": 15})
    run("7b. Nhieu manh 10/s", **{**B, "glitch_per_s": 10.0})
    per, got, truth = run("8. Bat day (kiem tra xung)", **{**B, "kick": True})
    run("9. Bat day, vat cach nhau 0,8-1,5 s", **{**B, "kick": True, "gap": (800, 1500)})
    print("\nChi tiet theo vat lieu (kich ban 3, nhom 70%):")
    per, got, truth = run("   (chay lai)", **{**B, "p_al": 0.7})
    for m, (c, t) in sorted(per.items()): print(f"   {m:<6} dung {c}/{t} = {c/t*100:.0f}%")
