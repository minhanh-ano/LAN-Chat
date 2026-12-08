import socket
import time
import config
import threading

from network.connection import get_unread_count

online_users = {}
online_users_lock= threading.Lock()

def broadcast_presence():
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    try:
        while True:
            message = f"HELLO|{config.USERNAME}|{config.TCP_PORT}|{config.STATUS}"
            data = message.encode("utf-8")

            client.sendto(data, (config.BROADCAST_IP, config.UDP_PORT))
            time.sleep(3)

    finally:
        client.close()

def listen_presence():
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("",config.UDP_PORT))
    while True:
        data, addr = listener.recvfrom(1024)
        message = data.decode("utf-8")
        parts = message.split("|")
        if len(parts) != 4:
            continue
        msg_type = parts[0]
        if msg_type != "HELLO":
            continue
        username = parts[1]
        if username == config.USERNAME:
            continue
        try:
            tcp_port = int(parts[2])
        except ValueError:
            continue
        status = parts[3]
        with online_users_lock:
            online_users[username] ={
                "ip": addr[0],
                "tcp_port": tcp_port,
                "status": status,
                "last_seen":time.time()}

def clean_up_offline_users():
    while True:
        current_time = time.time()
        with online_users_lock:
            for username, info in list(online_users.items()):
                if current_time - info["last_seen"] > config.USER_TIMEOUT:
                    print(f"User {username} is offline!")
                    del online_users[username]

        time.sleep(1)

def show_online_users():
    with online_users_lock:
        users = list(online_users.items())

    if not users:
        print("No users online!")
        return

    print("=== Online users ===")

    for index, (username, info) in enumerate(users, start=1):
        unread = get_unread_count(username)

        print(
            f"{index}. {username} | "
            f"{info['ip']} | "
            f"TCP: {info['tcp_port']} | "
            f"Status: {info['status']} | "
            f"Unread: {unread}"
        )
def get_online_users(username):
    with online_users_lock:
        return online_users.get(username)