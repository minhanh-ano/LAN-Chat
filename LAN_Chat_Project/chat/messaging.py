"""Chat histories, unread counters and the current chat partner (shared data, lock-protected)."""
import threading

import config

_lock = threading.Lock()

chat_history = {}    # username -> [{"from": name, "message": text}, ...]
unread_count = {}    # username -> number of unread messages
current_chat = None  # username of the current chat partner, or None


def get_current_chat():
    with _lock:
        return current_chat


def switch_chat(username):
    """Make username the current partner.

    Returns (unread, messages): the number of unread messages and the messages
    to show (the unread ones, or the last 10 if there are none).
    """
    global current_chat
    with _lock:
        current_chat = username
        unread = unread_count.pop(username, 0)
        history = chat_history.get(username, [])
        messages = history[-unread:] if unread else history[-10:]
        return unread, list(messages)


def take_unread(username):
    """Return username's unread messages and mark them read, without
    changing the current partner."""
    with _lock:
        unread = unread_count.pop(username, 0)
        return chat_history[username][-unread:] if unread else []


def leave_chat():
    global current_chat
    with _lock:
        current_chat = None


def clear_current_chat_if(username):
    """Close the current chat if it is with username. Returns True if it was."""
    global current_chat
    with _lock:
        if current_chat == username:
            current_chat = None
            return True
        return False


def add_incoming(username, message):
    """Store a received message. Returns 0 if it belongs to the current chat,
    otherwise the new unread count for that user."""
    with _lock:
        chat_history.setdefault(username, []).append({"from": username, "message": message})
        if username == current_chat:
            return 0
        unread_count[username] = unread_count.get(username, 0) + 1
        return unread_count[username]


def add_outgoing(username, message):
    with _lock:
        chat_history.setdefault(username, []).append({"from": config.USERNAME, "message": message})


def get_unread_count(username):
    with _lock:
        return unread_count.get(username, 0)
