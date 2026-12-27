from __future__ import annotations

import cv2
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

from .reader import Point, hide_hud

TILT = 0.804
STEP = 2
CELL = 12
WALL_GAP = 3
HOLES = (1.5, 4, 8, 12, 17, 22)
TINY = 0.03
BATCH = 200
MOVES = (
    (1, 0, ()), (0, 1, ()), (1, 1, ((1, 0), (0, 1))), (1, -1, ((1, 0), (0, -1))),
    (2, 1, ((1, 0), (1, 1))), (1, 2, ((0, 1), (1, 1))),
    (2, -1, ((1, 0), (1, -1))), (1, -2, ((0, -1), (1, -1))),
)


def flat(points) -> np.ndarray:
    return np.asarray(points, float).reshape(-1, 2) / (1, TILT)


def unflat(points) -> list[list[float]]:
    return [[round(float(x), 1), round(float(y) * TILT, 1)] for x, y in points]


def visible(free: np.ndarray, sources: np.ndarray, targets: np.ndarray, reach: float) -> np.ndarray:
    h, w = free.shape
    seen = np.zeros((len(sources), len(targets)), bool)
    t = np.linspace(0, 1, int(reach / 1.5) + 2)[:, None]
    for j, target in enumerate(targets):
        near = np.nonzero(np.hypot(*(sources - target).T) <= reach)[0]
        if not len(near):
            continue
        line = target + (sources[near][:, None] - target) * t
        x = np.clip(np.round(line[..., 0]).astype(int), 0, w - 1)
        y = np.clip(np.round(line[..., 1]).astype(int), 0, h - 1)
        seen[near, j] = free[y, x].all(1)
    return seen


class Ground:
    def __init__(self, walls: np.ndarray, start: Point, zoom: float = 1.0):
        h, w = walls.shape
        tall = cv2.resize(walls, (w, round(h / TILT)), interpolation=cv2.INTER_NEAREST)
        tall = cv2.morphologyEx(tall, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        self.open = tall == 0
        screen = hide_hud(np.ones((h, w), np.uint8))
        screen[:2] = screen[:, :2] = screen[:, -2:] = 0
        screen = cv2.resize(screen, (w, tall.shape[0]), interpolation=cv2.INTER_NEAREST)
        gap = cv2.distanceTransform(self.open.astype(np.uint8), cv2.DIST_L2, 5)
        self.start = flat([start])[0]
        whole = (gap > 1.5) & (screen > 0)
        tries = [self._nearest(whole & ~self._outside(gap, hole * zoom), zoom) for hole in HOLES]
        areas = np.array([t.mean() for t in tries])
        self.leaks = bool(areas.max() < TINY)
        self.free = self._nearest(whole, zoom) if self.leaks else tries[np.argmax(areas >= 0.9 * areas.max())]
        self.zoom = zoom
        if not self.leaks:
            self._graph()

    @staticmethod
    def _outside(gap: np.ndarray, hole: float) -> np.ndarray:
        _, labels = cv2.connectedComponents((gap > hole).astype(np.uint8), connectivity=4)
        sides = np.unique(labels[:, (3, -4)])
        out = np.isin(labels, sides[sides > 0])
        return cv2.distanceTransform(1 - out.astype(np.uint8), cv2.DIST_L2, 5) <= hole

    def _nearest(self, free: np.ndarray, zoom: float) -> np.ndarray:
        _, labels, stats, _ = cv2.connectedComponentsWithStats(free.astype(np.uint8), connectivity=4)
        big = stats[:, cv2.CC_STAT_AREA] > 4000 * zoom ** 2
        big[0] = False
        ys, xs = np.nonzero(big[labels])
        if not len(xs):
            return np.zeros_like(free)
        i = np.argmin((xs - self.start[0]) ** 2 + (ys - self.start[1]) ** 2)
        return labels == labels[ys[i], xs[i]]

    def _graph(self) -> None:
        grid = self.free[::STEP, ::STEP]
        number = np.where(grid, np.cumsum(grid).reshape(grid.shape) - 1, -1)
        ys, xs = np.nonzero(grid)
        h, w = grid.shape
        rows, cols, lengths = [], [], []
        for dx, dy, through in MOVES:
            nx, ny = xs + dx, ys + dy
            ok = (nx < w) & (ny >= 0) & (ny < h)
            x, y, nx, ny = xs[ok], ys[ok], nx[ok], ny[ok]
            ok = grid[ny, nx]
            for vx, vy in through:
                ok &= grid[y + vy, x + vx]
            rows.append(number[y, x][ok])
            cols.append(number[ny, nx][ok])
            lengths.append(np.full(ok.sum(), np.hypot(dx, dy) * STEP))
        size = len(xs)
        pairs = np.concatenate(rows), np.concatenate(cols)
        self.graph = coo_matrix((np.concatenate(lengths), pairs), (size, size)).tocsr()
        self.points = np.stack([xs, ys], 1) * STEP

    def __bool__(self) -> bool:
        return bool(self.free.any())

    def near(self, p) -> int:
        return int(((self.points - np.asarray(p)) ** 2).sum(1).argmin())

    def path(self, a, b) -> tuple[np.ndarray, float]:
        i, j = self.near(a), self.near(b)
        far, before = dijkstra(self.graph, directed=False, indices=i, return_predecessors=True)
        if not np.isfinite(far[j]):
            return np.array([a, b], float), float("inf")
        line = [j]
        while line[-1] != i:
            line.append(int(before[line[-1]]))
        return self.points[line[::-1]].astype(float), float(far[j])

    def spots(self, start, wire: float) -> tuple[np.ndarray, np.ndarray]:
        cell = max(1, round(CELL * wire / 128 / STEP))
        gap = cv2.distanceTransform(self.free.astype(np.uint8), cv2.DIST_L2, 5)
        x, y = self.points.T
        chosen = (x // STEP % cell == 0) & (y // STEP % cell == 0) & (gap[y, x] >= WALL_GAP * self.zoom)
        nodes = np.concatenate([[self.near(start)], np.nonzero(chosen)[0]])
        far = np.concatenate([
            dijkstra(self.graph, directed=False, indices=nodes[i:i + BATCH], limit=wire)[:, nodes].astype(np.float32)
            for i in range(0, len(nodes), BATCH)
        ])
        np.fill_diagonal(far, np.inf)
        return self.points[nodes].astype(float), far
