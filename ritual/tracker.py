from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from .config import Settings
from .detect.anchor import FavoursDetector, FavoursLocation
from .detect.items import Detection, ItemRecognizer
from .overlay.model import Highlight
from .prices import PriceBook, value_item

SIG = 8
CELL_CHANGED = 6.0
SCORE_DROP = 0.02
CLEAR_SCORE = 0.85
COUNTER_BOX = (-16, 38, 0, 58)
WINDOW_AROUND_REROLL = (-170, -120, 830, 900)


@dataclass
class TrackerTimings:
    detected: int = 0
    recognised: int = 0
    reason: str = ""


@dataclass
class _Held:
    det: Detection
    highlight: Highlight | None
    row: tuple[str, float | None, bool]
    look: np.ndarray | None = None
    covered: bool = False


@dataclass
class Tracker:
    detector: FavoursDetector
    recognizer: ItemRecognizer
    settings: Settings
    prices: Callable[[], PriceBook | None]
    clock: Callable[[], int] = field(default=lambda: 0)

    loc: FavoursLocation | None = None
    held: list[_Held] = field(default_factory=list)
    shown: list[Highlight] = field(default_factory=list)
    last_sig: np.ndarray | None = None
    seen_sig: np.ndarray | None = None
    counter_sig: np.ndarray | None = None
    pending: bool = False
    empty: set[tuple[int, int]] = field(default_factory=set)
    book: PriceBook | None = None
    timings: TrackerTimings = field(default_factory=TrackerTimings)
    report: list[tuple[str, float | None, bool]] = field(default_factory=list)
    fresh: bool = False

    @property
    def is_open(self) -> bool:
        return self.loc is not None

    def region(self) -> tuple[int, int, int, int] | None:
        last = self.detector.last
        if last is None:
            return None
        k = self.detector.scale
        x, y = last.reroll_xy
        a, b, c, d = (round(v * k) for v in WINDOW_AROUND_REROLL)
        return x + a, y + b, x + c, y + d

    def _grid_sig(self, frame: np.ndarray, loc: FavoursLocation) -> np.ndarray:
        x0, y0, x1, y1 = loc.grid_rect()
        gray = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        return cv2.resize(gray, (loc.cols * SIG, loc.rows * SIG), interpolation=cv2.INTER_AREA).astype(np.int16)

    def _counter_sig(self, frame: np.ndarray, loc: FavoursLocation) -> np.ndarray:
        k = self.detector.scale
        x, y = loc.reroll_xy
        a, b, c, d = (round(v * k) for v in COUNTER_BOX)
        crop = frame[max(0, y + b) : y + d, max(0, x + a) : x + c]
        return cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.int16)

    @staticmethod
    def _changed_cells(a: np.ndarray, b: np.ndarray, loc: FavoursLocation) -> np.ndarray:
        diff = np.abs(a - b).reshape(loc.rows, SIG, loc.cols, SIG).mean(axis=(1, 3))
        return diff > CELL_CHANGED

    def update(self, frame: np.ndarray, allow_search: bool = True) -> list[Highlight] | None:
        loc = self.detector.check_local(frame)
        if loc is None and allow_search and not self.is_open:
            loc = self.detector.locate(frame)
        self.timings = TrackerTimings(detected=self.clock())

        if loc is None:
            if self.is_open:
                self._reset()
                self.timings.reason = "closed"
                self.report, self.fresh = [], True
                return self._show([])
            return None

        just_opened = not self.is_open or loc.reroll_xy != self.loc.reroll_xy
        self.loc = loc
        sig = self._grid_sig(frame, loc)
        if just_opened:
            self.held = []
            self.last_sig = sig
            self.pending = False
            return self._recognise(frame, loc, sig, reset=True, reason="opened")

        moving = self._changed_cells(sig, self.last_sig, loc).any()
        self.last_sig = sig
        if moving:
            self.pending = True
            self.timings.reason = "cover"
            for h in self.held:
                if h.highlight:
                    h.covered = not self._in_sight(frame, loc, h)
            return self._show_held()
        if self.pending or self._changed_cells(sig, self.seen_sig, loc).any():
            self.pending = False
            counter = self._counter_sig(frame, loc)
            rerolled = (
                self.counter_sig is None
                or counter.shape != self.counter_sig.shape
                or np.abs(counter - self.counter_sig).mean() > CELL_CHANGED
            )
            return self._recognise(frame, loc, sig, reset=rerolled,
                                   reason="reroll" if rerolled else "change")
        if self.prices() is not self.book:
            return self._recognise(frame, loc, sig, reset=False, reason="prices")
        return None

    def _reset(self) -> None:
        self.loc = None
        self.held = []
        self.last_sig = None
        self.seen_sig = None
        self.counter_sig = None
        self.pending = False
        self.empty = set()

    def _show(self, highlights: list[Highlight]) -> list[Highlight] | None:
        if highlights == self.shown:
            return None
        self.shown = highlights
        return highlights

    def _show_held(self) -> list[Highlight] | None:
        return self._show([h.highlight for h in self.held if h.highlight and not h.covered])

    def _in_sight(self, frame: np.ndarray, loc: FavoursLocation, h: _Held) -> bool:
        return self.recognizer.in_sight(h.look, self.recognizer.look(frame, loc, h.det))

    def _is_deferred(self, frame: np.ndarray, loc: FavoursLocation, d: Detection) -> bool:
        return self.recognizer.is_deferred(frame, loc, d)

    def _value(self, d: Detection, book: PriceBook | None, is_deferred: bool) -> tuple[str, str] | None:
        if d.entry is None or book is None or (is_deferred and not self.settings.show_deferred):
            return None
        v = value_item(d.entry.names, book, self.settings, any_price=is_deferred)
        return (v.label, v.name) if v else None

    def _highlight(self, loc: FavoursLocation, d: Detection, book: PriceBook | None,
                   is_deferred: bool = False) -> Highlight | None:
        value = self._value(d, book, is_deferred)
        if value is None:
            return None
        x0, y0, _, _ = loc.cell_rect(d.col, d.row)
        _, _, x1, y1 = loc.cell_rect(d.col + d.w - 1, d.row + d.h - 1)
        return Highlight((x0, y0, x1, y1), *value, price_only=is_deferred)

    def _ranked(self, held: list[_Held]) -> list[_Held]:
        return held

    def _recognise(self, frame, loc, sig, reset: bool, reason: str):
        self.counter_sig = self._counter_sig(frame, loc)
        self.seen_sig = sig
        detections = self.recognizer.recognise(frame, loc)
        self.timings.recognised = self.clock()
        self.timings.reason = reason
        book = self.book = self.prices()

        def cells(d: Detection) -> set[tuple[int, int]]:
            return {(d.col + i, d.row + j) for i in range(d.w) for j in range(d.h)}

        if reset:
            self.empty = set()
        known = {(h.det.col, h.det.row, h.det.entry) for h in self.held if h.det.entry}
        deferred = set() if reset else {
            (h.det.col, h.det.row, h.det.entry) for h in self.held if h.row[0].endswith("(deferred)")
        }
        filled = set() if reset else {c for h in self.held if h.det.entry for c in cells(h.det)}
        detections = [
            d for d in detections
            if d.entry is None or d.score >= CLEAR_SCORE or (d.col, d.row, d.entry) in known
            or not cells(d) & (self.empty | filled)
        ]
        taken = {c for d in detections if d.entry for c in cells(d)}
        self.empty |= {
            (c, r) for r in range(loc.rows) for c in range(loc.cols)
            if (c, r) not in taken and (c, r) not in self.empty
            and self.recognizer.looks_empty(frame, loc, c, r)
        }

        before = {(h.det.col, h.det.row, h.det.entry): h for h in self.held if h.highlight}
        new: list[_Held] = []
        claimed = set()
        for d in detections:
            if d.entry is None:
                if reset:
                    item = _Held(d, self._highlight(loc, d, book), (f"? ({d.w}x{d.h} at {d.col},{d.row})", None, False))
                    if item.highlight:
                        item.look = self.recognizer.look(frame, loc, d)
                    new.append(item)
                continue
            claimed |= cells(d)
            name = d.entry.names[0]
            price = book.get(name) if book else None
            div = price.div if price else None
            stays_deferred = (d.col, d.row, d.entry) in deferred and d.score < CLEAR_SCORE
            is_deferred = stays_deferred or self._is_deferred(frame, loc, d)
            highlight = self._highlight(loc, d, book, is_deferred)
            row = (f"{name} (deferred)", div, False) if is_deferred else (name, div, highlight is not None)
            item = _Held(d, highlight, row)
            if highlight:
                item.look = self.recognizer.look(frame, loc, d)
                old = None if reset else before.get((d.col, d.row, d.entry))
                if old and d.score < old.det.score - SCORE_DROP:
                    item.det, item.look = old.det, old.look
                    item.covered = not self._in_sight(frame, loc, item)
            new.append(item)

        if not reset:
            for h in self.held:
                if cells(h.det) & claimed:
                    continue
                if not any(self.recognizer.looks_empty(frame, loc, c, r) for c, r in cells(h.det)):
                    if h.highlight:
                        h.covered = not self._in_sight(frame, loc, h)
                    new.append(h)
        new.sort(key=lambda h: (h.det.col, h.det.row))
        self.held = self._ranked(new)
        report = [h.row for h in new]
        self.fresh = self.fresh or reset or report != self.report
        self.report = report
        return self._show_held()
