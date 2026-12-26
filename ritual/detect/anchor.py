from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR

BASE_HEIGHT = 1440
DEFER_OFFSET = (606, -6)
GRID_OFFSET = (-91.0, 87.0)
CELL_1440 = 70.2
GRID_COLS, GRID_ROWS = 12, 10

THRESHOLD = 0.85
COARSE = 0.5
SEARCH_TOP_FRACTION = 0.6
LOCAL_MARGIN = 12
PAIR_TOLERANCE = 6


@dataclass(frozen=True)
class FavoursLocation:
    reroll_xy: tuple[int, int]
    grid_x: float
    grid_y: float
    cell: float
    score: float
    cols: int = GRID_COLS
    rows: int = GRID_ROWS

    def grid_rect(self) -> tuple[int, int, int, int]:
        return (
            round(self.grid_x),
            round(self.grid_y),
            round(self.grid_x + self.cols * self.cell),
            round(self.grid_y + self.rows * self.cell),
        )

    def cell_rect(self, col: int, row: int) -> tuple[int, int, int, int]:
        x0 = self.grid_x + col * self.cell
        y0 = self.grid_y + row * self.cell
        return round(x0), round(y0), round(x0 + self.cell), round(y0 + self.cell)


def _to_gray(frame: np.ndarray) -> np.ndarray:
    return frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def _peak(before: float, top: float, after: float) -> float:
    bend = before - 2 * top + after
    return 0.0 if bend >= 0 else float(np.clip((before - after) / (2 * bend), -0.5, 0.5))


def _refine(gray: np.ndarray, tmpl: np.ndarray, xy: tuple[int, int]) -> tuple[float, float]:
    x, y = xy
    h, w = tmpl.shape
    if x < 1 or y < 1 or x + w >= gray.shape[1] or y + h >= gray.shape[0]:
        return float(x), float(y)
    near = cv2.matchTemplate(gray[y - 1 : y + h + 1, x - 1 : x + w + 1], tmpl, cv2.TM_CCOEFF_NORMED)
    return x + _peak(*near[1]), y + _peak(*near[:, 1])


def _best(gray: np.ndarray, tmpl: np.ndarray, x0: int, y0: int, x1: int, y1: int):
    h, w = tmpl.shape
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(gray.shape[1] - w, x1)
    y1 = min(gray.shape[0] - h, y1)
    if x1 < x0 or y1 < y0:
        return 0.0, (0, 0)
    roi = gray[y0 : y1 + h, x0 : x1 + w]
    res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
    _, score, _, (lx, ly) = cv2.minMaxLoc(res)
    return float(score), (x0 + lx, y0 + ly)


def _load_anchor(path: Path, scale: float) -> np.ndarray:
    tmpl = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if tmpl is None:
        raise FileNotFoundError(path)
    if scale != 1.0:
        tmpl = cv2.resize(tmpl, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return tmpl


class FavoursDetector:
    def __init__(self, client_height: float = BASE_HEIGHT, anchor_dir: Path = ANCHOR_DIR,
                 other_heights: tuple[float, ...] = ()):
        self.sizes = []
        for height in (client_height, *other_heights):
            scale = height / BASE_HEIGHT
            reroll = _load_anchor(anchor_dir / "reroll_1440.png", scale)
            defer = _load_anchor(anchor_dir / "defer_1440.png", scale)
            small = cv2.resize(reroll, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
            self.sizes.append((scale, reroll, defer, small))
        self._use(0)
        self.last: FavoursLocation | None = None

    @classmethod
    def for_client(cls, width: int, height: int) -> FavoursDetector:
        wide = width * 9 / 16
        return cls(height, other_heights=(wide,) if wide < height * 0.99 else ())

    def _use(self, size: int) -> None:
        self.scale, self.reroll, self.defer, self.reroll_small = self.sizes[size]

    def _confirm(self, gray: np.ndarray, reroll_xy: tuple[int, int], score: float):
        s = self.scale
        ex = reroll_xy[0] + round(DEFER_OFFSET[0] * s)
        ey = reroll_xy[1] + round(DEFER_OFFSET[1] * s)
        t = PAIR_TOLERANCE
        defer_score, _ = _best(gray, self.defer, ex - t, ey - t, ex + t, ey + t)
        if defer_score < THRESHOLD:
            return None
        x, y = _refine(gray, self.reroll, reroll_xy) if s != 1.0 else reroll_xy
        return FavoursLocation(
            reroll_xy=reroll_xy,
            grid_x=x + GRID_OFFSET[0] * s,
            grid_y=y + GRID_OFFSET[1] * s,
            cell=CELL_1440 * s,
            score=min(score, defer_score),
        )

    def locate(self, frame: np.ndarray) -> FavoursLocation | None:
        gray = _to_gray(frame)
        top = gray[: int(gray.shape[0] * SEARCH_TOP_FRACTION)]
        small = cv2.resize(top, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
        for size in range(len(self.sizes)):
            self._use(size)
            found = self._search(gray, small)
            if found:
                return found
        self._use(0)
        return None

    def _search(self, gray: np.ndarray, small: np.ndarray) -> FavoursLocation | None:
        res = cv2.matchTemplate(small, self.reroll_small, cv2.TM_CCOEFF_NORMED)
        h, w = self.reroll_small.shape
        m = round(2 / COARSE) + 2
        for _ in range(5):
            _, coarse_score, _, (cx, cy) = cv2.minMaxLoc(res)
            if coarse_score < THRESHOLD - 0.15:
                break
            x, y = round(cx / COARSE), round(cy / COARSE)
            score, loc = _best(gray, self.reroll, x - m, y - m, x + m, y + m)
            if score >= THRESHOLD:
                found = self._confirm(gray, loc, score)
                if found:
                    self.last = found
                    return found
            res[max(0, cy - h) : cy + h, max(0, cx - w) : cx + w] = -1
        return None

    def check_local(self, frame: np.ndarray) -> FavoursLocation | None:
        if self.last is None:
            return None
        gray = _to_gray(frame)
        x, y = self.last.reroll_xy
        m = LOCAL_MARGIN
        score, loc = _best(gray, self.reroll, x - m, y - m, x + m, y + m)
        if score < THRESHOLD:
            return None
        found = self._confirm(gray, loc, score)
        if found:
            self.last = found
        return found

    def check(self, frame: np.ndarray) -> FavoursLocation | None:
        return self.check_local(frame) or self.locate(frame)
