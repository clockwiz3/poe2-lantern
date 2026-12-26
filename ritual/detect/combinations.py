from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR
from .anchor import BASE_HEIGHT, COARSE, _best, _load_anchor, _to_gray

TOP_XY = (560, 128)
BOTTOM_OFFSET = (-440, 794)
LIST_RECT = (66, 196, 726, 918)
TAG = (728, 786, 15)
ARROW_X = 692
THRESHOLD = 0.85
STILL_OPEN = 0.7
LOCAL_MARGIN = 6
SEARCH_WIDTH = 0.6

HALF = 0.5
RUNE = 18
RING = 4
FIRST_X = 8
PITCH = 27
MAX_RUNES = 10
SCAN_COLUMNS = 3
ROW_GAP = 28
ROW_TOP = -9
ROW_BOTTOMS = (96, 51)
LONG_PITCH = 45
MIN_SCORE = 0.62
MIN_LEAD = 0.08
MIN_FRAME = 0.59
FLAT = 6.0


@dataclass(frozen=True)
class ListLocation:
    x: int
    y: int
    scale: float
    score: float

    def _to_frame(self, x: float, y: float) -> tuple[int, int]:
        return (round(self.x + (x - TOP_XY[0]) * self.scale),
                round(self.y + (y - TOP_XY[1]) * self.scale))

    def list_rect(self) -> tuple[int, int, int, int]:
        return (*self._to_frame(*LIST_RECT[:2]), *self._to_frame(*LIST_RECT[2:]))

    def row_rect(self, top: float, bottom: float) -> tuple[int, int, int, int]:
        x0, y0, x1, y1 = LIST_RECT
        return (*self._to_frame(x0, max(y0, y0 + top)), *self._to_frame(x1, min(y1, y0 + bottom)))

    def tag(self, y: float, arrow: bool = False) -> tuple[int, int, int, int]:
        x0, x1, half = TAG
        y += LIST_RECT[1]
        return (*self._to_frame(ARROW_X if arrow else x0, y - half), *self._to_frame(x1, y + half))


class CombinationsDetector:
    def __init__(self, client_height: float = BASE_HEIGHT, anchor_dir: Path = ANCHOR_DIR,
                 other_heights: tuple[float, ...] = ()):
        self.sizes = []
        for height in (client_height, *other_heights):
            scale = height / BASE_HEIGHT
            top = _load_anchor(anchor_dir / "combinations_top_1440.png", scale)
            bottom = _load_anchor(anchor_dir / "combinations_bottom_1440.png", scale)
            small = cv2.resize(top, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
            self.sizes.append((scale, top, bottom, small))
        self.size = 0
        scale = self.sizes[0][0]
        self.near = (round(TOP_XY[0] * scale), round(TOP_XY[1] * scale))

    @classmethod
    def for_client(cls, width: int, height: int) -> CombinationsDetector:
        wide = width * 9 / 16
        return cls(height, other_heights=(wide,) if wide < height * 0.99 else ())

    @property
    def scale(self) -> float:
        return self.sizes[self.size][0]

    def region(self) -> tuple[int, int, int, int]:
        k, (x, y) = self.scale, self.near
        m = LOCAL_MARGIN + 2
        left = x + round((LIST_RECT[0] - TOP_XY[0]) * k) - m
        return max(0, left), max(0, y - m), x + round(200 * k) + m, y + round(850 * k) + m

    def _check(self, gray: np.ndarray, size: int, xy: tuple[int, int]) -> ListLocation | None:
        scale, top, bottom, _ = self.sizes[size]
        x, y = xy
        m = LOCAL_MARGIN
        score, (x, y) = _best(gray, top, x - m, y - m, x + m, y + m)
        if score < THRESHOLD:
            return None
        bx, by = x + round(BOTTOM_OFFSET[0] * scale), y + round(BOTTOM_OFFSET[1] * scale)
        other, _ = _best(gray, bottom, bx - 3, by - 3, bx + 3, by + 3)
        if other < THRESHOLD:
            return None
        self.size, self.near = size, (x, y)
        return ListLocation(x, y, scale, min(score, other))

    def check_local(self, frame: np.ndarray) -> ListLocation | None:
        x0, y0, x1, y1 = self.region()
        gray = _to_gray(frame[y0:y1, x0:x1])
        near = self.near
        self.near = (near[0] - x0, near[1] - y0)
        found = self._check(gray, self.size, self.near)
        if found is None:
            self.near = near
            return None
        self.near = (found.x + x0, found.y + y0)
        return ListLocation(*self.near, found.scale, found.score)

    def half_covered(self, frame: np.ndarray, threshold: float = THRESHOLD) -> ListLocation | None:
        x0, y0, x1, y1 = self.region()
        gray = _to_gray(frame[y0:y1, x0:x1])
        scale, top, bottom, _ = self.sizes[self.size]
        x, y = self.near[0] - x0, self.near[1] - y0
        bx, by = round(BOTTOM_OFFSET[0] * scale), round(BOTTOM_OFFSET[1] * scale)
        m = LOCAL_MARGIN
        score, (x, y) = max(
            _best(gray, top, x - m, y - m, x + m, y + m),
            _best(gray, bottom, x + bx - m, y + by - m, x + bx + m, y + by + m),
        )
        if score < threshold:
            return None
        if y > by // 2:
            x, y = x - bx, y - by
        return ListLocation(x + x0, y + y0, scale, score)

    def locate(self, frame: np.ndarray) -> ListLocation | None:
        gray = _to_gray(frame[:, : int(frame.shape[1] * SEARCH_WIDTH)])
        small = cv2.resize(gray[: gray.shape[0] // 2], None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
        for size, (_, _, _, tmpl) in enumerate(self.sizes):
            if tmpl.shape[0] > small.shape[0] or tmpl.shape[1] > small.shape[1]:
                continue
            _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(small, tmpl, cv2.TM_CCOEFF_NORMED))
            if score < THRESHOLD - 0.15:
                continue
            found = self._check(gray, size, (round(x / COARSE), round(y / COARSE)))
            if found:
                return found
        return None


@dataclass(frozen=True)
class RuneRow:
    y: float
    runes: tuple[str | None, ...]
    top: float = 0.0
    bottom: float = 0.0

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2


def _normalised(x: np.ndarray) -> np.ndarray:
    x = x.reshape(len(x), -1, 3).astype(np.float32)
    x = (x - x.mean(1, keepdims=True)).reshape(len(x), -1)
    norm = np.sqrt((x * x).sum(1, keepdims=True))
    flat = norm < FLAT * np.sqrt(x.shape[1])
    return np.where(flat, 0.0, x / np.maximum(norm, 1e-6))


class RuneReader:
    def __init__(self, rune_dir: Path = ANCHOR_DIR / "runes"):
        self.names: list[str] = []
        images = []
        for path in sorted(rune_dir.glob("*.png")):
            image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            self.names.append(path.stem.replace("_", " ").title())
            images.append(cv2.resize(image, (RUNE, RUNE), interpolation=cv2.INTER_AREA))
        if not images:
            raise FileNotFoundError(rune_dir)
        self.library = _normalised(np.stack(images))
        size = RUNE + 2 * RING
        self.ring = np.ones((size, size), bool)
        self.ring[RING:-RING, RING:-RING] = False
        frames = [cv2.imread(str(p)) for p in sorted(rune_dir.parent.glob("rune_frame_*_1440.png"))]
        frames = [cv2.resize(f, (size, size), interpolation=cv2.INTER_AREA) for f in frames]
        self.frames = _normalised(np.stack(frames)[:, self.ring])

    @staticmethod
    def view(frame: np.ndarray, loc: ListLocation) -> np.ndarray:
        x0, y0, x1, y1 = loc.list_rect()
        size = (round((LIST_RECT[2] - LIST_RECT[0]) * HALF), round((LIST_RECT[3] - LIST_RECT[1]) * HALF))
        return cv2.resize(frame[y0:y1, x0:x1], size, interpolation=cv2.INTER_AREA)

    def _score(self, crops: np.ndarray) -> np.ndarray:
        return _normalised(crops) @ self.library.T

    def _row_tops(self, view: np.ndarray) -> list[int]:
        best = np.zeros(view.shape[0] - RUNE + 1, np.float32)
        for col in range(SCAN_COLUMNS):
            x = FIRST_X + col * PITCH
            strip = view[:, x : x + RUNE]
            crops = np.lib.stride_tricks.sliding_window_view(strip, RUNE, axis=0).transpose(0, 3, 1, 2)
            best = np.maximum(best, self._score(crops).max(1))
        tops = []
        while best.max() >= MIN_SCORE:
            y = int(best.argmax())
            tops.append(y)
            best[max(0, y - ROW_GAP) : y + ROW_GAP] = 0
        return sorted(tops)

    def _frame_score(self, view: np.ndarray, x: int, y: int) -> float:
        x, y = x - RING, y - RING
        size = RUNE + 2 * RING
        crops = [view[b : b + size, a : a + size] for b in (y - 1, y, y + 1) for a in (x - 1, x, x + 1)
                 if a >= 0 and b >= 0]
        crops = [c for c in crops if c.shape == (size, size, 3)]
        if not crops:
            return 0.0
        return float((_normalised(np.stack(crops)[:, self.ring]) @ self.frames.T).max())

    def read(self, view: np.ndarray) -> list[RuneRow]:
        tops = self._row_tops(view)
        gaps = np.diff(tops)
        tall = bool(len(gaps) and gaps.min() > LONG_PITCH)
        rows = []
        if not tops:
            return rows
        xs = [FIRST_X + c * PITCH for c in range(MAX_RUNES)]
        last = view.shape[0] - RUNE
        shifts = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        crops = [view[b : b + RUNE, x + dx : x + dx + RUNE]
                 for y in tops for dy, dx in shifts for b in (min(max(y + dy, 0), last),) for x in xs]
        found = self._score(np.stack(crops)).reshape(len(tops), len(shifts), len(xs), -1).max(1)
        for y, scores in zip(tops, found):
            runes: list[str | None] = []
            for x, score in zip(xs, scores):
                first, second = np.argsort(score)[::-1][:2]
                if score[first] >= MIN_SCORE and score[first] - score[second] >= MIN_LEAD:
                    runes.append(self.names[first])
                elif self._frame_score(view, x, y) >= MIN_FRAME:
                    runes.append(None)
                else:
                    break
            at = y / HALF
            rows.append(RuneRow(at, tuple(runes), at + ROW_TOP, at + ROW_BOTTOMS[0 if tall else 1]))
        return rows
