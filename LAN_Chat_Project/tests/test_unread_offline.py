"""Unread messages must stay readable after the sender has gone.

Run from LAN_Chat_Project/:  python -m unittest discover tests
"""
import contextlib
import io
import os
import socket
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import main
from chat import messaging
from network import connection, discovery
from network.protocol import send_message


def run(line):
    """Type one line into the program and return what it prints."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        main.handle_line(line)
    return output.getvalue()


class UnreadFromOfflineUser(unittest.TestCase):
    def setUp(self):
        config.USERNAME = "Quan"
        messaging.chat_history.clear()
        messaging.unread_count.clear()
        messaging.leave_chat()
        discovery.online_users.clear()

        # A real peer connects, sends two messages and leaves.
        self.server = connection.create_tcp_server(0)
        self.addCleanup(self.server.close)
        with contextlib.redirect_stdout(io.StringIO()):
            acceptor = threading.Thread(target=self._accept_one, daemon=True)
            acceptor.start()
            with socket.create_connection(("127.0.0.1", self.server.getsockname()[1])) as huy:
                send_message(huy, "IDENTITY", "Huy")
                send_message(huy, "MSG", "router xong rồi")
                send_message(huy, "MSG", "mình về nhé")
                send_message(huy, "BYE")
                acceptor.join(5)
        self.assertFalse(connection.is_connected("Huy"))
        self.assertEqual(messaging.get_unread_count("Huy"), 2)

    def _accept_one(self):
        conn, addr = self.server.accept()
        connection.handle_incoming(conn, addr)

    def assert_unread_shown(self, output):
        self.assertIn("[Huy] router xong rồi\n[Huy] mình về nhé", output)
        self.assertEqual(messaging.get_unread_count("Huy"), 0)
        self.assertIsNone(messaging.get_current_chat())

    def test_shown_when_sender_is_offline(self):
        self.assert_unread_shown(run("/chat Huy"))

    def test_shown_when_sender_is_listed_but_unreachable(self):
        # Crashed less than 10 s ago: still in the online list.
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            port = unused.getsockname()[1]
        discovery.online_users["Huy"] = {"ip": "127.0.0.1", "tcp_port": port,
                                         "status": "online", "last_seen": time.time()}
        output = run("/chat Huy")
        self.assertIn("Could not connect to Huy", output)
        self.assert_unread_shown(output)

    def test_current_chat_is_kept(self):
        messaging.switch_chat("Minh")
        self.assertIn("[Huy] router xong rồi", run("/chat Huy"))
        self.assertEqual(messaging.get_current_chat(), "Minh")

    def test_unknown_user_still_reports_an_error(self):
        self.assertIn("No online user 'Lan'", run("/chat Lan"))


if __name__ == "__main__":
    unittest.main()
