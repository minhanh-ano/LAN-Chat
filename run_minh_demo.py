"""Chạy demo phía Windows (Minh) tự động: chờ Quan nhắn, trả lời helloooo,
gửi file, rồi /quit khi Quan rời chat. Xuất toàn bộ output ra màn hình."""
import subprocess, sys, threading, time, queue, os

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "LAN_Chat_Project")
FILE = r"C:\Users\Pham Anh\Desktop\slides_from_windows.txt"
DEADLINE = time.time() + 10 * 60

p = subprocess.Popen([sys.executable, "-u", "main.py", "--name", "Minh"], cwd=APP,
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, encoding="utf-8", errors="replace", bufsize=1)
lines = queue.Queue()

def reader():
    for line in p.stdout:
        print(line, end="", flush=True)
        lines.put(line)
    lines.put(None)

threading.Thread(target=reader, daemon=True).start()

def wait_for(pred, label):
    print(f"--- [demo] chờ: {label}", flush=True)
    while time.time() < DEADLINE:
        try:
            line = lines.get(timeout=1)
        except queue.Empty:
            continue
        if line is None:
            raise SystemExit("--- [demo] app đã thoát")
        if pred(line):
            return line
    raise SystemExit(f"--- [demo] hết 10 phút khi đang chờ: {label}")

def send(cmd):
    time.sleep(1.5)
    print(f"--- [demo] gõ: {cmd}", flush=True)
    p.stdin.write(cmd + "\n"); p.stdin.flush()

try:
    wait_for(lambda l: l.startswith("[Quan] ") or "New message from Quan" in l, "tin nhắn đầu tiên của Quan")
    send("/chat Quan")
    # bỏ qua các tin cũ được in lại khi mở chat; đợi đến khi mình đã gõ helloooo
    send("helloooo")
    wait_for(lambda l: "[Minh] helloooo" in l or "Sent to Quan: helloooo" in l, "helloooo đã gửi")
    wait_for(lambda l: l.startswith("[Quan] ") or "New message from Quan" in l, "Quan nhắn tiếp (nhờ gửi file)")
    send("/send " + FILE)
    wait_for(lambda l: "Quan left the chat" in l, "Quan left the chat")
    send("/quit")
    p.wait(timeout=30)
    print("--- [demo] xong", flush=True)
except SystemExit as e:
    print(e, flush=True)
    if p.poll() is None:
        send("/quit")
        try: p.wait(timeout=15)
        except subprocess.TimeoutExpired: p.kill()
