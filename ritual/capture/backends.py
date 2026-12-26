from __future__ import annotations

import threading

import numpy as np

from .base import Capture, Region

BACKEND_NAMES = ("dxgi", "winrt", "mss")


class DxcamCapture:
    def __init__(self, backend: str = "dxgi") -> None:
        import dxcam

        self.name = backend
        self._cam = dxcam.create(output_color="BGR", backend=backend)

    def grab(self, region: Region) -> np.ndarray | None:
        return self._cam.grab(region=region, copy=True, new_frame_only=True)

    def close(self) -> None:
        self._cam.release()


class MssCapture:
    name = "mss"

    def __init__(self) -> None:
        import mss

        self._sct = mss.mss()

    def grab(self, region: Region) -> np.ndarray | None:
        shot = self._sct.grab(region)
        bgra = np.frombuffer(shot.bgra, dtype=np.uint8).reshape(shot.height, shot.width, 4)
        return bgra[:, :, :3].copy()

    def close(self) -> None:
        self._sct.close()


class WindowCapture:
    name = "window"
    WAIT_S = 0.05

    def __init__(self) -> None:
        import windows_capture

        self._hwnd: int | None = None
        self._control = None
        self._lock = threading.Lock()
        self._want = False
        self._arrived = threading.Event()
        self._frame: np.ndarray | None = None
        self._fresh = False
        self._last_region: Region | None = None

    def set_target(self, hwnd: int | None) -> None:
        if hwnd == self._hwnd:
            return
        self._stop_session()
        self._hwnd = hwnd
        if hwnd is not None:
            self._start_session(hwnd)

    def _start_session(self, hwnd: int) -> None:
        from windows_capture import WindowsCapture

        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd)

        @cap.event
        def on_frame_arrived(frame, control):
            if not self._want:
                return
            bgr = np.ascontiguousarray(frame.frame_buffer[:, :, :3])
            with self._lock:
                self._frame, self._fresh, self._want = bgr, True, False
            self._arrived.set()

        @cap.event
        def on_closed():
            with self._lock:
                self._frame = None

        self._control = cap.start_free_threaded()

    def _stop_session(self) -> None:
        if self._control is not None:
            try:
                self._control.stop()
            except Exception:
                pass
        self._control = None
        with self._lock:
            self._frame, self._fresh = None, False

    def _origin(self) -> tuple[int, int]:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(self._hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        return rect.left, rect.top

    def grab(self, region: Region) -> np.ndarray | None:
        if self._hwnd is None:
            return None
        self._arrived.clear()
        self._want = True
        self._arrived.wait(self.WAIT_S)
        with self._lock:
            frame, fresh = self._frame, self._fresh
            self._fresh = False
        if frame is None:
            return None
        if not fresh and region == self._last_region:
            return None
        self._last_region = region
        ox, oy = self._origin()
        left, top, right, bottom = region
        x0, y0 = left - ox, top - oy
        crop = frame[max(0, y0) : bottom - oy, max(0, x0) : right - ox]
        if crop.shape[0] != bottom - top or crop.shape[1] != right - left:
            return None
        return crop.copy()

    def close(self) -> None:
        self._stop_session()


def create_capture(name: str = "auto") -> Capture:
    if name == "window":
        try:
            return WindowCapture()
        except ImportError as exc:
            raise RuntimeError(
                "capture_backend 'window' needs the windows-capture package: "
                "pip install windows-capture"
            ) from exc
    candidates = BACKEND_NAMES if name == "auto" else (name,)
    errors: list[str] = []
    for candidate in candidates:
        try:
            if candidate in ("dxgi", "winrt"):
                return DxcamCapture(candidate)
            if candidate == "mss":
                return MssCapture()
            raise ValueError(f"unknown capture backend: {candidate!r}")
        except ValueError:
            raise
        except Exception as exc:
            errors.append(f"{candidate}: {exc}")
    raise RuntimeError("no capture backend available: " + "; ".join(errors))
