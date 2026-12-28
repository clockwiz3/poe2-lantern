from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR, RUMOUR_DIR
from .anchor import BASE_HEIGHT, _best, _load_anchor, _to_gray

LEFT_XY = (8, 14)
RIGHT_XY = (460, 14)
PANEL = (522, 509)
LINES = (213, 266, 320)
LINE_HALF = 23
LINE_X = (60, 462)
TAG_LINES = (216, 269, 328)
TAG = (436, 480, 16)
WIDE_TAG_X = 380
TEXT_MARGIN = 8
THRESHOLD = 0.85
PAIR_TOLERANCE = 3
FOLLOW = 60
TRIES = 4
COARSE_HEIGHT = 360
COARSE_THRESHOLD = 0.7

MAP_ENDS = ((-176, 14), (128, 14))
MAP_THRESHOLD = 0.8
MAP_TOLERANCE = 8
PAPER = 90

LANGUAGES = ("en", "ru")
CHAR_W, LINE_H = 6, 16
MIN_WIDTH = 30
MIN_SCORE = 0.25
MIN_LEAD = 0.08


@dataclass(frozen=True)
class PanelLocation:
    x: int
    y: int
    scale: float
    score: float

    def tag(self, line: int, text_end: float | None = None) -> tuple[int, int, int, int]:
        x0, x1, half = TAG
        if text_end is not None:
            width = x1 - WIDE_TAG_X
            x0 = max(WIDE_TAG_X, round(text_end) + TEXT_MARGIN)
            x1 = x0 + width
        k, y = self.scale, TAG_LINES[line]
        return (round(self.x + x0 * k), round(self.y + (y - half) * k),
                round(self.x + x1 * k), round(self.y + (y + half) * k))


class WorldMapDetector:
    def __init__(self, width: int, height: int, anchor_dir: Path = ANCHOR_DIR):
        self.marks = []
        for scale in {height / BASE_HEIGHT, min(height, width * 9 / 16) / BASE_HEIGHT}:
            for side, (x, y) in zip(("left", "right"), MAP_ENDS):
                self.marks.append((_load_anchor(anchor_dir / f"world_{side}_1440.png", scale),
                                   round(width / 2 + x * scale), round(y * scale)))

    def is_open(self, frame: np.ndarray) -> bool:
        t = MAP_TOLERANCE
        for mark, x, y in self.marks:
            h, w = mark.shape
            top, left = max(0, y - t), max(0, x - t)
            near = _to_gray(frame[top : y + h + t, left : x + w + t])
            if _best(near, mark, 0, 0, 2 * t, 2 * t)[0] >= MAP_THRESHOLD:
                return True
        return False


class RumoursDetector:
    def __init__(self, client_height: float = BASE_HEIGHT, anchor_dir: Path = ANCHOR_DIR,
                 other_heights: tuple[float, ...] = ()):
        self.sizes = []
        for height in (client_height, *other_heights):
            scale = height / BASE_HEIGHT
            left = _load_anchor(anchor_dir / "rumours_left_1440.png", scale)
            right = _load_anchor(anchor_dir / "rumours_right_1440.png", scale)
            coarse = min(1.0, COARSE_HEIGHT / height)
            small = cv2.resize(left, None, fx=coarse, fy=coarse, interpolation=cv2.INTER_AREA)
            self.sizes.append((scale, left, right, small, coarse))
        self.last: PanelLocation | None = None

    @classmethod
    def for_client(cls, width: int, height: int) -> RumoursDetector:
        wide = width * 9 / 16
        return cls(height, other_heights=(wide,) if wide < height * 0.99 else ())

    def region(self) -> tuple[int, int, int, int] | None:
        if self.last is None:
            return None
        x, y, k = self.last.x, self.last.y, self.last.scale
        return (max(0, x - FOLLOW), max(0, y - FOLLOW),
                x + round(PANEL[0] * k) + FOLLOW, y + round(PANEL[1] * k) + FOLLOW)

    def locate(self, frame: np.ndarray) -> PanelLocation | None:
        found = self._search(_to_gray(frame), self.sizes)
        self.last = found or self.last
        return found

    def check_local(self, frame: np.ndarray) -> PanelLocation | None:
        if self.last is None:
            return None
        x0, y0, x1, y1 = self.region()
        sizes = [s for s in self.sizes if s[0] == self.last.scale]
        found = self._search(_to_gray(frame[y0:y1, x0:x1]), sizes)
        if found is None:
            return None
        self.last = PanelLocation(found.x + x0, found.y + y0, found.scale, found.score)
        return self.last

    def _search(self, gray: np.ndarray, sizes: list) -> PanelLocation | None:
        for scale, left, right, tmpl, k in sizes:
            small = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            h, w = tmpl.shape
            if h > small.shape[0] or w > small.shape[1]:
                continue
            res = cv2.matchTemplate(small, tmpl, cv2.TM_CCOEFF_NORMED)
            for _ in range(TRIES):
                _, score, _, (cx, cy) = cv2.minMaxLoc(res)
                if score < COARSE_THRESHOLD:
                    break
                found = self._confirm(gray, scale, left, right, round(cx / k), round(cy / k), round(1 / k) + 1)
                if found:
                    return found
                res[max(0, cy - h // 2) : cy + h // 2, max(0, cx - w // 2) : cx + w // 2] = -1
        return None

    @staticmethod
    def _confirm(gray, scale, left, right, x, y, margin) -> PanelLocation | None:
        score, (x, y) = _best(gray, left, x - margin, y - margin, x + margin, y + margin)
        if score < THRESHOLD:
            return None
        rx, t = x + round((RIGHT_XY[0] - LEFT_XY[0]) * scale), PAIR_TOLERANCE
        other, _ = _best(gray, right, rx - t, y - t, rx + t, y + t)
        if other < THRESHOLD:
            return None
        loc = PanelLocation(x - round(LEFT_XY[0] * scale), y - round(LEFT_XY[1] * scale), scale, min(score, other))
        paper = panel_lines(gray, loc)
        return loc if paper is not None and np.median(paper) > PAPER else None


def panel_lines(gray: np.ndarray, loc: PanelLocation) -> np.ndarray | None:
    k = loc.scale
    top, bottom = LINES[0] - LINE_HALF, LINES[-1] + LINE_HALF
    x0, x1 = (round(loc.x + v * k) for v in LINE_X)
    y0, y1 = (round(loc.y + v * k) for v in (top, bottom))
    if x0 < 0 or y0 < 0 or x1 > gray.shape[1] or y1 > gray.shape[0]:
        return None
    return cv2.resize(gray[y0:y1, x0:x1], (LINE_X[1] - LINE_X[0], bottom - top),
                      interpolation=cv2.INTER_AREA if k >= 1 else cv2.INTER_CUBIC)


def text_end(lines: np.ndarray, line: int) -> float:
    top = LINES[line] - LINES[0]
    columns = np.where((ink(lines[top : top + 2 * LINE_HALF]) > 0.5).any(0))[0]
    return LINE_X[0] + (float(columns[-1]) if len(columns) else 0.0)


@dataclass(frozen=True)
class Shape:
    image: np.ndarray
    widths: np.ndarray
    aspect: float
    word_gap: float
    letter_gap: float


def ink(gray: np.ndarray) -> np.ndarray:
    paper = np.percentile(gray, 75)
    mask = np.clip((paper * 0.62 - gray) / (paper * 0.3), 0, 1).astype(np.float32)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0.3).astype(np.uint8))
    for i in range(1, count):
        _, y, w, h, _ = stats[i]
        on_edge = y == 0 or y + h == gray.shape[0]
        if h <= 5 and w > 14 or on_edge and h < 12:
            mask[labels == i] = 0
    return mask


def body(mask: np.ndarray) -> np.ndarray | None:
    count, _, stats, _ = cv2.connectedComponentsWithStats((mask > 0.5).astype(np.uint8))
    parts = sorted((tuple(s[:4]) for s in stats[1:] if s[4] >= 4), key=lambda s: s[0] + s[2])
    tall = [y + h for _, y, _, h in parts if h > 9]
    if not tall:
        return None
    base = np.median(tall)

    def is_dot(part):
        x, y, w, h = part
        above = any(o is not part and o[0] <= x + w / 2 <= o[0] + o[2] for o in parts)
        return w < 9 and h < 9 and y + h > base - 6 and not above

    while parts and is_dot(parts[-1]):
        parts.pop()
    if not parts:
        return None
    x0, y0 = min(p[0] for p in parts), min(p[1] for p in parts)
    x1, y1 = max(p[0] + p[2] for p in parts), max(p[1] + p[3] for p in parts)
    return mask[y0:y1, x0:x1]


def words_of(text: str) -> list[int]:
    return [len(w) for w in text.rstrip(".").split()]


def difference(a: str, b: str) -> float:
    one, two = (t.rstrip(".").split() for t in (a, b))
    if len(one) != len(two):
        return 1.0
    shared = sum(len(x) for x, y in zip(one, two) if x == y)
    return 1 - shared / max(sum(map(len, one)), sum(map(len, two)))


def pick(ranked: list[tuple[float, str]]) -> str | None:
    (first, text), (second, other) = ranked[:2]
    return text if first >= MIN_SCORE and first - second >= MIN_LEAD * difference(text, other) else None


def shape(mask: np.ndarray, words: list[int]) -> Shape | None:
    columns = np.where((mask > 0.5).any(0))[0]
    gaps = np.diff(columns)
    n = len(words) - 1
    if len(gaps) <= n:
        return None
    order = np.argsort(-gaps)
    split = np.sort(order[:n])
    if n and gaps[split].min() < 4:
        return None
    edges = [0]
    for i in split:
        edges += [columns[i] + 1, columns[i + 1]]
    edges.append(mask.shape[1])
    parts = []
    for a, b, letters in zip(edges[::2], edges[1::2], words):
        part = cv2.resize(mask[:, a:b], (letters * CHAR_W, LINE_H), interpolation=cv2.INTER_AREA)
        part = cv2.GaussianBlur(part, (0, 0), 1.15)
        part = part - part.mean()
        parts.append(part.ravel() / (np.linalg.norm(part) + 1e-6) * np.sqrt(letters))
    widths = np.diff(edges)[::2].astype(np.float32)
    total = widths.sum()
    return Shape(np.concatenate(parts) / np.sqrt(sum(words)), widths / total, total / mask.shape[0],
                 float(gaps[split].min()) if n else 0.0, float(gaps[order[n]]))


@dataclass
class Rumour:
    en: str
    ru: str
    island: str
    tier: str
    boss: dict[str, str] | None = None
    name_only: bool = False


@dataclass
class Samples:
    words: list[int]
    images: np.ndarray
    widths: np.ndarray
    aspects: np.ndarray

    def score(self, mask: np.ndarray) -> float:
        return self.score_shape(shape(mask, self.words))

    def score_shape(self, seen: Shape | None) -> float:
        if seen is None:
            return -1.0
        if len(self.words) > 1:
            doubt = np.clip(1.5 - seen.word_gap / max(seen.letter_gap, 1), 0, 1)
        else:
            doubt = np.clip((seen.letter_gap - 6) / 6, 0, 1)
        scores = (self.images @ seen.image - np.abs(self.widths - seen.widths).sum(1)
                  - 0.3 * np.abs(np.log(seen.aspect / self.aspects)))
        best = np.sort(scores)[len(scores) // 2 :]
        return float(best.mean() - 0.5 * doubt)


@cache
def load_rumours() -> list[Rumour]:
    raw = json.loads((RUMOUR_DIR / "rumours.json").read_text(encoding="utf-8"))
    return [Rumour(r["en"], r["ru"], r["island"], r["tier"], r.get("boss"), r.get("name_only", False))
            for r in raw["rumours"]]


def load_samples(path: Path = RUMOUR_DIR / "shapes.npz") -> dict[tuple[str, str], Samples]:
    out = {}
    with np.load(path) as data:
        for language in LANGUAGES:
            for i, rumour in enumerate(load_rumours()):
                key = f"{language}{i}"
                images = data[f"{key}_images"].astype(np.float32)
                images /= np.linalg.norm(images, axis=1, keepdims=True)
                text = getattr(rumour, language)
                out[language, text] = Samples(words_of(text), images, data[f"{key}_widths"], data[f"{key}_aspects"])
    return out


class RumourReader:
    def __init__(self):
        self.samples = load_samples()
        self.by_text = {(la, getattr(r, la)): r for r in load_rumours() for la in LANGUAGES}

    def read(self, lines: np.ndarray) -> list[Rumour | None | str]:
        masks = []
        for y in LINES:
            top = y - LINES[0]
            mask = body(ink(lines[top : top + 2 * LINE_HALF]))
            masks.append(mask if mask is not None and mask.shape[1] >= MIN_WIDTH else None)
        written = [m for m in masks if m is not None]
        if not written:
            return ["", "", ""]
        ranked = {la: [self._rank(m, la) for m in written] for la in LANGUAGES}
        language = max(LANGUAGES, key=lambda la: sum(r[0][0] for r in ranked[la]))
        found = iter(ranked[language])
        return ["" if m is None else self._sure(next(found), language) for m in masks]

    def _rank(self, mask: np.ndarray, language: str) -> list[tuple[float, str]]:
        shapes = {}
        ranked = []
        for (la, text), sample in self.samples.items():
            if la != language:
                continue
            words = tuple(sample.words)
            if words not in shapes:
                shapes[words] = shape(mask, sample.words)
            ranked.append((sample.score_shape(shapes[words]), text))
        return sorted(ranked, reverse=True)

    def _sure(self, ranked: list[tuple[float, str]], language: str) -> Rumour | None:
        return self.by_text.get((language, pick(ranked)))
