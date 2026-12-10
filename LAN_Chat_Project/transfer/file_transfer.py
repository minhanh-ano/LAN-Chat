"""File transfer. Each file uses its own TCP connection and its own thread,
so chat keeps working on the chat connection while a file is being sent."""
import os
import socket
import threading

import config
from network.protocol import send_message, read_message
from utils.helpers import info, format_size

PROGRESS_STEP = 10  # print progress every 10%


def send_file_async(username, ip, port, file_path):
    """Start a file sender thread. Returns False if the file does not exist."""
    if not os.path.isfile(file_path):
        info(f"File not found: {file_path}")
        return False

    thread = threading.Thread(
        target=_send_file,
        args=(username, ip, port, file_path),
        daemon=True,
    )
    thread.start()
    return True


def _send_file(username, ip, port, file_path):
    filename = os.path.basename(file_path)
    try:
        file_size = os.path.getsize(file_path)
        info(f"Sending {filename} ({format_size(file_size)}) to {username} ...")

        with socket.create_connection((ip, port), timeout=config.CONNECT_TIMEOUT) as sock, \
                open(file_path, "rb") as file:
            sock.settimeout(config.FILE_TIMEOUT)
            send_message(sock, "FILE", f"{config.USERNAME}|{filename}|{file_size}")

            sent = 0
            next_mark = PROGRESS_STEP
            while True:
                chunk = file.read(config.BUFFER_SIZE)
                if not chunk:
                    break
                sock.sendall(chunk)
                sent += len(chunk)

                percent = sent * 100 // file_size  # file_size > 0 here: we got a chunk
                while next_mark < 100 and percent >= next_mark:
                    info(f"Sending {filename} ... {next_mark}%")
                    next_mark += PROGRESS_STEP

            reply_type, reply = read_message(sock)

        if reply_type == "FILE_OK":
            info(f"Sending {filename} ... 100% Done.")
        else:
            info(f"{username} could not save {filename}: {reply}")

    except OSError as error:  # includes ConnectionError and timeouts
        info(f"Failed to send {filename} to {username}: {error}")


def _open_unique(directory, filename):
    """Open a new file for writing without overwriting an existing one:
    report.pdf, report (1).pdf, report (2).pdf, ..."""
    base, ext = os.path.splitext(filename)
    number = 0
    while True:
        name = filename if number == 0 else f"{base} ({number}){ext}"
        path = os.path.join(directory, name)
        try:
            return path, open(path, "xb")
        except FileExistsError:
            number += 1


def receive_file(conn, header):
    """Handle a file connection. header is the payload of the FILE message:
    <sender>|<filename>|<size>. Always closes conn."""
    destination = None
    completed = False
    try:
        try:
            sender, rest = header.split("|", 1)
            filename, size_text = rest.rsplit("|", 1)
            file_size = int(size_text)
            if file_size < 0:
                raise ValueError
        except ValueError:
            info("Received an invalid file header; transfer ignored.")
            send_message(conn, "FILE_ERR", "invalid header")
            return

        # Never trust the sender's path: keep only the file name.
        filename = os.path.basename(filename.replace("\\", "/")) or "unnamed"
        conn.settimeout(config.FILE_TIMEOUT)
        os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
        info(f"Receiving {filename} ({format_size(file_size)}) from {sender} ...")

        destination, output = _open_unique(config.DOWNLOAD_DIR, filename)
        with output:
            remaining = file_size
            next_mark = PROGRESS_STEP
            while remaining:
                chunk = conn.recv(min(config.BUFFER_SIZE, remaining))
                if not chunk:
                    raise ConnectionError("connection closed during transfer")
                output.write(chunk)
                remaining -= len(chunk)

                percent = (file_size - remaining) * 100 // file_size
                while next_mark < 100 and percent >= next_mark:
                    info(f"Receiving {filename} ... {next_mark}%")
                    next_mark += PROGRESS_STEP
        completed = True
        info(f"Received {filename} from {sender} -> {destination}")

        send_message(conn, "FILE_OK", filename)

    except OSError as error:
        if completed:
            return  # file is saved; only the confirmation failed
        info(f"File transfer failed: {error}")
        if destination and os.path.exists(destination):
            os.remove(destination)
            info("Partial file deleted.")
    finally:
        conn.close()
