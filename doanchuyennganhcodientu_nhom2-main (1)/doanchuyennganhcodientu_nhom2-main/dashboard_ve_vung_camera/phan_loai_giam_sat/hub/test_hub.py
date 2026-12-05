import os
import random
import tempfile
from sorting_hub import Hub, make_line, parse_line, wilson, accuracy_report
from simulator import simulate


def main():
    # 1. checksum va parse
    line = make_line("ITEM,57,M,260,180,123456")
    assert parse_line(line) == ("ITEM", ["57", "M", "260", "180", "123456"]), line
    assert parse_line(line[:-1] + "0") is None or line.endswith("0")  # sai CS bi loai (tru khi trung)
    bad = line.replace("260", "261")
    assert parse_line(bad) is None, "ban tin bi sua phai bi loai"
    assert parse_line("rac khong hop le") is None
    print("ban tin mau:", line)

    # 2. Wilson: 190/200 dung
    lo, hi = wilson(190, 200)
    print(f"Wilson 190/200: {lo:.4f} - {hi:.4f}")
    assert 0.91 < lo < 0.93 and 0.96 < hi < 0.98
    assert wilson(0, 0) == (0.0, 0.0)

    # 3. hub + gia lap + CSV
    tmp = os.path.join(tempfile.mkdtemp(), "log.csv")
    hub = Hub(tmp)
    pairs = []
    rng = random.Random(7)
    for ln, true_cls in simulate(200):
        hub.feed(ln, cls_true=true_cls)
        sys_cls = true_cls if rng.random() < 0.96 else ("N" if true_cls == "M" else "M")
        pairs.append((true_cls, sys_cls))
    hub.feed("$ITEM,1,M,1,1,1*00")   # sai CS
    hub.close()
    st = hub.stats
    print("kim loai", st.metal, "phi kim", st.nonmetal, "tong", st.total, "loi", st.bad_lines)
    assert st.total == 200 and st.bad_lines == 1
    rep = accuracy_report(pairs)
    print(rep)
    with open(tmp, encoding="utf-8") as f:
        assert len(f.readlines()) == 201
    print("TAT CA DAT")


if __name__ == "__main__":
    main()
