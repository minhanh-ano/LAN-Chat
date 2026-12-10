"""TCP chat connections: acceptor, one receiver thread per connection, sending."""
import socket
import threading

import config
from chat import messaging
from network.protocol import send_message, read_message
from transfer.file_transfer import receive_file
from utils.helpers import safe_print, info

connections_lock = threading.Lock()
connections = {}  # username -> socket of the chat connection
send_locks = {}   # username -> lock so two threads never write to one socket at once


def add_connection(username, conn, outgoing):
    """Register a chat connection. Returns True if conn is kept.

    If both peers run /chat at the same moment there are two connections.
    Both sides apply the same rule so they keep the same one: the connection
    opened by the peer whose name sorts first wins. The other one gets a DUP
    message and is closed quietly.
    """
    # Is a connection opened by us the preferred one?
    we_open_preferred = config.USERNAME < username
    with connections_lock:
        existing = connections.get(username)
        if existing is None or outgoing == we_open_preferred:
            loser, loser_lock = existing, send_locks.get(username)
            connections[username] = conn
            send_locks[username] = threading.Lock()
            kept = True
        else:
            loser, loser_lock = conn, None
            kept = False

    if loser is not None:
        _discard_duplicate(loser, loser_lock)
    return kept


def _discard_duplicate(conn, lock):
    """Tell the peer this connection is a duplicate and stop sending on it.
    Its receiver thread keeps reading until the peer closes, so nothing
    already in flight is lost."""
    try:
        if lock is None:
            send_message(conn, "DUP")
        else:
            with lock:
                send_message(conn, "DUP")
        conn.shutdown(socket.SHUT_WR)
    except OSError:
        pass


def get_connection(username):
    with connections_lock:
        return connections.get(username)


def is_connected(username):
    return get_connection(username) is not None


def _remove_connection(username, conn):
    """Unregister conn. Returns True if it was the active connection for username."""
    with connections_lock:
        if connections.get(username) is conn:
            del connections[username]
            send_locks.pop(username, None)
            return True
        return False


def _close_socket(conn):
    try:
        conn.shutdown(socket.SHUT_RDWR)  # wakes up a thread blocked in recv()
    except OSError:
        pass
    conn.close()


# ---------- server side ----------

def create_tcp_server(port):
    """Create the listening socket. Raises OSError if the port is in use."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", port))
    server.listen()
    return server


def accept_loop(server):
    """TCP acceptor thread: start a receiver thread for each new connection."""
    while True:
        try:
            conn, addr = server.accept()
        except OSError:
            break  # server socket closed
        threading.Thread(target=handle_incoming, args=(conn, addr), daemon=True).start()


def handle_incoming(conn, addr):
    """The first message decides the kind of connection: chat or file."""
    try:
        conn.settimeout(config.CONNECT_TIMEOUT)
        msg_type, payload = read_message(conn)
    except OSError:
        conn.close()
        return

    if msg_type == "IDENTITY":
        username = payload.strip()
        if not username or "|" in username or username == config.USERNAME:
            conn.close()
            return
        conn.settimeout(None)
        if add_connection(username, conn, outgoing=False) and \
                messaging.get_current_chat() != username:
            info(f"{username} connected to you ({addr[0]}). Type /chat {username} to reply.")
        receive_loop(username, conn)
    elif msg_type == "FILE":
        receive_file(conn, payload)
    else:
        conn.close()


# ---------- client side ----------

def connect_to_peer(username, ip, port):
    """Open a chat connection. Raises OSError if the peer cannot be reached."""
    client = socket.create_connection((ip, port), timeout=config.CONNECT_TIMEOUT)
    try:
        send_message(client, "IDENTITY", config.USERNAME)
    except OSError:
        client.close()
        raise
    client.settimeout(None)
    # The receiver runs even if this turns out to be a duplicate, so it can
    # read anything the peer sent before it saw our DUP.
    add_connection(username, client, outgoing=True)
    threading.Thread(target=receive_loop, args=(username, client), daemon=True).start()
    return client


# ---------- receiving ----------

def receive_loop(username, conn):
    """TCP receiver thread for one chat connection."""
    reason = "disconnected"
    try:
        while True:
            msg_type, payload = read_message(conn)
            if msg_type == "MSG":
                _show_incoming(username, payload)
            elif msg_type == "BYE":
                reason = "left the chat"
                break
            elif msg_type == "DUP":
                reason = None  # duplicate connection: close quietly
                break
            # unknown message types are ignored
    except OSError:  # ConnectionError, ProtocolError, socket closed
        pass
    finally:
        was_active = _remove_connection(username, conn)
        _close_socket(conn)
        # stay quiet if we closed it ourselves (/leave, /quit) or it was a duplicate
        if was_active and reason:
            info(f"{username} {reason}.")
            if messaging.clear_current_chat_if(username):
                info("Chat closed. Back to the main prompt.")


def _show_incoming(username, message):
    unread = messaging.add_incoming(username, message)
    if unread == 0:
        safe_print(f"[{username}] {message}")
    else:
        info(f"New message from {username} ({unread} unread)")


# ---------- sending ----------

def send_chat_message(username, message):
    """Send a chat message. Returns True on success."""
    with connections_lock:
        conn = connections.get(username)
        lock = send_locks.get(username)

    if conn is None:
        info(f"Not connected to {username}.")
        return False

    try:
        with lock:
            send_message(conn, "MSG", message)
    except OSError as error:
        info(f"Failed to send message to {username}: {error}")
        if _remove_connection(username, conn):
            _close_socket(conn)
        if messaging.clear_current_chat_if(username):
            info("Chat closed. Back to the main prompt.")
        return False

    messaging.add_outgoing(username, message)
    if messaging.get_current_chat() == username:
        safe_print(f"[{config.USERNAME}] {message}")
    else:
        info(f"Sent to {username}: {message}")
    return True


def close_connection(username):
    """Send BYE and close the chat connection with username."""
    with connections_lock:
        conn = connections.pop(username, None)
        lock = send_locks.pop(username, None)
    if conn is None:
        return
    try:
        with lock:
            send_message(conn, "BYE")
    except OSError:
        pass
    _close_socket(conn)


def drop_connection(username):
    """Close the chat connection of a peer that went silent (lost network or
    power). TCP alone may not notice this for many minutes. No BYE is sent."""
    conn = get_connection(username)
    if conn is None or not _remove_connection(username, conn):
        return
    _close_socket(conn)
    info(f"{username} disconnected.")
    if messaging.clear_current_chat_if(username):
        info("Chat closed. Back to the main prompt.")


def close_all_connections():
    with connections_lock:
        usernames = list(connections)
    for username in usernames:
        close_connection(username)
