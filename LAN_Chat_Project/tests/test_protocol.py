"""Framing must work however TCP splits or joins the bytes.

Run from LAN_Chat_Project/:  python -m unittest discover tests
"""
import os
import socket
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network.protocol import ProtocolError, read_message

STREAM = "MSG|8|helloooo" "MSG|5|Chào" "BYE|0|"
EXPECTED = [("MSG", "helloooo"), ("MSG", "Chào"), ("BYE", "")]


class Framing(unittest.TestCase):
    def setUp(self):
        self.sender, self.receiver = socket.socketpair()
        self.addCleanup(self.sender.close)
        self.addCleanup(self.receiver.close)
        self.receiver.settimeout(5)

    def test_bytes_arriving_one_at_a_time(self):
        def drip():
            for byte in STREAM.encode("utf-8"):
                self.sender.sendall(bytes([byte]))

        thread = threading.Thread(target=drip)
        thread.start()
        self.assertEqual([read_message(self.receiver) for _ in EXPECTED], EXPECTED)
        thread.join()

    def test_messages_arriving_stuck_together(self):
        self.sender.sendall(STREAM.encode("utf-8"))
        self.assertEqual([read_message(self.receiver) for _ in EXPECTED], EXPECTED)

    def test_negative_length_is_rejected(self):
        self.sender.sendall(b"MSG|-1|x")
        with self.assertRaises(ProtocolError):
            read_message(self.receiver)


if __name__ == "__main__":
    unittest.main()
