"""Fail-closed interactive console detection before no-echo secret prompts.

Windows NUL is a character device and can report isatty() even though it
cannot accept interactive input. Validate the actual console handle rather
than invoking getpass on a redirected stream; do not attach a new console.
"""
import sys


def _windows_console(stream):
    import ctypes
    from ctypes import wintypes
    import msvcrt
    handle=msvcrt.get_osfhandle(stream.fileno())
    if handle == -1:
        return False
    mode=wintypes.DWORD()
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    check=kernel.GetConsoleMode
    check.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD))
    check.restype=wintypes.BOOL
    return bool(check(wintypes.HANDLE(handle),ctypes.byref(mode)))


def private_console(stream=None):
    """True only when a current genuine local interactive console is available."""
    stream=sys.stdin if stream is None else stream
    try:
        if stream is None or not stream.isatty():
            return False
        if sys.platform=="win32":
            return _windows_console(stream)
        return True
    except (AttributeError,ImportError,OSError,ValueError,TypeError):
        return False
