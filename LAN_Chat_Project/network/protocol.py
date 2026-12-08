"""TCP message framing.

Every message is   <TYPE>|<length>|<length bytes of UTF-8 payload>

Message types:
    IDENTITY|n|<username>                   first message on a chat connection
    MSG|n|<text>                            chat message
    BYE|0|                                  peer closes the chat
    DUP|0|                                  this connection is a duplicate
                                            (both peers ran /chat at once)
    FILE|n|<sender>|<filename>|<size>       first message on a file connection,
                                            followed by exactly <size> raw bytes
    FILE_OK|n|<filename>                    receiver saved the file
    FILE_ERR|n|<reason>                     receiver rejected the file
"""

MAX_FIELD_LENGTH = 32          # longest allowed header field (type or length)
MAX_BODY_LENGTH = 1024 * 1024  # longest allowed payload (1 MiB)


class ProtocolError(ConnectionError):
    """The peer sent data that does not follow the protocol."""


def send_message(conn, msg_type, payload=""):
    body = payload.encode("utf-8")
    header = f"{msg_type}|{len(body)}|".encode("utf-8")
    conn.sendall(header + body)


def read_exact(conn, size):
    """Loop on recv() until exactly size bytes have arrived."""
    data = bytearray()
    while len(data) < size:
        chunk = conn.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Disconnected")
        data += chunk
    return bytes(data)


def _read_field(conn):
    """Read bytes up to (not including) the next '|'."""
    field = bytearray()
    while True:
        byte = conn.recv(1)
        if not byte:
            raise ConnectionError("Disconnected")
        if byte == b"|":
            break
        field += byte
        if len(field) > MAX_FIELD_LENGTH:
            raise ProtocolError("Header too long")
    try:
        return field.decode("ascii")
    except UnicodeDecodeError:
        raise ProtocolError("Invalid header") from None


def read_message(conn):
    msg_type = _read_field(conn)
    try:
        length = int(_read_field(conn))
    except ValueError:
        raise ProtocolError("Invalid length") from None
    if not 0 <= length <= MAX_BODY_LENGTH:
        raise ProtocolError("Invalid length")

    body = read_exact(conn, length)
    try:
        return msg_type, body.decode("utf-8")
    except UnicodeDecodeError:
        raise ProtocolError("Payload is not UTF-8") from None
