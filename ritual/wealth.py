from __future__ import annotations

from typing import Callable

import cv2
import numpy as np

from .detect.items import ItemRecognizer
from .detect.stash import CurrencyTab, GoldReader, TabReading, placements

LOOK_SCALE = 0.25
CHANGED = 12
PATIENCE = 4


class GoldWatcher:
    def __init__(self, send: Callable[[int], None]):
        self.send = send
        self.seen: int | None = None
        self.sent: int | None = None

    def update(self, amount: int | None) -> None:
        if amount is None:
            self.seen = self.sent = None
        elif amount == self.seen and amount != self.sent:
            self.sent = amount
            self.send(amount)
        self.seen = amount


class TabWatcher:
    def __init__(self, tab: CurrencyTab, send: Callable[[dict, list, int], None]):
        self.tab = tab
        self.send = send
        self._close()

    def _close(self) -> None:
        self.is_open = False
        self.look: np.ndarray | None = None
        self.reading: TabReading | None = None
        self.sent: tuple | None = None
        self.seen: tuple | None = None
        self.checks = 0

    def update(self, picture: np.ndarray | None) -> bool:
        if picture is None or not self.tab.is_open(picture, self.is_open):
            if self.is_open:
                self._close()
            return False
        self.is_open = True
        self.checks += 1
        look = cv2.resize(picture, None, fx=LOOK_SCALE, fy=LOOK_SCALE, interpolation=cv2.INTER_AREA).astype(np.int16)
        if self.look is None or np.abs(look - self.look).max() > CHANGED:
            self._merge(self.tab.read(picture))
        self.look = look
        result = self._result()
        settled = result == self.seen and (not result[1] or self.checks >= PATIENCE)
        self.seen = result
        if settled and result != self.sent:
            self.sent = result
            self.send(*result)
        return True

    def _merge(self, new: TabReading) -> None:
        old = self.reading
        if old:
            for name, count in new.slots.items():
                if count is None:
                    new.slots[name] = old.slots[name]
            new.free = [before if now[1] is None else now for now, before in zip(new.free, old.free)]
        self.reading = new

    def _result(self) -> tuple[dict[str, int], list[str], int]:
        items = {name: count for name, count in self.reading.slots.items() if count}
        for name, count in self.reading.free:
            if name and count:
                items[name] = items.get(name, 0) + count
        unread = [name for name, count in self.reading.slots.items() if count is None]
        return items, unread, sum(count is None for _, count in self.reading.free)


class WealthWatcher:
    def __init__(self, recognizer: ItemRecognizer, on_gold: Callable[[int], None],
                 on_tab: Callable[[dict, list, int], None]):
        self.gold_reader = GoldReader()
        self.tab = CurrencyTab(recognizer)
        self.gold = GoldWatcher(on_gold)
        self.stash = TabWatcher(self.tab, on_tab)
        self.place = None

    def update(self, frame: np.ndarray) -> None:
        height, width = frame.shape[:2]
        amounts = (self.gold_reader.read(frame, place) for place in placements(width, height))
        self.gold.update(next((a for a in amounts if a is not None), None))
        places = placements(width, height)
        if self.stash.is_open and self.place in places:
            places = [self.place]
        for place in places:
            if self.stash.update(self.tab.cut(frame, place)):
                self.place = place
                break
