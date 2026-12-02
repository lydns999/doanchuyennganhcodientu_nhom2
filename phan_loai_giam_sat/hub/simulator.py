"""Bo gia lap ESP32: sinh ban tin ITEM de phat trien dashboard khi chua co phan cung."""
import random
from sorting_hub import make_line


def simulate(n_items: int = 20, p_metal: float = 0.45, seed: int = 1):
    rng = random.Random(seed)
    t = 1000
    for i in range(1, n_items + 1):
        t += rng.randint(1500, 4000)
        is_metal = rng.random() < p_metal
        e3f_ms = rng.randint(180, 320)
        lj_ms = rng.randint(100, e3f_ms) if is_metal else 0
        yield make_line(f"ITEM,{i},{'M' if is_metal else 'N'},{e3f_ms},{lj_ms},{t}"), ("M" if is_metal else "N")
