from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from .config import Settings
from .detect.combinations import STILL_OPEN, THRESHOLD, CombinationsDetector, ListLocation, RuneReader, RuneRow
from .overlay.model import Highlight
from .prices import PriceBook
from .prices.recipes import Offer, RecipeBook
from .tracker import TrackerTimings

PIXEL_CHANGED = 14
SHARE_CHANGED = 0.0015
SAME_ROW = 8
JITTER = 2
PATIENCE = 3
SURE_RUNES = 3
HINT = 0.5
REPORT_ANYWAY = 15
NO_PRICE = {"en": "no price", "ru": "без цены"}
EDGE = 18


@dataclass
class _Seen:
    pos: float
    row: RuneRow
    offer: Offer
    missed: int = 0
    doubts: int = 0
    reads: int = 1

    @property
    def in_sight(self) -> bool:
        return self.missed < PATIENCE


@dataclass
class ExpeditionTracker:
    detector: CombinationsDetector
    reader: RuneReader
    recipes: RecipeBook
    settings: Settings
    prices: Callable[[], PriceBook | None]
    clock: Callable[[], int] = field(default=lambda: 0)

    loc: ListLocation | None = None
    seen: list[_Seen] = field(default_factory=list)
    offset: float = 0.0
    last_view: np.ndarray | None = None
    settled: bool = False
    lost: int = 0
    unsure: int = 0
    restless: int = 0
    absent_at: int = 0
    shown: list[Highlight] = field(default_factory=list)
    book: PriceBook | None = None
    timings: TrackerTimings = field(default_factory=TrackerTimings)
    report: list[dict] = field(default_factory=list)
    fresh: bool = False

    @property
    def is_open(self) -> bool:
        return self.loc is not None

    def region(self) -> tuple[int, int, int, int]:
        return self.detector.region()

    def update(self, frame: np.ndarray, allow_search: bool = True) -> list[Highlight] | None:
        loc = self.detector.check_local(frame)
        if loc is None and allow_search and not self.is_open:
            loc = self.detector.locate(frame)
        self.timings = TrackerTimings(detected=self.clock())
        if loc is None:
            if not self.is_open:
                loc = self._behind_a_tooltip(frame)
                if loc is None:
                    return None
            elif self.detector.half_covered(frame, STILL_OPEN):
                loc = self.loc
            else:
                self.lost += 1
                if self.lost < PATIENCE:
                    self.settled = False
                    return None
        if loc is None:
            self.lost = self.unsure = self.restless = 0
            self.loc, self.seen, self.last_view = None, [], None
            self.timings.reason = "closed"
            self.report, self.fresh = [], True
            self.absent_at = self.clock()
            return self._show([])

        opened = not self.is_open
        if not opened and loc.scale == self.loc.scale and max(abs(loc.x - self.loc.x), abs(loc.y - self.loc.y)) <= 1:
            loc = self.loc
        self.loc, self.lost = loc, 0
        view = self.reader.view(frame, loc)
        moved = opened or self._changed(view)
        self.last_view = view
        repriced = self.prices() is not self.book
        if not moved and self.settled and not repriced:
            return None
        self.settled = not moved
        first = opened or not self.report
        self.timings.reason = "opened" if first else "prices" if repriced and not moved else "scroll"
        self.book = self.prices()
        self._merge(self.reader.read(view))
        if self.unsure or any(
                s.in_sight and (s.missed or s.doubts or s.reads < 2) for s in self.seen):
            self.settled = False
        self.timings.recognised = self.clock()
        if repriced:
            for s in self.seen:
                s.offer = self._offer(s.row)
        self.restless = 0 if self.settled else self.restless + 1
        if self.settled or self.restless % REPORT_ANYWAY == 0:
            self._update_report()
        return self._show(self._highlights(loc))

    def _behind_a_tooltip(self, frame: np.ndarray) -> ListLocation | None:
        loc = self.detector.half_covered(frame, HINT)
        if loc is None:
            self.absent_at = self.clock()
        if loc is None or loc.score < THRESHOLD:
            return None
        rows = self.reader.read(self.reader.view(frame, loc))
        return loc if any(self._quality(r) >= SURE_RUNES for r in rows) else None

    def _changed(self, view: np.ndarray) -> bool:
        diff = cv2.absdiff(view, self.last_view).max(2)
        return float((diff > PIXEL_CHANGED).mean()) > SHARE_CHANGED

    def _offer(self, row: RuneRow) -> Offer:
        return self.recipes.offer(row.runes, self.book, self.settings.expedition_currency)

    def _scrolled_by(self, rows: list[RuneRow]) -> float | None:
        votes = Counter()
        for row in rows:
            for s in self.seen:
                same = [a == b for a, b in zip(s.row.runes, row.runes) if a and b]
                if len(same) > 1 and all(same):
                    votes[round(s.pos - row.y)] += len(same)
        if not votes:
            return None
        near = {d: sum(n for e, n in votes.items() if abs(e - d) <= 2) for d in votes}
        best = min(near, key=lambda d: (-near[d], abs(d - self.offset)))
        return self.offset if abs(best - self.offset) <= JITTER else best

    def _at(self, pos: float) -> _Seen | None:
        return next((s for s in self.seen if abs(s.pos - pos) <= SAME_ROW), None)

    @staticmethod
    def _conflict(old: _Seen, row: RuneRow) -> bool:
        return any(a and b and a != b for a, b in zip(old.row.runes, row.runes))

    def _merge(self, rows: list[RuneRow]) -> None:
        offset = self._scrolled_by(rows) if rows else self.offset
        found = [(row, self._at(row.y + offset)) for row in rows] if offset is not None else []
        clashes = sum(old is not None and self._conflict(old, row) for row, old in found)
        if offset is None or clashes * 2 > sum(old is not None for _, old in found):
            if self.seen and self.unsure < PATIENCE - 1:
                self.unsure += 1
                return
            self.seen, offset = [], 0.0
            found = [(row, None) for row in rows]
        self.offset, self.unsure = offset, 0
        matched = {id(old) for _, old in found if old}
        for s in self.seen:
            s.missed = 0 if id(s) in matched else min(PATIENCE, s.missed + 1)
        for row, old in found:
            if old is None:
                self.seen.append(_Seen(row.y + offset, row, self._offer(row)))
                continue
            old.reads += 1
            clash = self._conflict(old, row)
            old.doubts = old.doubts + 1 if clash else 0
            if self._quality(row) > self._quality(old.row) and not clash or old.doubts >= PATIENCE:
                old.row, old.offer, old.doubts = row, self._offer(row), 0
        self.seen.sort(key=lambda s: s.pos)

    @staticmethod
    def _quality(row: RuneRow) -> int:
        return sum(r is not None for r in row.runes)

    def _best(self) -> _Seen | None:
        priced = [s for s in self.seen if s.offer.low is not None]
        return max(priced, key=lambda s: s.offer.low) if len(priced) > 0 else None

    def _update_report(self) -> None:
        best = self._best()
        report = [
            {"name": s.offer.title if s.offer.rewards else None,
             "item": s.offer.rewards[0].name if s.offer.rewards else None,
             "runes": list(s.row.runes), "div": s.offer.low, "label": s.offer.label, "best": s is best}
            for s in self.seen
        ]
        if report != self.report:
            self.report, self.fresh = report, True

    def _highlights(self, loc: ListLocation) -> list[Highlight]:
        height = self.last_view.shape[0] * 2
        best = self._best()
        out = []
        for s in self.seen:
            y = s.pos - self.offset
            size = s.row.bottom - s.row.top
            top = y + s.row.top - s.row.y
            middle = top + size / 2
            if not 0 <= middle <= height:
                continue
            if s.offer.label:
                label = s.offer.label
            elif s.offer.rewards:
                label = NO_PRICE[self.settings.language]
            elif s.reads > 1:
                label = "?"
            else:
                continue
            lit = s is best
            rect = loc.row_rect(top, top + size) if lit and s.in_sight else (0, 0, 0, 0)
            out.append(Highlight(rect, label, s.offer.title if s.offer.rewards else "",
                                 price_only=not lit, tag=loc.tag(middle)))
        if best:
            middle = best.pos - self.offset + (best.row.bottom + best.row.top) / 2 - best.row.y
            if middle < 0 or middle > height:
                up = middle < 0
                at = loc.tag(-EDGE if up else height + EDGE, arrow=True)
                out.append(Highlight((0, 0, 0, 0), f"{'↑' if up else '↓'} {best.offer.label}",
                                     best.offer.title, tag=at))
        return out

    def _show(self, highlights: list[Highlight]) -> list[Highlight] | None:
        if highlights == self.shown:
            return None
        self.shown = highlights
        return highlights
