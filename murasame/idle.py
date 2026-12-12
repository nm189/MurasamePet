"""Windows 空闲检测：距离最后一次键鼠输入过了多少秒。"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def seconds_since_input() -> float | None:
    """返回空闲秒数；非 Windows 或调用失败时返回 None。"""

    if sys.platform != "win32":
        return None
    try:
        info = _LastInputInfo()
        info.cbSize = ctypes.sizeof(_LastInputInfo)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        current = ctypes.windll.kernel32.GetTickCount()
        elapsed_ms = (current - info.dwTime) % (2**32)
        return max(0.0, elapsed_ms / 1000.0)
    except Exception:
        return None
