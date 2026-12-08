from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout
import config
import threading

from network.discovery import (
    broadcast_presence,
    listen_presence,
    clean_up_offline_users,
    show_online_users,
    get_online_users
)

from network.connection import (
    start_tcp_server,
    connect_to_peer,
    send_to_peer,
    get_connection,
    set_current_chat,
    mark_as_read,
    show_chat_history
)

def main():
    print("=" * 40)
    print("       LAN CHAT & FILE SHARING")
    print("=" * 40)

    print(f"Username : {config.USERNAME}")
    print(f"Status   : {config.STATUS}")
    print(f"TCP Port : {config.TCP_PORT}")
    print(f"UDP Port : {config.UDP_PORT}")
    broadcast_thread = threading.Thread(
        target=broadcast_presence,
        daemon=True
    )

    listen_thread = threading.Thread(
        target=listen_presence,
        daemon=True
    )

    cleanup_thread = threading.Thread(
        target=clean_up_offline_users,
        daemon=True
    )

    tcp_thread = threading.Thread(target=start_tcp_server,daemon=True)

    broadcast_thread.start()
    listen_thread.start()
    cleanup_thread.start()
    tcp_thread.start()

    print("LAN Chat started!")

    session = PromptSession()
    current_chat = None
    with patch_stdout():
        while True:
            prompt = f"LAN Chat ({current_chat}) > " if current_chat else "LAN Chat > "
            command = session.prompt(prompt)
            if command == "/quit":
                print("Exiting LAN Chat...")
                break
            elif command == "/list":
                show_online_users()
            elif command == "/help":
                print("""
                Available commands:
                /list  - Show online users
                /help  - Show available commands
                /quit  - Exit LAN Chat
                /status <online|away> - Change your status
                /leave - Leave current chat
                /chat <username> - Start chatting with a user
                """)
            elif command == "/status":
                print("Usage: /status <online|away>")
            elif command.startswith("/status "):
                status = command.split(" ", 1)[1].strip()
                if status not in ("online", "away"):
                    print("Invalid status! Use online or away.")
                else:
                    config.STATUS = status
                    print(f"Status changed to {status}")
            elif command.startswith("/connect "):
                username = command.split(" ",1)[1].strip()
                peer = get_online_users(username)
                if peer is None:
                    print(f"User {username} is not online!")
                else:
                    connect_to_peer(username,peer["ip"],peer["tcp_port"])
            elif command.startswith("/chat "):
                username = command.split(" ",1)[1].strip()
                if not username:
                    print("Usage: /chat <username>")
                elif get_connection(username) is None:
                    print(f"Not connected to {username}!")
                else:
                    current_chat = username
                    set_current_chat(username)
                    mark_as_read(username)
                    show_chat_history(username)
                    print(f"Started chatting with {username}")

            elif command == "/leave":
                if current_chat is None:
                    print("You are not chatting with anyone!")
                else:
                    print(f"Left chat with {current_chat}")
                    current_chat = None
                    set_current_chat(None)
            elif command.startswith("/msg "):
                parts = command.split(" ", 2)

                if len(parts) < 3:
                    print("Usage: /msg <username> <message>")
                else:
                    username = parts[1]
                    message = parts[2]
                    send_to_peer(username, message)
            else:
                if command.startswith("/"):
                    print("Unknown command! Type /help for available commands.")
                elif current_chat is not None:
                    send_to_peer(current_chat, command)
                else:
                    print("Select a peer with /chat <username> before sending a message.")


if __name__ == "__main__":
        main()