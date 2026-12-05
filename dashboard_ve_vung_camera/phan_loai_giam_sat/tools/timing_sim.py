"""Mo phong thoi gian gat: xac suat gat trung theo toc do bang, khoang cach L, sai so toc do."""
import random

def trial(v, L, l, w, pulse, push, vsd, jit, rng):
    # v mm/s danh dinh; toc do that lech vsd (ty le) va jitter thoi gian (s)
    v_real = v * (1 + rng.gauss(0, vsd))
    delay = (L - l/2) / v                       # firmware tinh theo v danh dinh
    t_kick = delay + rng.gauss(0, jit)          # thoi diem bat dau gat (tu luc E3F nha)
    tc = (L - l/2) / v_real                     # luc tam vat toi vi tri gat
    half = (l + w) / 2 / v_real                 # nua do rong cua so vat nam truoc ta gat
    # dung neu bat dau gat khi vat da cham ta gat va con du thoi gian day
    return (tc - half) <= t_kick <= (tc + half - push)

def rate(v, L, l=40, w=30, pulse=0.4, push=0.15, vsd=0.05, jit=0.01, n=20000, seed=1):
    rng = random.Random(seed)
    return sum(trial(v, L, l, w, pulse, push, vsd, jit, rng) for _ in range(n)) / n

if __name__ == "__main__":
    print("L=300 mm, vat 40 mm, ta gat 30 mm, sai so toc do 5% (1 sigma)")
    for v in (60, 100, 150, 200):
        print(f"v={v:3d} mm/s  delay={(300-20)/v:5.2f}s  ty le gat trung={rate(v,300)*100:5.1f}%")
    print("\nTheo sai so toc do (v=150):")
    for s in (0.02, 0.05, 0.10):
        print(f"sai so {s*100:4.0f}%  -> {rate(150,300,vsd=s)*100:5.1f}%")
    print("\nTheo L (v=150, sai so 5%):")
    for L in (150, 300, 500):
        print(f"L={L} mm -> {rate(150,L)*100:5.1f}%")
    print("\nVat nho 20 mm (v=150, L=300, ta gat 30 mm):", f"{rate(150,300,l=20)*100:5.1f}%")
