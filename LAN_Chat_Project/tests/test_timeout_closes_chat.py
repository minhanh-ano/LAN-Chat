"""A peer that vanishes without closing TCP must not leave a dead chat open.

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
from chat import messaging
from network import connection, discovery
from network.protocol import send_message


def wait_until(condition, seconds=5):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    return condition()


class TimeoutClosesChat(unittest.TestCase):
    def test_chat_closed_when_peer_times_out(self):
        config.USERNAME = "Quan"
        server = connection.create_tcp_server(0)
        self.addCleanup(server.close)
        self.addCleanup(connection.close_all_connections)
        self.addCleanup(messaging.leave_chat)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            threading.Thread(target=connection.accept_loop, args=(server,), daemon=True).start()
            # Huy's socket stays open and silent, as after losing Wi-Fi.
            huy = socket.create_connection(("127.0.0.1", server.getsockname()[1]))
            self.addCleanup(huy.close)
            send_message(huy, "IDENTITY", "Huy")
            self.assertTrue(wait_until(lambda: connection.is_connected("Huy")))
            messaging.switch_chat("Huy")
            discovery.online_users["Huy"] = {
                "ip": "127.0.0.1", "tcp_port": 1, "status": "online",
                "last_seen": time.time() - config.USER_TIMEOUT - 1}

            threading.Thread(target=discovery.clean_up_offline_users, daemon=True).start()

            self.assertTrue(wait_until(lambda: not connection.is_connected("Huy")),
                            "dead connection still open after the timeout")
            self.assertTrue(wait_until(lambda: messaging.get_current_chat() is None))
            huy.settimeout(5)
            self.assertEqual(huy.recv(1), b"")  # our side really closed the socket
            self.assertTrue(wait_until(lambda: "Back to the main prompt" in output.getvalue()))
        self.assertEqual(output.getvalue().count("Huy disconnected."), 1)


if __name__ == "__main__":
    unittest.main()
