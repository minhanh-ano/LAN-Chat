
import socket
import config
import threading
import os

connections_lock = threading.Lock()

connections = {}
send_locks = {}

chat_history = {}

unread_message = {}
current_chat = None

def set_current_chat(username):
    global current_chat
    current_chat = username

def add_connection(username, conn):
    with connections_lock:
        connections[username] = conn
        send_locks[username]= threading.Lock()

def get_send_lock(username):
    with connections_lock:
        return send_locks.get(username)
def handle_client(conn, addr):
    print(f"Handling client: {addr}")

    username = None

    try:
        msg_type, message = read_message(conn)
        if msg_type != "IDENTITY":
            raise ConnectionError("Missing identity")
        username = message
        add_connection(username,conn)
        print(f"{username} connected!")
        while True:
            msg_type, message = read_message(conn)
            if msg_type == "MSG":
                save_message(username, message)
                print(f"[{username}]: {message}")
            elif msg_type == "FILE":
                filename, size = message.split("|", 1)
                receive_file(conn, filename, int(size))

    except ConnectionError:
        print(f"Client disconnected: {username or addr}")

    finally:
        with connections_lock:
            if username and connections.get(username) is conn:
                connections.pop(username, None)
                send_locks.pop(username, None)

        conn.close()


def start_tcp_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    server.bind(("0.0.0.0", config.TCP_PORT))
    server.listen()

    print(f"Listening on TCP port {config.TCP_PORT}")

    while True:
        conn, addr = server.accept()

        thread = threading.Thread(
            target=handle_client,
            args=(conn, addr)
        )

        thread.start()


def connect_to_peer(username, ip, port):
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    client.connect((ip, port))

    send_message(client, config.USERNAME, "IDENTITY")

    add_connection(username, client)

    thread = threading.Thread(target=receiver_from_peer, args=(username, client), daemon=True)
    thread.start()

    print(f"Connected to {username} at {ip}:{port}")
    return client

def get_connection(username):
    with connections_lock:
        return connections.get(username)

def send_to_peer(username, message):
    conn = get_connection(username)
    lock = get_send_lock(username)

    if conn is None or lock is None:
        print(f"Not connected to {username}")
        return

    try:
        with lock:
            send_message(conn, message)

        save_sent_message(username, message)

    except (ConnectionError, OSError) as e:
        print(f"Failed to send message to {username}: {e}")

        with connections_lock:
            if connections.get(username) is conn:
                connections.pop(username, None)
                send_locks.pop(username, None)

        conn.close()

def send_message(conn, message, msg_type="MSG"):
    body = message.encode("utf-8")
    header = (f"{msg_type}|{len(body)}|").encode("utf-8")
    conn.sendall(header + body)

def read_exact(conn,size):
    data = b""
    while len(data) < size:
        chunk = conn.recv(size-len(data))
        if not chunk:
            raise ConnectionError("Disconnected")
        data += chunk
    return data

def read_message(conn):
    header = b""
    while header.find(b"|")<0:
        chunk = conn.recv(1)
        if not chunk:
            raise ConnectionError("Disconnected")
        header += chunk
    first = header.find(b"|")
    while header.find(b"|",first+1)<0:
        chunk = conn.recv(1)
        if not chunk:
            raise ConnectionError("Disconnected")
        header += chunk
    second = header.find(b"|",first+1)
    text = header.decode("utf-8")
    parts = text.split("|")
    msg_type = parts[0]
    length = int(parts[1])
    body = read_exact(conn, length)
    message = body.decode("utf-8")
    return msg_type, message

def receiver_from_peer(username,conn):
    print(f"Receiving message from: {username}")
    try:
        while True:
            msg_type, message = read_message(conn)
            if msg_type == "MSG":
                save_message(username, message)
                print(f"[{username}]: {message}")
            elif msg_type == "FILE":
                filename, size = message.split("|", 1)
                receive_file(conn, filename, int(size))
    except ConnectionError:
        print(f"{username} disconnected")
    finally:
        with connections_lock:
            if connections.get(username) is conn:
                connections.pop(username, None)
                send_locks.pop(username, None)

        conn.close()
        

def save_message(username, message):
    with connections_lock:
        if username not in chat_history:
            chat_history[username] = []
        chat_history[username].append({
            "message":message,
            "from":username
        })

        if username != current_chat:
            if username not in unread_message:
                unread_message[username] = 0

            unread_message[username] += 1
        else:
            unread_message[username] = 0

def save_sent_message(username, message):
    with connections_lock:
        if username not in chat_history:
            chat_history[username] = []

        chat_history[username].append({
            "message": message,
            "from": config.USERNAME
        })
def mark_as_read(username):
    with connections_lock:
        unread_message[username] = 0

def show_chat_history(username):
    with connections_lock:
        messages = chat_history.get(username, []).copy()

    print(f"\n--- Chat history with {username} ---")

    if not messages:
        print("No messages yet.")
    else:
        for item in messages:
            print(f"[{item['from']}]: {item['message']}")

    print("-----------------------------------")


def get_unread_count(username):
    with connections_lock:
        return unread_message.get(username, 0)

def send_file(username, file_path):
    conn = get_connection(username)
    lock = get_send_lock(username)

    if conn is None or lock is None:
        print(f"Not connected to {username}")
        return

    if not os.path.isfile(file_path):
        print("File does not exist!")
        return

    filename = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)

    metadata = f"{filename}|{file_size}"

    try:
        with lock:
            send_message(conn, metadata, "FILE")

            sent = 0
            chunk_size = 4096

            with open(file_path, "rb") as file:
                while True:
                    chunk = file.read(chunk_size)

                    if not chunk:
                        break

                    conn.sendall(chunk)
                    sent += len(chunk)

                    if file_size > 0:
                        progress = sent / file_size * 100
                        print(
                            f"\rSending {filename}: {progress:.1f}%",
                            end=""
                        )

        print(f"\nFile {filename} sent successfully!")

    except (ConnectionError, OSError) as e:
        print(f"Failed to send file: {e}")

        with connections_lock:
            if connections.get(username) is conn:
                connections.pop(username, None)
                send_locks.pop(username, None)

        conn.close()

def receive_file(conn, filename, file_size):
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
    filename = os.path.basename(filename)
    destination = os.path.join(config.DOWNLOAD_DIR, filename)
    remaining = file_size
    with open(destination, "wb") as output:
        while remaining:
            chunk = conn.recv(min(4096, remaining))
            if not chunk:
                raise ConnectionError("Disconnected during file transfer")
            output.write(chunk)
            remaining -= len(chunk)
    print(f"Received file: {destination}")
