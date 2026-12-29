from __future__ import annotations

import sys

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .model import Highlight
from .paint import paint_highlights

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
HWND_TOPMOST = -1
SWP_KEEP = 0x0001 | 0x0002 | 0x0010 | 0x0200
GW_HWNDPREV = 3
NOT_FULLSCREEN = "NonRudeHWND"


class OverlayWindow(QWidget):
    def __init__(self, exclude_from_capture: bool = True) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.highlights: list[Highlight] = []
        self.on_painted = None
        self._client = (0, 0, 0, 0)
        self.exclude_from_capture = exclude_from_capture

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if sys.platform == "win32":
            self._apply_win32_styles()

    def _apply_win32_styles(self) -> None:
        import ctypes

        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        if self.exclude_from_capture and not user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE):
            print("warning: could not exclude the overlay from capture", file=sys.stderr)
        self._keep_taskbar()

    def _keep_taskbar(self) -> None:
        import ctypes
        from ctypes import wintypes

        set_prop = ctypes.windll.user32.SetPropW
        set_prop.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE)
        if not set_prop(int(self.winId()), NOT_FULLSCREEN, 1):
            print("warning: the overlay may hide the taskbar", file=sys.stderr)

    @Slot(object)
    def follow_game(self, client: tuple[int, int, int, int]) -> None:
        if client == self._client:
            return
        self._client = client
        dpr = self.screen().devicePixelRatio() if self.screen() else 1.0
        left, top, right, bottom = client
        self.setGeometry(
            round(left / dpr), round(top / dpr), round((right - left) / dpr), round((bottom - top) / dpr)
        )

    def is_behind(self, game: int | None) -> bool:
        if sys.platform != "win32" or not game:
            return False
        import ctypes
        from ctypes import wintypes

        get_window = ctypes.windll.user32.GetWindow
        get_window.argtypes, get_window.restype = (wintypes.HWND, wintypes.UINT), wintypes.HWND
        hwnd = get_window(int(self.winId()), GW_HWNDPREV)
        for _ in range(1000):
            if not hwnd or hwnd == game:
                break
            hwnd = get_window(hwnd, GW_HWNDPREV)
        return hwnd == game

    def bring_to_front(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes

        place = ctypes.windll.user32.SetWindowPos
        place.argtypes = (wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT)
        place(int(self.winId()), HWND_TOPMOST, 0, 0, 0, 0, SWP_KEEP)

    @Slot(object)
    def set_highlights(self, highlights: list[Highlight]) -> None:
        self.highlights = highlights
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        dpr = self.devicePixelRatioF() or 1.0
        paint_highlights(p, self.highlights, 1.0 / dpr)
        p.end()
        if self.on_painted:
            self.on_painted()
