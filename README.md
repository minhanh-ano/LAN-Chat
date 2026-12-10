# LAN Chat & File Sharing

Ứng dụng chat ngang hàng (peer-to-peer) chạy trên console trong mạng LAN, viết bằng
Python. Phần mạng dùng trực tiếp hai module chuẩn `socket` và `threading`. Thư viện
ngoài duy nhất là `prompt_toolkit`, dùng để giữ dòng đang gõ không bị tin nhắn đến làm vỡ.

- **UDP** (cổng 9999): tìm người dùng trong mạng và báo trạng thái online/away,
  broadcast mỗi 3 giây.
- **TCP** (cổng 5000): gửi tin nhắn chat và truyền file. Mỗi file dùng một kết nối
  TCP riêng.

## Cài đặt

Cần Python 3.9 trở lên.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Trên Windows, phải cho Python đi qua Windows Firewall (mạng Private). Nếu không,
máy sẽ không nhận được gói UDP broadcast.

## Chạy chương trình

```bash
cd LAN_Chat_Project
python main.py --name Quan
```

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--name` | (bắt buộc) | Tên hiển thị, không chứa dấu cách hoặc `\|` |
| `--port` | 5000 | Cổng TCP cho chat và truyền file |
| `--udp-port` | 9999 | Cổng UDP để tìm người dùng |
| `--broadcast` | 255.255.255.255 | Địa chỉ broadcast |

## Các lệnh

| Lệnh | Chức năng |
|---|---|
| `/list` | Hiện danh sách người online: số thứ tự, tên, IP, trạng thái |
| `/chat <tên\|số>` | Mở cuộc chat (tạo kết nối TCP) |
| `<nội dung bất kỳ>` | Gửi tin nhắn cho người đang chat |
| `/send <file>` | Gửi file cho người đang chat |
| `/msg <tên> <nội dung>` | Nhắn cho một người đã kết nối mà không chuyển cuộc chat |
| `/leave` | Đóng cuộc chat hiện tại |
| `/status <online\|away>` | Đổi trạng thái |
| `/help` | Hiện tất cả các lệnh |
| `/quit` | Thoát chương trình |

File nhận được lưu trong thư mục `LAN_Chat_Project/downloads/`.

## Kiểm thử

**Hai máy cùng mạng LAN/Wi-Fi**

1. Máy A: `python main.py --name Quan`
2. Máy B: `python main.py --name Minh`
3. Hai máy đều hiện `[*] ... is online`. Trên máy A gõ `/list`, `/chat Minh`, rồi nhắn tin.
4. Trong lúc đang chat, gõ `/send <file>`. Tiến độ hiện theo từng mốc 10%.
5. Một bên gõ `/status away` thì bên kia hiện `is now away`.
6. Một bên gõ `/quit` thì bên kia hiện `left the chat` và `went offline`.

**Một máy, nhiều cửa sổ**

```bash
python main.py --name Quan --port 5001 --broadcast 127.255.255.255
python main.py --name Minh --port 5002 --broadcast 127.255.255.255
```

**Test tự động**

```bash
cd LAN_Chat_Project
python -m unittest discover tests
```

Các test kiểm tra: đóng khung TCP, gửi file, đọc tin chưa đọc của người đã thoát, và đóng cuộc chat
khi một người bị timeout.

**Các trường hợp lỗi nên thử**

- `/chat` tới người vừa thoát: hiện thông báo lỗi, chương trình không bị crash.
- Đóng cửa sổ của một bên (Ctrl+C) khi đang chat: bên kia hiện `disconnected` và quay về prompt chính.
- Tắt Wi-Fi một máy khi đang chat: sau khoảng 10 giây, bên kia hiện `went offline (timeout)` và đóng cuộc chat.
- Tắt bên gửi khi đang `/send`: bên nhận xoá file nhận dở.
- Gõ lệnh sai như `/foo`: hiện danh sách lệnh ngắn gọn.

## Giao thức

Gói UDP:

```
HELLO|<tên>|<cổng_tcp>|<trạng_thái>
BYE|<tên>
```

Mỗi thông điệp TCP có dạng `<LOẠI>|<độ dài>|<nội dung>`, trong đó độ dài tính bằng byte:

```
IDENTITY|n|<tên>                       thông điệp đầu tiên của kết nối chat
MSG|n|<nội dung>                       tin nhắn chat
BYE|0|                                 rời cuộc chat
DUP|0|                                 kết nối bị trùng, đóng lặng lẽ
FILE|n|<người gửi>|<tên file>|<kích thước>   sau đó là đúng <kích thước> byte dữ liệu
FILE_OK|n|<tên file> / FILE_ERR|n|<lý do>
```

## Cấu trúc thư mục

```
LAN_Chat_Project/
  main.py                    giao diện console và các lệnh (prompt_toolkit)
  config.py                  cổng, thời gian chờ, thư mục downloads
  chat/messaging.py          lịch sử chat, số tin chưa đọc, người đang chat
  network/discovery.py       luồng broadcast UDP, luồng nghe UDP, xoá người quá hạn
  network/connection.py      luồng nhận kết nối TCP, luồng nhận tin, gửi tin
  network/protocol.py        đóng khung thông điệp (framing)
  transfer/file_transfer.py  gửi và nhận file
  tests/                     test tự động
docs/diagrams/               sơ đồ kiến trúc và mô hình luồng
docs/report/                 báo cáo đồ án (Word)
wireshark/                   file bắt gói và ảnh chụp màn hình
```
