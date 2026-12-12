"""桌面感知：读取当前前台窗口的进程名和标题（只在 Windows 上有效）。

只读、不联网；内容会作为上下文发给 LLM，所以可以在 config.toml 的
[desktop] 里关掉。标题会截断，避免塞进一长串网页标题。
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

_FRIENDLY = {
    "chrome.exe": "Chrome",
    "msedge.exe": "Edge",
    "firefox.exe": "Firefox",
    "code.exe": "VS Code",
    "devenv.exe": "Visual Studio",
    "pycharm64.exe": "PyCharm",
    "idea64.exe": "IDEA",
    "steam.exe": "Steam",
    "steamwebhelper.exe": "Steam",
    "explorer.exe": "资源管理器",
    "windowsterminal.exe": "终端",
    "cmd.exe": "命令行",
    "powershell.exe": "PowerShell",
    "pwsh.exe": "PowerShell",
    "discord.exe": "Discord",
    "wechat.exe": "微信",
    "weixin.exe": "微信",
    "qq.exe": "QQ",
    "msedgewebview2.exe": "WebView",
    "notepad.exe": "记事本",
}


@dataclass(frozen=True)
class ForegroundWindow:
    title: str
    process: str


def _process_name(pid: int) -> str:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value.rsplit("\\", 1)[-1]
        return ""
    finally:
        kernel32.CloseHandle(handle)


def current() -> ForegroundWindow | None:
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value.strip()

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = _process_name(pid.value) if pid.value else ""

        if not title and not process:
            return None
        return ForegroundWindow(title=title, process=process)
    except Exception:
        return None


def friendly_name(process: str) -> str:
    return _FRIENDLY.get(process.lower(), process)


def format_context(window: ForegroundWindow | None, max_title: int = 80) -> str:
    if window is None:
        return ""
    title = " ".join(window.title.split())[:max_title]
    parts = []
    if window.process:
        parts.append(f"前台程序：{friendly_name(window.process)}")
    if title:
        parts.append(f"窗口标题：{title}")
    if not parts:
        return ""
    return "【主人现在】" + "；".join(parts)


def context_block(max_title: int = 80) -> str:
    if sys.platform != "win32":
        return ""
    return format_context(current(), max_title)
