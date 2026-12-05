Chạy chương trình:

1. mở server:
 	- tại dashboard_ve_hinh_camera, nhấn vào thanh đường dẫn rồi chạy powershell
	- chạy python .\phan_loai_giam_sat\dashboard\server.py --port 8765
	- vào link http://localhost:8765 để theo dõi giao diện
2. chạy esp32
	- chạy file esp32all.ino
	- chỉnh các thông số trong các file config, wifi_link(tên, mk wifi, địa chỉ ip,,...)
3. chạy camera : 
	- click file mo_bang_dashboard
	- tại màn hình hiện lên, điền ip nhận được từ esp32 gửi trong serial monitor (không phải IP mạng kết nối, là IP ở dòng ip =..., pk =  ..., last =...)
	- theo dõi cam trên giao diện
