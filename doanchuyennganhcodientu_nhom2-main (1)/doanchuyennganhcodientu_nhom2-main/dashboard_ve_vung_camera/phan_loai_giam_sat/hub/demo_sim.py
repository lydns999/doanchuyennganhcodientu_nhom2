"""Chay thu khong can phan cung: bo gia lap -> hub -> thong ke + file CSV.
Cach chay (trong thu muc hub):  python demo_sim.py
"""
import time
from sorting_hub import Hub, wilson
from simulator import simulate

hub = Hub("demo_events.csv")
for line, true_cls in simulate(n_items=15, p_metal=0.45, seed=3):
    hub.feed(line, cls_true=true_cls)       # giong nhu doc 1 dong tu cong serial
    s = hub.stats
    print(f"{line:<40} kim loai={s.metal:2d} phi kim={s.nonmetal:2d} tong={s.total:2d}")
    time.sleep(0.2)                           # gia lap vat toi lan luot
hub.close()
lo, hi = wilson(14, 15)
print(f"\nDa ghi demo_events.csv. Vi du Wilson 14/15 dung: {lo:.2f} - {hi:.2f}")
