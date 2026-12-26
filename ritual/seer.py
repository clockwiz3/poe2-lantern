from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .detect.anchor import FavoursLocation
from .detect.items import Detection
from .detect.seer import SeerDetector
from .expedition import NO_PRICE
from .overlay.model import Highlight
from .prices import PriceBook, value_item
from .tracker import Tracker, _Held

MOSTLY_UNIQUES = 0.5
UNKNOWN = "?"
LARGEST = (2, 4)


@dataclass
class SeerTracker(Tracker):
    detector: SeerDetector
    only_uniques: bool = False

    def region(self) -> tuple[int, int, int, int] | None:
        return self.detector.region()

    def update(self, frame: np.ndarray, allow_search: bool = True) -> list[Highlight] | None:
        if not self.is_open and not allow_search:
            return None
        return super().update(frame, allow_search)

    def _reset(self) -> None:
        super()._reset()
        self.only_uniques = False

    def _counter_sig(self, frame: np.ndarray, loc: FavoursLocation) -> np.ndarray:
        return np.zeros(1, np.int16)

    def _is_deferred(self, frame: np.ndarray, loc: FavoursLocation, d: Detection) -> bool:
        return False

    def _offers_uniques(self, frame: np.ndarray, loc: FavoursLocation) -> bool:
        occupied = self.recognizer.occupancy(frame, loc)
        framed = np.zeros_like(occupied)
        for c, r, w, h in self.recognizer.outlines(frame, loc, occupied):
            framed[r : r + h, c : c + w] = True
        return bool(framed.sum() > MOSTLY_UNIQUES * occupied.sum())

    def _recognise(self, frame, loc, sig, reset: bool, reason: str):
        if not self.only_uniques:
            if not self._offers_uniques(frame, loc):
                self.seen_sig = sig
                self.book = self.prices()
                return self._show([])
            self.only_uniques = reset = True
            reason = "opened"
        return super()._recognise(frame, loc, sig, reset, reason)

    def _value(self, d: Detection, book: PriceBook | None, is_deferred: bool) -> tuple[str, str] | None:
        if d.entry is None:
            return (UNKNOWN, "") if d.w <= LARGEST[0] and d.h <= LARGEST[1] else None
        if book is None:
            return None
        name = d.entry.names[0]
        if all(book.get(n) is None for n in d.entry.names):
            return NO_PRICE[self.settings.language], name
        v = value_item(d.entry.names, book, self.settings, any_price=True)
        if v is None:
            return None
        amount, currency = v.label.lstrip("~").split()
        return f"<1 {currency}" if amount == "0" else v.label, v.name

    def _ranked(self, held: list[_Held]) -> list[_Held]:
        priced = [h for h in held if h.highlight and h.row[1] is not None]
        best = max(priced, key=lambda h: h.row[1], default=None)
        for h in held:
            if h.highlight:
                h.highlight = replace(h.highlight, price_only=h is not best)
        return held
