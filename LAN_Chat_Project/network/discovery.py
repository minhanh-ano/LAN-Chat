"""UDP peer discovery and online status.

Presence datagram:  HELLO|<name>|<tcp_port>|<status>   (every 3 s, broadcast)
Leaving datagram:   BYE|<name>                         (sent once on /quit)
"""
import socket
import threading
import time

import config
from chat.messaging import get_unread_count
from network.connection import drop_connection
from utils.helpers import safe_print, info

VALID_STATUSES = ("online", "away")

online_users = {}  # username -> {"ip", "tcp_port", "status", "last_seen"}
online_users_lock = threading.Lock()

_broadcast_now = threading.Event()


def _send_datagram(sock, text):
    sock.sendto(text.encode("utf-8"), (config.BROADCAST_IP, config.UDP_PORT))


def _new_broadcast_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    return sock


# ---------- sending ----------

def broadcast_presence():
    """UDP broadcaster thread: send HELLO every BROADCAST_INTERVAL seconds,
    or immediately when broadcast_now() is called (e.g. after /status)."""
    sock = _new_broadcast_socket()
    error_shown = False
    try:
        while True:
            message = f"HELLO|{config.USERNAME}|{config.TCP_PORT}|{config.STATUS}"
            try:
                _send_datagram(sock, message)
                error_shown = False
            except OSError as error:
                if not error_shown:  # report once, keep trying
                    info(f"Presence broadcast failed: {error}")
                    error_shown = True
            _broadcast_now.wait(config.BROADCAST_INTERVAL)
            _broadcast_now.clear()
    finally:
        sock.close()


def broadcast_now():
    _broadcast_now.set()


def send_goodbye():
    """Tell peers we are leaving so they remove us without waiting for the timeout."""
    try:
        with _new_broadcast_socket() as sock:
            _send_datagram(sock, f"BYE|{config.USERNAME}")
    except OSError:
        pass


# ---------- receiving ----------

def create_udp_listener(port):
    """Create the UDP socket. SO_REUSEADDR/SO_REUSEPORT let several
    instances on one machine listen on the same port."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    listener.bind(("", port))
    return listener


def listen_presence(listener):
    """UDP listener thread: update the online-users list."""
    while True:
        try:
            data, addr = listener.recvfrom(1024)
        except OSError:
            break
        try:
            parts = data.decode("utf-8").split("|")
        except UnicodeDecodeError:
            continue

        if parts[0] == "HELLO" and len(parts) == 4:
            _on_hello(parts[1], addr[0], parts[2], parts[3])
        elif parts[0] == "BYE" and len(parts) == 2:
            _on_bye(parts[1])


def _local_ips():
    ips = {"127.0.0.1"}
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:  # the address used to reach the LAN (no packet is sent)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            ips.add(probe.getsockname()[0])
    except OSError:
        pass
    return ips


_LOCAL_IPS = _local_ips()
_name_conflicts_warned = set()


def _is_self(ip, tcp_port):
    return tcp_port == config.TCP_PORT and (ip in _LOCAL_IPS or ip.startswith("127."))


def _on_hello(username, ip, port_text, status):
    if not username:
        return
    try:
        tcp_port = int(port_text)
    except ValueError:
        return

    if username == config.USERNAME:
        # Our own broadcast comes back to us; anything else is a name clash.
        if not _is_self(ip, tcp_port) and (ip, tcp_port) not in _name_conflicts_warned:
            _name_conflicts_warned.add((ip, tcp_port))
            info(f"Warning: another user at {ip}:{tcp_port} is also named "
                 f"'{username}'. Restart with a different --name.")
        return
    if not 0 < tcp_port < 65536 or status not in VALID_STATUSES:
        return

    with online_users_lock:
        old = online_users.get(username)
        online_users[username] = {
            "ip": ip,
            "tcp_port": tcp_port,
            "status": status,
            "last_seen": time.time(),
        }

    if old is None:
        info(f"{username} is online ({ip}:{tcp_port}, {status})")
    elif old["status"] != status:
        info(f"{username} is now {status}")


def _on_bye(username):
    with online_users_lock:
        removed = online_users.pop(username, None)
    if removed is not None:
        info(f"{username} went offline")


def clean_up_offline_users():
    """Remove users not heard from for USER_TIMEOUT seconds and close their
    chat connection."""
    while True:
        now = time.time()
        gone = []
        with online_users_lock:
            for username, user in list(online_users.items()):
                if now - user["last_seen"] > config.USER_TIMEOUT:
                    del online_users[username]
                    gone.append(username)
        for username in gone:
            info(f"{username} went offline (timeout)")
            drop_connection(username)
        time.sleep(1)


# ---------- queries ----------

def get_sorted_users():
    """Online users sorted by name; /list numbers refer to this order."""
    with online_users_lock:
        return sorted((name, dict(user)) for name, user in online_users.items())


def get_online_user(username):
    with online_users_lock:
        user = online_users.get(username)
        return dict(user) if user else None


def resolve_user(name_or_number):
    """Turn a /chat argument (name or number from /list) into a username."""
    users = get_sorted_users()
    for name, _ in users:
        if name == name_or_number:
            return name
    if name_or_number.isdigit():
        index = int(name_or_number)
        if 1 <= index <= len(users):
            return users[index - 1][0]
    return None


def show_online_users():
    users = get_sorted_users()
    if not users:
        info("No users online.")
        return

    lines = []
    for index, (name, user) in enumerate(users, start=1):
        unread = get_unread_count(name)
        unread_text = f"  ({unread} unread)" if unread else ""
        lines.append(
            f" {index}. {name:<12} ({user['ip']}:{user['tcp_port']})  {user['status']}{unread_text}"
        )
    safe_print("\n".join(lines))
