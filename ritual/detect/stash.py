from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR, RESOURCES
from .anchor import BASE_HEIGHT
from .digits import GoldDigits, StackDigits
from .items import ItemRecognizer, S

SLOTS_FILE = RESOURCES / "data" / "stash.json"
BASE_WIDTH = 2560
CELL = 70
FRAME = 2
FIT = 0.8
OPEN_SHARE = 0.6
OPEN_MIN_SHARE = 0.4
FREE_FIT = 0.8
FREE_MARGIN = 0.03
EMPTY_CELL = 0.8
EDGE = 6
MIN_SCALE = 0.7
FILLED_CONTRAST = 0.6
GHOST_CONTRAST = 0.4
NUMBER = (4, 66, 27)
FIRST_DIGIT = (6, 13)

GOLD_MARK = (1692, 1155)
GOLD_SCORE = 0.8
GOLD_LINE = (1737, 1160, 96, 28)
GOLD_BRIGHT = 245.0


@dataclass(frozen=True)
class Placement:
    scale: float
    top: float = 0.0

    def cut(self, frame: np.ndarray, x: int, y: int, w: int, h: int, right: bool = False) -> np.ndarray | None:
        k = self.scale
        x0 = x * k
        if right and abs(frame.shape[1] - BASE_WIDTH * k) > 1.5:
            x0 = frame.shape[1] - (BASE_WIDTH - x) * k
        y0 = self.top + y * k
        if x0 < 0 or y0 < 0 or x0 + w * k > frame.shape[1] + 1 or y0 + h * k > frame.shape[0] + 1:
            return None
        if k == 1:
            x0, y0 = round(x0), round(y0)
            return frame[y0 : y0 + h, x0 : x0 + w]
        move = np.float32([[k, 0, x0 + (k - 1) / 2], [0, k, y0 + (k - 1) / 2]])
        return cv2.warpAffine(frame, move, (w, h), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)


def placements(width: int, height: int) -> list[Placement]:
    k = height / BASE_HEIGHT
    found = [Placement(1.0 if abs(k - 1) < 0.002 else k)]
    wide = width / BASE_WIDTH
    if wide < k * 0.99:
        found += [Placement(wide, (height - BASE_HEIGHT * wide) / 2), Placement(wide)]
    return found


@dataclass
class TabReading:
    slots: dict[str, int | None] = field(default_factory=dict)
    free: list[tuple[str | None, int | None]] = field(default_factory=list)


class CurrencyTab:
    def __init__(self, recognizer: ItemRecognizer, anchor_dir: Path = ANCHOR_DIR, slots_file: Path = SLOTS_FILE):
        layout = json.loads(slots_file.read_text(encoding="utf-8"))["currency"]
        self.recognizer = recognizer
        self.free = [tuple(xy) for xy in layout["free"]]
        group = recognizer.groups[1, 1]
        index = {name: i for i, e in enumerate(group.entries) for name in e.names}
        self.slots = [(x, y, name) for x, y, name in layout["slots"] if name in index]
        chosen = [index[name] for _, _, name in self.slots]
        self.art = group.colour[chosen].reshape(-1, S * S, 3)
        self.shape = group.M[chosen][:, :, None]
        self.digits = StackDigits(anchor_dir)
        self.empty = cv2.imread(str(anchor_dir / "stash_empty_1440.png"))
        places = [xy[:2] for xy in (*self.slots, *self.free)]
        self.x0, self.y0 = (min(p[i] for p in places) - 4 for i in (0, 1))
        self.x1, self.y1 = (max(p[i] for p in places) + CELL + 10 for i in (0, 1))

    def cut(self, frame: np.ndarray, place: Placement) -> np.ndarray | None:
        if place.scale < MIN_SCALE:
            return None
        return place.cut(frame, self.x0, self.y0, self.x1 - self.x0, self.y1 - self.y0)

    def _cell(self, tab: np.ndarray, x: int, y: int) -> np.ndarray:
        x, y = x - self.x0 + FRAME, y - self.y0 + FRAME
        return tab[y : y + CELL, x : x + CELL]

    def fits(self, tab: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        cells = np.stack([
            cv2.resize(self._cell(tab, x, y), (S, S), interpolation=cv2.INTER_AREA) for x, y, _ in self.slots
        ]).reshape(len(self.slots), S * S, 3).astype(np.float32)
        n = 3 * self.shape.sum(axis=(1, 2))
        seen, art = cells * self.shape, self.art

        def total(a):
            return a.sum(axis=(1, 2))

        cov = total(seen * art) - total(seen) * total(art) / n
        seen_spread = total(seen * seen) - total(seen) ** 2 / n
        art_spread = np.maximum(total(art * art) - total(art) ** 2 / n, 1.0)
        return cov / np.sqrt(np.maximum(seen_spread, 1.0) * art_spread), cov / art_spread

    def is_open(self, tab: np.ndarray, was_open: bool = False) -> bool:
        fit, _ = self.fits(tab)
        return bool((fit > FIT).mean() >= (OPEN_MIN_SHARE if was_open else OPEN_SHARE))

    def _number(self, tab: np.ndarray, x: int, y: int) -> int | None:
        top, width, height = NUMBER
        x, y = x - self.x0, y - self.y0 + top
        return self.digits.read(tab[y : y + height, x : x + width].min(axis=2), FIRST_DIGIT) or None

    def read(self, tab: np.ndarray) -> TabReading:
        fit, contrast = self.fits(tab)
        reading = TabReading()
        for (x, y, name), score, gain in zip(self.slots, fit, contrast):
            count = None
            if score > FIT and gain < GHOST_CONTRAST:
                count = 0
            elif score > FIT and gain > FILLED_CONTRAST:
                count = self._number(tab, x, y)
            reading.slots[name] = count
        for x, y in self.free:
            reading.free.append(self._free(tab, x, y))
        return reading

    def _free(self, tab: np.ndarray, x: int, y: int) -> tuple[str | None, int | None]:
        cell = self._cell(tab, x, y)
        middle = self.empty[EDGE:-EDGE, EDGE:-EDGE]
        if cv2.matchTemplate(cell[3:-3, 3:-3], middle, cv2.TM_CCOEFF_NORMED).max() > EMPTY_CELL:
            return None, 0
        group = self.recognizer.groups[1, 1]
        small = cv2.resize(cell, (S, S), interpolation=cv2.INTER_AREA)
        i, fit, margin = group.score(small, grey=False)
        names = group.entries[i].names
        if fit < FREE_FIT or margin < FREE_MARGIN or len(names) > 1:
            return None, None
        return names[0], self._number(tab, x, y)


class GoldReader:
    def __init__(self, anchor_dir: Path = ANCHOR_DIR):
        self.mark = cv2.imread(str(anchor_dir / "gold_1440.png"))
        self.digits = GoldDigits(anchor_dir)

    def read(self, frame: np.ndarray, place: Placement) -> int | None:
        x, y = GOLD_MARK
        h, w = self.mark.shape[:2]
        near = place.cut(frame, x - 3, y - 3, w + 6, h + 6, right=True)
        if near is None or cv2.matchTemplate(near, self.mark, cv2.TM_CCOEFF_NORMED).max() < GOLD_SCORE:
            return None
        line = place.cut(frame, *GOLD_LINE, right=True)
        bright = np.minimum(line[:, :, 2].astype(np.float32) * (255.0 / GOLD_BRIGHT), 255.0)
        return self.digits.read(bright)
