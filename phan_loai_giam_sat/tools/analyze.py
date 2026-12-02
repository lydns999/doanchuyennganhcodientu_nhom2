"""Phan tich file events.csv sau khi do: ma tran nham lan, do chinh xac kem khoang tin cay Wilson 95%,
ket qua theo vat lieu, so vat tren phut. Co ve hinh PNG neu cai matplotlib.

Chay:  python analyze.py ../dashboard/events.csv [--png ketqua.png]
Chi tinh cac dong co cot cls_true (da nhap dap an). Dong khong co dap an bi bo qua va duoc dem rieng.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict
from datetime import datetime


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def pct(x):
    return f"{x * 100:5.1f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--png")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.csv, encoding="utf-8")))
    if not rows:
        print("File rong.")
        return 1
    labeled = [r for r in rows if r.get("cls_true") in ("M", "N")]
    print(f"Tong so dong: {len(rows)}   co dap an: {len(labeled)}   chua co dap an: {len(rows) - len(labeled)}")
    m = {"MM": 0, "MN": 0, "NM": 0, "NN": 0}
    per = defaultdict(lambda: [0, 0])
    for r in labeled:
        m[r["cls_true"] + r["cls_system"]] += 1
        k = r.get("material") or "(chua chon)"
        per[k][1] += 1
        per[k][0] += r["cls_true"] == r["cls_system"]
    n = len(labeled)
    ok = m["MM"] + m["NN"]
    lo, hi = wilson(ok, n)
    print("\nMa tran nham lan (hang = thuc te, cot = he thong bao)")
    print(f"             Kim loai   Phi kim")
    print(f"Kim loai     {m['MM']:8d}  {m['MN']:8d}")
    print(f"Phi kim      {m['NM']:8d}  {m['NN']:8d}")
    if n:
        print(f"\nDo chinh xac: {ok}/{n} = {pct(ok / n)}   khoang tin cay 95% (Wilson): {pct(lo)} den {pct(hi)}")
        verdict = "DAT" if n >= 200 and lo >= 0.95 else ("CHUA DU MAU" if n < 200 else "CHUA DAT")
        print(f"Chi tieu >= 95% tren >= 200 vat (can duoi khoang tin cay >= 95%): {verdict}")
        if m["MN"] + m["MM"]:
            print(f"Ty le bo sot kim loai (kim loai bi bao phi kim): {pct(m['MN'] / (m['MM'] + m['MN']))}")
    print("\nTheo vat lieu")
    for k, (c, t) in sorted(per.items()):
        l, h = wilson(c, t)
        print(f"  {k:<12} {c:4d}/{t:<4d} {pct(c / t)}   CI95 {pct(l)} - {pct(h)}")
    try:
        ts = [datetime.strptime(r["pc_time"], "%Y-%m-%d %H:%M:%S") for r in rows]
        span = (max(ts) - min(ts)).total_seconds()
        if span > 0:
            print(f"\nThoi gian ghi: {span / 60:.1f} phut   toc do trung binh: {len(rows) / span * 60:.1f} vat/phut")
    except Exception:
        pass
    if a.png:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            print("Chua cai matplotlib: pip install matplotlib (bo qua ve hinh)")
            return 0
        fig, ax = plt.subplots(1, 2, figsize=(10, 4))
        ax[0].imshow([[m["MM"], m["MN"]], [m["NM"], m["NN"]]], cmap="Blues")
        ax[0].set_xticks([0, 1]); ax[0].set_xticklabels(["Bao kim loai", "Bao phi kim"])
        ax[0].set_yticks([0, 1]); ax[0].set_yticklabels(["Thuc te kim loai", "Thuc te phi kim"])
        for i, (u, v) in enumerate([("MM", "MN"), ("NM", "NN")]):
            ax[0].text(0, i, m[u], ha="center", va="center"); ax[0].text(1, i, m[v], ha="center", va="center")
        ax[0].set_title("Ma tran nham lan")
        ks = sorted(per)
        ax[1].bar(range(len(ks)), [per[k][0] / per[k][1] * 100 for k in ks], color="#3b6cff")
        ax[1].axhline(95, color="red", ls="--", lw=1)
        ax[1].set_xticks(range(len(ks))); ax[1].set_xticklabels(ks)
        ax[1].set_ylim(0, 105); ax[1].set_ylabel("%"); ax[1].set_title("Chinh xac theo vat lieu")
        fig.tight_layout(); fig.savefig(a.png, dpi=150)
        print("Da luu", a.png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
