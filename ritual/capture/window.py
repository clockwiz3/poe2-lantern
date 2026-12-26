from __future__ import annotations

import sys
from dataclasses import dataclass

from .base import Region

GAME_TITLE = "Path of Exile 2"


@dataclass(frozen=True)
class GameWindow:
    hwnd: int
    title: str
    client: Region


def find_game_window(title: str = GAME_TITLE) -> GameWindow | None:
    if sys.platform != "win32":
        return None

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[GameWindow] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def on_window(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if buf.value.strip() == title:
            rect = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            origin = wintypes.POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(origin))
            client = (origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom)
            found.append(GameWindow(int(hwnd), buf.value, client))
            return False
        return True

    user32.EnumWindows(on_window, 0)
    return found[0] if found else None


def make_dpi_aware() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        ctypes.windll.user32.SetProcessDPIAware()
