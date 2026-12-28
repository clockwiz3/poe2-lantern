from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

from . import console
from .capture import Capture, GameWindow, find_game_window, is_in_sight
from .config import Settings
from .detect.anchor import FavoursDetector
from .detect.combinations import CombinationsDetector, RuneReader
from .detect.items import ItemRecognizer
from .detect.rumours import RumourReader, RumoursDetector, WorldMapDetector
from .detect.seer import SeerDetector
from .expedition import ExpeditionTracker
from .overlay.model import Highlight
from .prices import PriceBook
from .prices.recipes import RecipeBook
from .rumours import RumoursTracker
from .seer import SeerTracker
from .tracker import Tracker
from .wealth import WealthWatcher

FULL_SEARCH_S = 0.5
WINDOW_LOOKUP_S = 1.0
SNAPSHOT_WAIT_S = 0.3
RETURN_S = 0.3
CLOSE_TRIES = 10


class LatencyLog:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f = path.open("a", encoding="utf-8")
        self._lock = threading.Lock()

    def write(self, record: dict) -> None:
        with self._lock:
            self._f.write(json.dumps(record) + "\n")
            self._f.flush()


class Pipeline(threading.Thread):
    def __init__(
        self,
        settings: Settings,
        capture: Capture,
        recognizer: ItemRecognizer,
        prices: Callable[[], PriceBook | None],
        on_highlights: Callable[[list[Highlight], dict], None],
        on_game_rect: Callable[[tuple[int, int, int, int] | None], None],
        title: str = "Path of Exile 2",
        on_report: Callable[[str, list, dict], None] | None = None,
        find_window: Callable[[str], GameWindow | None] | None = None,
        on_combinations: Callable[[str, list[dict], dict], None] | None = None,
        on_snapshot: Callable[[np.ndarray | None], None] | None = None,
        wealth: WealthWatcher | None = None,
        in_sight: Callable[[GameWindow], bool] | None = None,
    ):
        super().__init__(name="pipeline", daemon=True)
        self.settings = settings
        self.capture = capture
        self.recognizer = recognizer
        self.prices = prices
        self.on_highlights = on_highlights
        self.on_game_rect = on_game_rect
        self.title = title
        self.on_report = on_report
        self.on_combinations = on_combinations
        self.runes = RuneReader() if settings.expedition else None
        self.rumours = RumourReader() if settings.rumours else None
        self.recipes = RecipeBook.load() if settings.expedition else None
        self.find_window = find_window or find_game_window
        self.in_sight = in_sight or (is_in_sight if find_window is None else lambda game: True)
        self.on_snapshot = on_snapshot
        self.wealth = wealth
        self._snapshot_wanted = threading.Event()
        self._stopping = threading.Event()
        self._capture_failed = False
        self.client: tuple[int, int, int, int] | None = None
        self.game: GameWindow | None = None
        self.hidden = False
        self.trackers: list[Tracker | ExpeditionTracker | RumoursTracker] = []
        self.canvas: np.ndarray | None = None

    def stop(self) -> None:
        self._stopping.set()

    def request_snapshot(self) -> None:
        self._snapshot_wanted.set()

    @property
    def game_hwnd(self) -> int | None:
        return self.game.hwnd if self.game else None

    def _look_away(self) -> None:
        self.canvas[:] = 0
        now = time.perf_counter_ns()
        for tracker in self.trackers:
            self._update(tracker, True, now, now)
            for _ in range(CLOSE_TRIES):
                if not tracker.is_open:
                    break
                self._update(tracker, True, now, now)
        if self.wealth:
            self.wealth.update(self.canvas)

    def _take_snapshot(self) -> None:
        self._snapshot_wanted.clear()
        frame = None
        if self.client and not self.hidden:
            until = time.perf_counter() + SNAPSHOT_WAIT_S
            while frame is None and time.perf_counter() < until:
                try:
                    frame = self.capture.grab(self.client)
                except Exception as exc:
                    console.info(f"Screen capture failed ({self.capture.name}): {exc!r}")
                    break
                if frame is not None and not self.in_sight(self.game):
                    frame = None
                    break
                if frame is None:
                    self._stopping.wait(0.02)
            if frame is not None:
                self.canvas[:frame.shape[0], :frame.shape[1]] = frame
            elif self.canvas is not None and self.canvas.any():
                frame = self.canvas
        if self.on_snapshot:
            self.on_snapshot(None if frame is None else frame.copy())

    def _new_game_rect(self, client) -> None:
        self.client = client
        if client is None:
            self.trackers = []
            self.canvas = None
        else:
            w, h = client[2] - client[0], client[3] - client[1]
            self.canvas = np.zeros((h, w, 3), np.uint8)
            self.trackers = [Tracker(
                FavoursDetector.for_client(w, h), self.recognizer, self.settings,
                self.prices, clock=time.perf_counter_ns,
            )]
            self.trackers.append(SeerTracker(
                SeerDetector.for_client(w, h), self.recognizer, self.settings,
                self.prices, clock=time.perf_counter_ns,
            ))
            if self.runes:
                self.trackers.append(ExpeditionTracker(
                    CombinationsDetector.for_client(w, h), self.runes, self.recipes, self.settings,
                    self.prices, clock=time.perf_counter_ns,
                ))
            if self.rumours:
                self.trackers.append(RumoursTracker(
                    RumoursDetector.for_client(w, h), self.rumours, self.settings.language, WorldMapDetector(w, h),
                    clock=time.perf_counter_ns,
                ))
        self.on_game_rect(client)

    def _region(self, trackers: list, full: bool) -> tuple[int, int, int, int]:
        left, top, right, bottom = self.client
        regions = [t.region() for t in trackers]
        if full or None in regions:
            return self.client
        x0, y0 = (max(0, min(r[i] for r in regions)) for i in (0, 1))
        x1 = min(right - left, max(r[2] for r in regions))
        y1 = min(bottom - top, max(r[3] for r in regions))
        return left + x0, top + y0, left + x1, top + y1

    def run(self) -> None:
        errors = 0
        while not self._stopping.is_set():
            try:
                self._loop()
            except Exception:
                import traceback

                errors += 1
                traceback.print_exc()
                self._stopping.wait(min(5.0, 0.5 * errors))

    def _loop(self) -> None:
        next_lookup = 0.0
        next_full = 0.0
        ready_at = 0.0
        while not self._stopping.is_set():
            now = time.perf_counter()
            if now >= next_lookup:
                next_lookup = now + WINDOW_LOOKUP_S
                game = self.find_window(self.title)
                client = game.client if game else None
                self.game = game
                if client != self.client:
                    self._new_game_rect(client)
                set_target = getattr(self.capture, "set_target", None)
                if set_target:
                    set_target(game.hwnd if game else None)
            if self.game and self.in_sight(self.game):
                if self.hidden and now >= ready_at:
                    self.hidden, next_full = False, 0.0
            else:
                ready_at = now + RETURN_S
                if not self.hidden:
                    self.hidden = True
                    if self.trackers:
                        self._look_away()
            if self._snapshot_wanted.is_set():
                self._take_snapshot()
            if not self.trackers:
                self._snapshot_wanted.wait(WINDOW_LOOKUP_S)
                continue
            if self.hidden:
                self._snapshot_wanted.wait(1.0 / self.settings.poll_idle_hz)
                continue

            opened = [t for t in self.trackers if t.is_open]
            full = not opened and now >= next_full
            active = opened or [t for t in self.trackers if full or not isinstance(t, (SeerTracker, RumoursTracker))]
            on_map = [] if opened else [t for t in self.trackers if isinstance(t, RumoursTracker) and t.map_open]
            if on_map:
                active = on_map + [t for t in active if full and t not in on_map]
            if full:
                next_full = now + FULL_SEARCH_S
            search = full or bool(on_map)
            region = self._region(active, search)
            t_grab = time.perf_counter_ns()
            try:
                frame = self.capture.grab(region)
            except Exception as exc:
                frame = None
                if not self._capture_failed:
                    self._capture_failed = True
                    console.info(f"Screen capture failed ({self.capture.name}): {exc!r}")
            t_frame = time.perf_counter_ns()
            if not self.in_sight(self.game):
                continue
            if frame is not None:
                ox, oy = region[0] - self.client[0], region[1] - self.client[1]
                self.canvas[oy : oy + frame.shape[0], ox : ox + frame.shape[1]] = frame
            for tracker in active:
                was_open = tracker.is_open
                if isinstance(tracker, RumoursTracker):
                    waiting = was_open and not tracker.settled
                else:
                    waiting = was_open and (
                        self.prices() is not tracker.book or not getattr(tracker, "settled", True))
                if frame is not None or waiting:
                    self._update(tracker, search, t_grab, t_frame)
                if tracker.is_open:
                    break
            if full and self.wealth and not any(t.is_open for t in active):
                self.wealth.update(self.canvas)
            hz = self.settings.poll_open_hz if on_map or any(t.is_open for t in active) else self.settings.poll_idle_hz
            delay = 1.0 / hz - (time.perf_counter() - now)
            if delay > 0:
                self._stopping.wait(delay)

    def _update(self, tracker: Tracker | ExpeditionTracker | RumoursTracker, full: bool, t_grab: int, t_frame: int) -> None:
        result = tracker.update(self.canvas, allow_search=full)
        tm = tracker.timings
        expedition = isinstance(tracker, ExpeditionTracker)
        module = ("expedition" if expedition else "seer" if isinstance(tracker, SeerTracker)
                  else "rumours" if isinstance(tracker, RumoursTracker) else "ritual")
        record = {
            "module": module,
            "reason": tm.reason, "items": len(result or []),
            "t_grab": t_grab, "t_frame": t_frame,
            "t_detected": tm.detected, "t_recognised": tm.recognised or tm.detected,
            "overlay_changed": result is not None,
            "t_absent": getattr(tracker, "absent_at", 0) or t_grab,
            "score": round(tracker.loc.score, 3) if tracker.loc else None,
        }
        on_report = self.on_combinations if expedition else self.on_report
        if isinstance(tracker, (SeerTracker, RumoursTracker)):
            on_report = None
        if tracker.fresh and on_report:
            tracker.fresh = False
            on_report(tm.reason, list(tracker.report), record)
        if result is not None:
            self.on_highlights(result, record)
