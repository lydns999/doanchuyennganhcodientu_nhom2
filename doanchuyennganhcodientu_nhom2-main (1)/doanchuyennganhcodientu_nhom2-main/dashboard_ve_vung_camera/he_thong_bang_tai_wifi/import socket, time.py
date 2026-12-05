import socket, time
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.connect(("10.211.47.142", 42170))
for _ in range(50):      # 5 giây "an toàn"
    s.send(b"S"); time.sleep(0.1)
for _ in range(30):      # 3 giây "nguy hiểm"
    s.send(b"D"); time.sleep(0.1)
print("xong")