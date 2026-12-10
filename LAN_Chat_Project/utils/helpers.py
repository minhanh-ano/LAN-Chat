import threading

# Only one thread may write to the screen at a time.
print_lock = threading.Lock()


def safe_print(*args, **kwargs):
    with print_lock:
        print(*args, **kwargs, flush=True)


def info(text):
    """Print a system notice such as "[*] Minh is online"."""
    safe_print(f"[*] {text}")


def format_size(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


def read_clipboard():
    """Return the Windows clipboard as text for pasting into the prompt.
    Files copied in Explorer (Ctrl+C on a file) become their quoted paths.
    Returns "" if the clipboard is empty or this is not Windows."""
    import sys
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes

    user32, kernel32, shell32 = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.shell32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    CF_UNICODETEXT, CF_HDROP = 13, 15

    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_HDROP)
        if handle:  # files copied in Explorer
            paths = []
            for i in range(shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)):
                length = shell32.DragQueryFileW(handle, i, None, 0) + 1
                buffer = ctypes.create_unicode_buffer(length)
                shell32.DragQueryFileW(handle, i, buffer, length)
                paths.append(f'"{buffer.value}"')
            return " ".join(paths)

        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            text = ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
        # one input line: newlines would otherwise be lost or split the paste
        return " ".join(text.split("\r\n")).replace("\n", " ").strip()
    finally:
        user32.CloseClipboard()
