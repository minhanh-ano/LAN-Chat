import argparse
import os
import sys
import threading

from prompt_toolkit import PromptSession
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.patch_stdout import patch_stdout

import config
from chat import messaging
from network import connection, discovery
from transfer.file_transfer import send_file_async
from utils.helpers import safe_print, info, read_clipboard

HELP_TEXT = """Commands:
  /list                   Show online users (number, name, IP, status)
  /chat <name|number>     Open a chat with a user (TCP connection)
  <any text>              Send a message to the current chat partner
  /send <file>            Send a file to the current chat partner
  /msg <name> <text>      Send a message to a connected user without switching
  /leave                  Close the current chat
  /status <online|away>   Change your status (sent via UDP)
  /help                   Show all commands
  /quit                   Exit the program"""


def parse_args():
    parser = argparse.ArgumentParser(description="LAN Chat & File Sharing")
    parser.add_argument("--name", required=True, help="your display name")
    parser.add_argument("--port", type=int, default=config.TCP_PORT,
                        help=f"TCP port for chat/files (default {config.TCP_PORT})")
    parser.add_argument("--udp-port", type=int, default=config.UDP_PORT,
                        help=f"UDP discovery port (default {config.UDP_PORT})")
    parser.add_argument("--broadcast", default=config.BROADCAST_IP,
                        help="broadcast address (use 127.255.255.255 to test offline)")
    args = parser.parse_args()

    name = args.name.strip()
    if not name or "|" in name or " " in name:
        parser.error("--name must be non-empty and must not contain '|' or spaces")
    args.name = name
    return args


# ---------- commands ----------

def cmd_list(_arg):
    discovery.show_online_users()


def _show_unread_from_offline(username):
    """Show messages left by a user we can no longer connect to.
    Returns True if there were any."""
    messages = messaging.take_unread(username)
    if not messages:
        return False
    info(f"{username} is offline — {len(messages)} unread:")
    for item in messages:
        safe_print(f"[{item['from']}] {item['message']}")
    return True


def cmd_chat(arg):
    if not arg:
        info("Usage: /chat <name|number>")
        return

    username = arg if connection.is_connected(arg) else discovery.resolve_user(arg)
    if username is None:
        if not _show_unread_from_offline(arg):
            info(f"No online user '{arg}'. Type /list to see who is online.")
        return
    if username == config.USERNAME:
        info("You cannot chat with yourself.")
        return

    if not connection.is_connected(username):
        peer = discovery.get_online_user(username)
        if peer is None:
            if not _show_unread_from_offline(username):
                info(f"{username} is not online.")
            return
        try:
            connection.connect_to_peer(username, peer["ip"], peer["tcp_port"])
        except OSError as error:
            info(f"Could not connect to {username}: {error}")
            _show_unread_from_offline(username)
            return
        info(f"Connected to {username} ({peer['ip']}:{peer['tcp_port']})")

    unread, messages = messaging.switch_chat(username)
    if unread:
        info(f"Switched to {username} — {unread} unread:")
    else:
        info(f"Now chatting with {username}")
    for item in messages:
        safe_print(f"[{item['from']}] {item['message']}")


def cmd_send(arg):
    partner = messaging.get_current_chat()
    if partner is None:
        info("Open a chat first with /chat <name|number>.")
        return
    if not arg:
        info("Usage: /send <file>")
        return

    path = os.path.expanduser(arg.strip().strip('"').strip("'"))
    peer = discovery.get_online_user(partner)
    if peer is None:
        info(f"{partner} is not online, cannot send the file.")
        return
    send_file_async(partner, peer["ip"], peer["tcp_port"], path)


def cmd_msg(arg):
    parts = arg.split(" ", 1)
    if len(parts) < 2 or not parts[1].strip():
        info("Usage: /msg <name> <text>")
        return
    connection.send_chat_message(parts[0], parts[1])


def cmd_leave(_arg):
    partner = messaging.get_current_chat()
    if partner is None:
        info("You are not in a chat.")
        return
    messaging.leave_chat()
    connection.close_connection(partner)
    info(f"Left the chat with {partner}.")


def cmd_status(arg):
    if arg not in discovery.VALID_STATUSES:
        info("Usage: /status <online|away>")
        return
    config.STATUS = arg
    discovery.broadcast_now()
    info(f"Status changed to {arg}")


def cmd_help(_arg):
    safe_print(HELP_TEXT)


COMMANDS = {
    "/list": cmd_list,
    "/chat": cmd_chat,
    "/send": cmd_send,
    "/msg": cmd_msg,
    "/leave": cmd_leave,
    "/status": cmd_status,
    "/help": cmd_help,
}


def handle_line(line):
    """Run one input line. Returns False when the program should exit."""
    line = line.strip()
    if not line:
        return True

    if line.startswith("/"):
        safe_print(f"> {line}")  # keep the command visible in the history
        name, _, arg = line.partition(" ")
        if name == "/quit":
            return False
        handler = COMMANDS.get(name)
        if handler is None:
            info(f"Unknown command {name}. Commands: /list /chat /send /msg "
                 f"/leave /status /help /quit (type /help for details).")
        else:
            handler(arg.strip())
        return True

    # The prompt line is erased after Enter; chat messages are echoed as
    # "[name] text" by send_chat_message, so no extra echo here.
    partner = messaging.get_current_chat()
    if partner is None:
        safe_print(f"> {line}")
        info("You are not in a chat. Use /chat <name|number> first (/help for commands).")
    else:
        connection.send_chat_message(partner, line)
    return True


def make_key_bindings():
    """prompt_toolkit ignores Ctrl+V in the Windows console, so paste here."""
    bindings = KeyBindings()

    @bindings.add("c-v")
    def _paste(event):
        text = read_clipboard()
        if text:
            event.current_buffer.insert_text(text)

    return bindings


def make_prompt():
    partner = messaging.get_current_chat()
    return f"[{config.USERNAME} -> {partner}] > " if partner else "> "


# ---------- startup ----------

def main():
    args = parse_args()
    config.USERNAME = args.name
    config.TCP_PORT = args.port
    config.UDP_PORT = args.udp_port
    config.BROADCAST_IP = args.broadcast

    try:
        server = connection.create_tcp_server(config.TCP_PORT)
    except OSError as error:
        print(f"Cannot listen on TCP port {config.TCP_PORT}: {error}")
        print("Try another port, e.g. --port 5001")
        sys.exit(1)
    try:
        listener = discovery.create_udp_listener(config.UDP_PORT)
    except OSError as error:
        print(f"Cannot listen on UDP port {config.UDP_PORT}: {error}")
        sys.exit(1)

    threads = [
        threading.Thread(target=connection.accept_loop, args=(server,), daemon=True),
        threading.Thread(target=discovery.listen_presence, args=(listener,), daemon=True),
        threading.Thread(target=discovery.broadcast_presence, daemon=True),
        threading.Thread(target=discovery.clean_up_offline_users, daemon=True),
    ]
    for thread in threads:
        thread.start()

    print("=" * 40)
    print("       LAN CHAT & FILE SHARING")
    print("=" * 40)
    print(f"Logged in as {config.USERNAME} ({config.STATUS})")
    info(f"Listening on TCP port {config.TCP_PORT}")
    info(f"Broadcasting presence on UDP port {config.UDP_PORT} ({config.BROADCAST_IP})")
    info("Type /help for commands.")

    # erase_when_done: the input line is replaced by the formatted output
    # ("[Quan] Hi" for messages, "> /list" for commands).
    session = PromptSession(erase_when_done=True, key_bindings=make_key_bindings())
    with patch_stdout():
        while True:
            try:
                line = session.prompt(make_prompt)
            except KeyboardInterrupt:
                continue  # Ctrl+C clears the current line
            except EOFError:
                break     # Ctrl+D exits
            if not handle_line(line):
                break

        info("Exiting LAN Chat...")
        connection.close_all_connections()
        discovery.send_goodbye()
        server.close()
        listener.close()


if __name__ == "__main__":
    main()
