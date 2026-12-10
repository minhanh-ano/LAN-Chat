"""Send a real file over TCP: content is identical and progress is shown.

Run from LAN_Chat_Project/:  python -m unittest discover tests
"""
import contextlib
import io
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from network import connection
from transfer import file_transfer


class FileTransfer(unittest.TestCase):
    def test_progress_every_10_percent_and_identical_content(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, config, "DOWNLOAD_DIR", config.DOWNLOAD_DIR)
        config.DOWNLOAD_DIR = os.path.join(folder.name, "downloads")
        content = os.urandom(5 * 1024 * 1024)
        path = os.path.join(folder.name, "slides.bin")
        with open(path, "wb") as file:
            file.write(content)

        server = connection.create_tcp_server(0)
        self.addCleanup(server.close)

        def accept_one():
            connection.handle_incoming(*server.accept())

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            receiver = threading.Thread(target=accept_one, daemon=True)
            receiver.start()
            file_transfer._send_file("Minh", "127.0.0.1", server.getsockname()[1], path)
            receiver.join(5)

        with open(os.path.join(config.DOWNLOAD_DIR, "slides.bin"), "rb") as file:
            self.assertEqual(file.read(), content)
        for percent in range(10, 100, 10):
            self.assertIn(f"Sending slides.bin ... {percent}%\n", output.getvalue())
            self.assertIn(f"Receiving slides.bin ... {percent}%\n", output.getvalue())
        self.assertIn("Sending slides.bin ... 100% Done.", output.getvalue())


if __name__ == "__main__":
    unittest.main()
