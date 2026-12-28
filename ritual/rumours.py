from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from .detect.anchor import _to_gray
from .detect.rumours import PanelLocation, Rumour, RumourReader, RumoursDetector, WorldMapDetector, panel_lines, text_end
from .overlay.model import Highlight
from .tracker import TrackerTimings

UNKNOWN = "?"
PATIENCE = 2
PIXEL_CHANGED = 14
SHARE_CHANGED = 0.0015


@dataclass
class RumoursTracker:
    detector: RumoursDetector
    reader: RumourReader
    language: str = "en"
    world_map: WorldMapDetector | None = None
    clock: Callable[[], int] = field(default=lambda: 0)

    map_open: bool = False
    loc: PanelLocation | None = None
    view: np.ndarray | None = None
    found: list[Rumour | None | str] = field(default_factory=list)
    settled: bool = True
    lost: int = 0
    absent_at: int = 0
    shown: list[Highlight] = field(default_factory=list)
    timings: TrackerTimings = field(default_factory=TrackerTimings)
    fresh: bool = False

    @property
    def is_open(self) -> bool:
        return self.loc is not None

    def region(self) -> tuple[int, int, int, int] | None:
        return self.detector.region()

    def update(self, frame: np.ndarray, allow_search: bool = True) -> list[Highlight] | None:
        if not self.is_open and not allow_search:
            return None
        if self.world_map and not self.is_open:
            self.map_open = self.world_map.is_open(frame)
        loc = self.detector.check_local(frame) if self.is_open else self.detector.locate(frame)
        self.timings = TrackerTimings(detected=self.clock())
        if loc is None:
            return self._missing()
        opened = not self.is_open
        self.loc, self.lost = loc, 0
        self.timings.reason = "opened" if opened else "moved"
        view = panel_lines(_to_gray(frame), loc)
        if opened or self._changed(view):
            self.found = self.reader.read(view)
            self.settled = None not in self.found
        else:
            self.settled = True
        self.view = view
        self.timings.recognised = self.clock()
        return self._show([
            self._tag(line, rumour) for line, rumour in enumerate(self.found)
            if rumour or rumour is None and self.settled
        ])

    def _tag(self, line: int, rumour: Rumour | None) -> Highlight:
        nothing = (0, 0, 0, 0)
        if rumour is None:
            return Highlight(nothing, UNKNOWN, price_only=True, tag=self.loc.tag(line))
        if not rumour.boss:
            return Highlight(nothing, rumour.tier, rumour.island, tag=self.loc.tag(line), tone=rumour.tier)
        boss = rumour.boss[self.language]
        return Highlight(nothing, boss if rumour.name_only else f"{rumour.tier} · {boss}", rumour.island,
                         tag=self.loc.tag(line, text_end(self.view, line)),
                         tone="special" if rumour.name_only else rumour.tier)

    def _missing(self) -> list[Highlight] | None:
        if not self.is_open:
            self.absent_at = self.clock()
            return None
        self.lost += 1
        self.settled = self.lost >= PATIENCE
        if not self.settled:
            return None
        self.loc, self.view, self.found, self.lost = None, None, [], 0
        self.timings.reason = "closed"
        self.absent_at = self.clock()
        return self._show([])

    def _changed(self, view: np.ndarray) -> bool:
        return float((cv2.absdiff(view, self.view) > PIXEL_CHANGED).mean()) > SHARE_CHANGED

    def _show(self, highlights: list[Highlight]) -> list[Highlight] | None:
        if highlights == self.shown:
            return None
        self.shown = highlights
        return highlights
