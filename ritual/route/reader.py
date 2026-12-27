from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR

HEIGHT = 1440
ZOOMS = np.arange(0.7, 1.71, 0.07)
FINE = np.arange(-0.08, 0.081, 0.02)
MIN_REMNANT = 0.74
MIN_DETONATOR = 0.83
MIN_CHARGE = 0.74
MAX_ICONS = 40
SAME_MAP = 0.5
Point = tuple[float, float]


@dataclass
class MapView:
    image: np.ndarray
    walls: np.ndarray
    zoom: float
    remnants: list[Point] = field(default_factory=list)
    detonator: Point | None = None
    charges: list[Point] = field(default_factory=list)


@dataclass
class Shift:
    scale: float
    dx: float
    dy: float

    def apply(self, p: Point) -> Point:
        return p[0] * self.scale + self.dx, p[1] * self.scale + self.dy

    def undo(self, p: Point) -> Point:
        return (p[0] - self.dx) / self.scale, (p[1] - self.dy) / self.scale


def find_walls(image: np.ndarray, zoom: float = 1.0) -> np.ndarray:
    f = image.astype(np.float32)
    blue = f[..., 0]
    lilac = cv2.GaussianBlur(blue - (f[..., 1] + f[..., 2]) / 2, (0, 0), 0.7)
    ridge = lilac - cv2.morphologyEx(lilac, cv2.MORPH_OPEN, np.ones((9, 9)))
    line = np.zeros_like(ridge)
    for angle in np.radians(np.arange(0, 180, 15)):
        kernel = np.zeros((13, 13), np.float32)
        dx, dy = 6 * np.cos(angle), 6 * np.sin(angle)
        cv2.line(kernel, (round(6 - dx), round(6 - dy)), (round(6 + dx), round(6 + dy)), 1)
        np.maximum(line, cv2.filter2D(ridge, -1, kernel / kernel.sum()), out=line)
    mask = ((line > 9) & (ridge > 7) & (blue > 105) & (lilac > 6)).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    w, h, area = stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT], stats[:, cv2.CC_STAT_AREA]
    icon = (np.maximum(w, h) < 32 * zoom) & (area > 0.45 * w * h)
    keep = (np.maximum(w, h) >= 16) & (area > 25) & ~icon
    keep[0] = False
    return keep[labels].astype(np.uint8)


def hide_hud(mask: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    middle = w // 2
    for x0, y0, x1, y1 in (
        (0, 1385, w, h), (0, 1220, 700, h), (w - 680, 1220, w, h),
        (middle + 390, 1215, middle + 530, h), (0, 0, 490, 115), (w - 720, 0, w, 270), (w - 430, 270, w, 630),
    ):
        mask[max(0, y0):y1, max(0, x0):max(0, x1)] = 0
    return mask


def _peaks(image: np.ndarray, icon: np.ndarray, least: float) -> list[tuple[float, float, float]]:
    scores = cv2.matchTemplate(image, icon, cv2.TM_CCOEFF_NORMED)
    h, w = icon.shape[:2]
    found = []
    while len(found) < MAX_ICONS:
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score < least:
            break
        found.append((score, x + (w - 1) / 2, y + (h - 1) / 2))
        scores[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1
    return found


class MapReader:
    def __init__(self, folder: Path = ANCHOR_DIR):
        def load(name):
            data = np.fromfile(folder / f"map_{name}_1440.png", np.uint8)
            return cv2.imdecode(data, cv2.IMREAD_COLOR)

        self.remnant, self.detonator, self.charge = (load(n) for n in ("remnant", "detonator", "charge"))

    @staticmethod
    def _sized(icon: np.ndarray, zoom: float) -> np.ndarray:
        way = cv2.INTER_CUBIC if zoom > 1 else cv2.INTER_AREA
        return cv2.resize(icon, None, fx=zoom, fy=zoom, interpolation=way)

    def _rate(self, image: np.ndarray, icon: np.ndarray, zoom: float) -> tuple[float, float, tuple[int, int]]:
        icon = self._sized(icon, zoom)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(image, icon, cv2.TM_CCOEFF_NORMED))
        return score, zoom, (x + icon.shape[1] // 2, y + icon.shape[0] // 2)

    def zoom(self, image: np.ndarray) -> float:
        side = image.shape[1] // 6
        half = cv2.resize(image[:, side:-side], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        for icon, least in ((self.remnant, MIN_REMNANT), (self.detonator, MIN_DETONATOR)):
            small = cv2.resize(icon, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            _, zoom, (x, y) = max(self._rate(half, small, z) for z in ZOOMS)
            x, y = 2 * x + side, 2 * y
            patch = image[max(0, y - 40):y + 40, max(0, x - 40):x + 40]
            fine = [self._rate(patch, icon, z)[0] for z in FINE + zoom]
            if max(fine) >= least:
                return float(np.average(FINE + zoom, weights=np.clip(np.array(fine) - max(fine) + 0.05, 0, None)))
        return 1.0

    def read(self, frame: np.ndarray) -> MapView:
        h, w = frame.shape[:2]
        if h != HEIGHT:
            way = cv2.INTER_AREA if h > HEIGHT else cv2.INTER_CUBIC
            frame = cv2.resize(frame, (round(w * HEIGHT / h), HEIGHT), interpolation=way)
        zoom = self.zoom(frame)
        walls = hide_hud(find_walls(frame, zoom))
        view = MapView(frame, walls, zoom)
        view.remnants = [(x, y) for _, x, y in _peaks(frame, self._sized(self.remnant, zoom), MIN_REMNANT)]
        detonators = _peaks(frame, self._sized(self.detonator, zoom), MIN_DETONATOR)
        if detonators:
            _, x, y = detonators[0]
            view.detonator = x, y - 3 * zoom
        view.charges = [(x + zoom, y + 3 * zoom)
                        for _, x, y in _peaks(frame, self._sized(self.charge, zoom), MIN_CHARGE)]
        return view


def _offset(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    h, w = (cv2.getOptimalDFTSize(p + q) for p, q in zip(a.shape, b.shape))
    product = np.fft.irfft2(np.fft.rfft2(a, (h, w)) * np.conj(np.fft.rfft2(b, (h, w))), (h, w))
    y, x = np.unravel_index(product.argmax(), product.shape)
    score = float(product[y, x] / np.sqrt((b * b).sum()))
    return score, x - w if x > a.shape[1] else x, y - h if y > a.shape[0] else y


def _centre(walls: np.ndarray) -> np.ndarray:
    part = walls.copy()
    side = max(0, walls.shape[1] // 2 - 720)
    part[:, :side] = 0
    part[:, walls.shape[1] - side:] = 0
    return part


def align(base: MapView, new: MapView) -> Shift | None:
    mine, theirs = _centre(base.walls), _centre(new.walls)
    if not mine.any() or not theirs.any():
        return None

    def small(walls, scale):
        shrunk = cv2.resize(walls * 255, None, fx=scale / 4, fy=scale / 4, interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(shrunk.astype(np.float32), (0, 0), 1.2)

    target, best = small(mine, 1), (0.0, 1.0, 0, 0)
    for scale in base.zoom / new.zoom * np.arange(0.92, 1.081, 0.01):
        score, x, y = _offset(target, small(theirs, scale))
        best = max(best, (score, float(scale), 4 * x, 4 * y))
    ys, xs = np.nonzero(theirs)
    pick = slice(None, None, max(1, len(xs) // 6000))
    points = np.stack([xs[pick], ys[pick]], 1).astype(np.float32)
    middle = points.mean(0)
    far = cv2.distanceTransform(1 - base.walls, cv2.DIST_L2, 5)
    h, w = far.shape

    def close(scale, dx, dy):
        x, y = np.round(points * scale + (dx, dy)).astype(int).T
        inside = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        return float((far[y[inside], x[inside]] <= 2.5).mean()) if inside.mean() > 0.25 else 0.0

    _, scale, dx, dy = best
    at = np.array([scale, *(middle * scale + (dx, dy))])
    rated = 0.0
    for step in (np.array([0.004, 4, 4]), np.array([0.002, 2, 2]), np.array([0.001, 1, 1])):
        for _ in range(4):
            tries = [at + step * (a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)]
            scores = [close(t[0], *(t[1:] - middle * t[0])) for t in tries]
            top = int(np.argmax(scores))
            if scores[top] <= rated:
                break
            rated, at = scores[top], tries[top]
    if rated < SAME_MAP:
        return None
    dx, dy = at[1:] - middle * at[0]
    return Shift(float(at[0]), float(dx), float(dy))
