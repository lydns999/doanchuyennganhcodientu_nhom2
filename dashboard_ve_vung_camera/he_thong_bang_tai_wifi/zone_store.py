"""Persist normalized camera polygons. Desktop and dashboard share the same file."""
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

ZONE_FILE = Path(__file__).with_name("zones.json")


def read_zones():
    try:
        return json.loads(ZONE_FILE.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {"D": [], "W": []}


def revision():
    try:
        stat = ZONE_FILE.stat()
        return stat.st_mtime_ns, stat.st_size, stat.st_ino
    except FileNotFoundError:
        return None


@contextmanager
def writer_lock():
    with ZONE_FILE.with_suffix(".lock").open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield  # Closing the handle releases the lock.


def validate_polygon(kind, points):
    if kind not in ("D", "W") or not isinstance(points, list) or not 3 <= len(points) <= 256:
        raise ValueError("Chọn từ 3 đến 256 đỉnh.")
    if not all(isinstance(p, (list, tuple)) and len(p) == 2 and
               all(type(v) in (int, float) and 0 <= v <= 1 for v in p) for p in points):
        raise ValueError("Điểm nằm ngoài hình camera.")
    if len(set(map(tuple, points))) != len(points):
        raise ValueError("Có đỉnh trùng nhau. Hãy hoàn tác điểm vừa chọn.")
    area = sum(a[0]*b[1] - a[1]*b[0] for a, b in zip(points, points[1:] + points[:1]))
    if abs(area) < 1e-8:
        raise ValueError("Các đỉnh phải tạo thành một vùng có diện tích.")


def update_zones(kind=None, points=None):
    if kind is not None:
        validate_polygon(kind, points)
    with writer_lock():
        zones = read_zones()
        if kind is None:
            zones = {"D": [], "W": []}
        else:
            zones[kind] = [points]
        temp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=ZONE_FILE.parent, delete=False) as f:
                temp = f.name
                json.dump(zones, f)
            os.replace(temp, ZONE_FILE)
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)
        return zones
