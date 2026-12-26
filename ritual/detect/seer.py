from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR
from .anchor import BASE_HEIGHT, COARSE, FavoursLocation, _best, _load_anchor, _refine, _to_gray

SEARCH_OFFSET = (-220, 904)
GRID_OFFSET = (-777.0, 119.5)
CELL_1440 = 70.1
GRID_COLS, GRID_ROWS = 12, 11
WINDOW = (-830, -80, 125, 975)

THRESHOLD = 0.85
TOP_FRACTION = 0.5
LOCAL_MARGIN = 3
PAIR_TOLERANCE = 5
TRIES = 5


class SeerDetector:
    def __init__(self, client_height: float = BASE_HEIGHT, anchor_dir: Path = ANCHOR_DIR,
                 other_heights: tuple[float, ...] = ()):
        self.sizes = []
        for height in (client_height, *other_heights):
            scale = height / BASE_HEIGHT
            top = _load_anchor(anchor_dir / "shop_top_1440.png", scale)
            search = _load_anchor(anchor_dir / "shop_search_1440.png", scale)
            small = cv2.resize(top, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
            self.sizes.append((scale, top, search, small))
        self.scale, self.top, self.search, self.top_small = self.sizes[0]
        self.last: FavoursLocation | None = None

    @classmethod
    def for_client(cls, width: int, height: int) -> SeerDetector:
        wide = width * 9 / 16
        return cls(height, other_heights=(wide,) if wide < height * 0.99 else ())

    def _near(self, gray: np.ndarray, tmpl: np.ndarray, x: int, y: int, margin: int):
        return _best(gray, tmpl, x - margin, y - margin, x + margin, y + margin)

    def _search_xy(self, x: int, y: int) -> tuple[int, int]:
        return x + round(SEARCH_OFFSET[0] * self.scale), y + round(SEARCH_OFFSET[1] * self.scale)

    def locate(self, frame: np.ndarray) -> FavoursLocation | None:
        gray = _to_gray(frame)
        half = gray[: int(gray.shape[0] * TOP_FRACTION)]
        small = cv2.resize(half, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
        for size in self.sizes:
            self.scale, self.top, self.search, self.top_small = size
            found = self._locate(gray, small)
            if found:
                self.last = found
                return found
        return None

    def _locate(self, gray: np.ndarray, small: np.ndarray) -> FavoursLocation | None:
        res = cv2.matchTemplate(small, self.top_small, cv2.TM_CCOEFF_NORMED)
        h, w = self.top_small.shape
        margin = round(2 / COARSE) + 2
        for _ in range(TRIES):
            _, coarse, _, (cx, cy) = cv2.minMaxLoc(res)
            if coarse < THRESHOLD - 0.15:
                return None
            score, xy = self._near(gray, self.top, round(cx / COARSE), round(cy / COARSE), margin)
            if score >= THRESHOLD:
                other, _ = self._near(gray, self.search, *self._search_xy(*xy), PAIR_TOLERANCE)
                if other >= THRESHOLD:
                    return self._location(gray, xy, min(score, other))
            res[max(0, cy - h) : cy + h, max(0, cx - w) : cx + w] = -1
        return None

    def _location(self, gray: np.ndarray, xy: tuple[int, int], score: float) -> FavoursLocation:
        s = self.scale
        x, y = _refine(gray, self.top, xy) if s != 1.0 else xy
        return FavoursLocation(
            reroll_xy=xy, grid_x=x + GRID_OFFSET[0] * s, grid_y=y + GRID_OFFSET[1] * s,
            cell=CELL_1440 * s, score=score, cols=GRID_COLS, rows=GRID_ROWS,
        )

    def check_local(self, frame: np.ndarray) -> FavoursLocation | None:
        if self.last is None:
            return None
        x0, y0, x1, y1 = self.region()
        gray = _to_gray(frame[y0:y1, x0:x1])
        x, y = self.last.reroll_xy
        x, y = x - x0, y - y0
        for tmpl, (ax, ay) in ((self.top, (x, y)), (self.search, self._search_xy(x, y))):
            if self._near(gray, tmpl, ax, ay, LOCAL_MARGIN)[0] >= THRESHOLD:
                return self.last
        return None

    def region(self) -> tuple[int, int, int, int] | None:
        if self.last is None:
            return None
        x, y = self.last.reroll_xy
        a, b, c, d = (round(v * self.scale) for v in WINDOW)
        return max(0, x + a), max(0, y + b), x + c, y + d
