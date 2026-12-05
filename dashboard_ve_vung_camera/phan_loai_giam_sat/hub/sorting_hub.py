"""Hub nhan ban tin tu ESP32 (hoac bo gia lap), kiem tra checksum, ghi CSV, thong ke.

Khuon dang ban tin: $<NOI_DUNG>*<CS>   CS = XOR cac ky tu giua '$' va '*', 2 chu so hex.
"""
import csv
import math
import time
from dataclasses import dataclass, field


def checksum(body: str) -> str:
    cs = 0
    for ch in body:
        cs ^= ord(ch)
    return f"{cs:02X}"


def make_line(body: str) -> str:
    return f"${body}*{checksum(body)}"


def parse_line(line: str):
    """Tra ve (kieu, danh_sach_truong) hoac None neu ban tin loi."""
    line = line.strip()
    if not line.startswith("$") or "*" not in line:
        return None
    body, _, cs = line[1:].rpartition("*")
    if checksum(body).upper() != cs.strip().upper():
        return None
    parts = body.split(",")
    return parts[0], parts[1:]


def wilson(k: int, n: int, z: float = 1.96):
    """Khoang tin cay Wilson cho ty le k/n (mac dinh 95%)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass
class Stats:
    metal: int = 0
    nonmetal: int = 0
    bad_lines: int = 0
    last_ms: int = 0
    history: list = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.metal + self.nonmetal


class Hub:
    def __init__(self, csv_path: str):
        self.stats = Stats()
        self._f = open(csv_path, "a", newline="", encoding="utf-8")
        self._w = csv.writer(self._f)
        if self._f.tell() == 0:
            self._w.writerow(["pc_time", "esp_ms", "item_id", "cls_system",
                              "e3f_ms", "lj_ms", "cls_true", "material"])

    def feed(self, line: str, cls_true: str = "", material: str = ""):
        parsed = parse_line(line)
        if parsed is None:
            self.stats.bad_lines += 1
            return None
        kind, f = parsed
        if kind == "ITEM":                       # ITEM,id,M|N,e3f_ms,lj_ms,esp_ms
            item_id, cls, e3f_ms, lj_ms, esp_ms = f
            if cls == "M":
                self.stats.metal += 1
            else:
                self.stats.nonmetal += 1
            self.stats.last_ms = int(esp_ms)
            row = [time.strftime("%Y-%m-%d %H:%M:%S"), esp_ms, item_id, cls, e3f_ms, lj_ms, cls_true, material]
            self._w.writerow(row)
            self._f.flush()
            self.stats.history.append(row)
        return kind, f

    def close(self):
        self._f.close()


def accuracy_report(pairs):
    """pairs: danh sach (that, he_thong) voi gia tri 'M' hoac 'N'."""
    n = len(pairs)
    correct = sum(1 for t, s in pairs if t == s)
    lo, hi = wilson(correct, n)
    cm = {("M", "M"): 0, ("M", "N"): 0, ("N", "M"): 0, ("N", "N"): 0}
    for t, s in pairs:
        cm[(t, s)] += 1
    return {"n": n, "correct": correct, "acc": correct / n if n else 0.0,
            "ci95": (lo, hi), "confusion": cm}

