import os

# These defaults are overridden by command-line arguments in main.py
USERNAME = "Alice"
STATUS = "online"

TCP_PORT = 5000
UDP_PORT = 9999
BROADCAST_IP = "255.255.255.255"

BROADCAST_INTERVAL = 3   # seconds between presence broadcasts
USER_TIMEOUT = 10        # seconds without HELLO before a user is removed

CONNECT_TIMEOUT = 5      # seconds to wait when opening a TCP connection
FILE_TIMEOUT = 30        # seconds of silence before a file transfer is aborted

BUFFER_SIZE = 64 * 1024
DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
