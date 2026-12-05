"""Safe window control: list and focus windows, never synthesise clicks.

The owner asked for screen control. Synthetic input into foreign windows is off
limits after an earlier accident, so this module works with window messages and
Win32 calls only: enumerate, focus, minimise/maximise and close by title.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from ctypes import wintypes

user32 = ctypes.windll.user32
SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
SW_SHOW = 5
WM_CLOSE = 0x0010


@dataclass(frozen=True)
class WindowInfo:
    handle: int
    title: str
    pid: int
    rect: tuple[int, int, int, int]

    @property
    def size(self) -> tuple[int, int]:
        left, top, right, bottom = self.rect
        return (max(0, right - left), max(0, bottom - top))


def list_windows(min_width: int = 200, min_height: int = 120) -> list[WindowInfo]:
    """Visible top-level windows that are large enough to be real applications."""
    found: list[WindowInfo] = []

    class RECT(wintypes.RECT):
        pass

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value.strip()
        if not title:
            return True
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        info = WindowInfo(
            handle=int(hwnd),
            title=title,
            pid=0,
            rect=(rect.left, rect.top, rect.right, rect.bottom),
        )
        width, height = info.size
        if width >= min_width and height >= min_height:
            found.append(info)
        return True

    user32.EnumWindows(callback, 0)
    return found


def find_window(title_part: str, windows: list[WindowInfo] | None = None) -> WindowInfo | None:
    query = " ".join(str(title_part or "").casefold().split())
    if not query:
        return None
    candidates = windows if windows is not None else list_windows()
    for window in candidates:
        if query in window.title.casefold():
            return window
    for window in candidates:
        if all(word in window.title.casefold() for word in query.split()):
            return window
    return None


def focus_window(window: WindowInfo) -> bool:
    """Restore and bring a window to the foreground (no input synthesis)."""
    try:
        if user32.IsIconic(window.handle):
            user32.ShowWindow(window.handle, SW_RESTORE)
        else:
            user32.ShowWindow(window.handle, SW_SHOW)
        user32.SetForegroundWindow(window.handle)
        return True
    except OSError:
        return False


def set_window_state(window: WindowInfo, state: str) -> bool:
    action = str(state or "").casefold()
    code = {"minimize": SW_MINIMIZE, "maximize": SW_MAXIMIZE, "restore": SW_RESTORE}.get(action)
    if code is None:
        return False
    try:
        user32.ShowWindow(window.handle, code)
        return True
    except OSError:
        return False


def describe_windows(windows: list[WindowInfo], limit: int = 8) -> str:
    """Human-readable window list for the agent log."""
    if not windows:
        return "Окон не найдено."
    lines = []
    for window in windows[:limit]:
        width, height = window.size
        lines.append(f"• {window.title} — {width}×{height}")
    if len(windows) > limit:
        lines.append(f"…и ещё {len(windows) - limit}")
    return "\n".join(lines)
