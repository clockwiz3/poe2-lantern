from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np

from .anchor import ANCHOR_DIR, CELL_1440, FavoursLocation
from .library import ICON_DIR, IconEntry, load_manifest

S = 16
EMPTY_DIFF = 8.0
MIN_SCORE = 0.75
MIN_MARGIN = 0.03
BADGE_BOX = (41, 40, 72, 72)
GREY = np.array([0.114, 0.587, 0.299], np.float32)
SURE_SCORE = 0.9
GREYED_CHROMA = 0.8
COLOURLESS = 14.0
SOCKET_RADIUS = 0.45
SOCKET_MIN_SCORE = 0.85
LOOK = 32
LOOK_MATCH = 0.7
LOOK_VISIBLE = 0.45
BADGE_SCORE = 0.38
NUDGE = 0.02
NUDGED_MIN_SCORE = 0.85
WORTH_NUDGING = 0.6
STRIPED = 0.65
LONE_SCORE = 0.68
LONE_MARGIN = 0.15
CORNER_SCORE = 0.7
NUDGES = tuple((dx * NUDGE, dy * NUDGE) for dx in (0, -1, 1) for dy in (0, -1, 1) if dx or dy)


@dataclass(frozen=True)
class Detection:
    col: int
    row: int
    w: int
    h: int
    entry: IconEntry | None
    score: float

    @property
    def name(self) -> str:
        return self.entry.names[0] if self.entry else "?"


OWN_ART = {"Rise of the Phoenix": "rise_of_the_phoenix.png"}


def fill_footprint(img: np.ndarray, w: int, h: int) -> np.ndarray:
    ih, iw = img.shape[:2]
    if img.shape[2] != 4 or abs(iw * h - ih * w) <= 0.05 * ih * w:
        return img
    cell = max(iw / w, ih / h)
    pw, ph = round(cell * w) - iw, round(cell * h) - ih
    return cv2.copyMakeBorder(img, ph // 2, ph - ph // 2, pw // 2, pw - pw // 2,
                              cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))


class _FootprintGroup:
    def __init__(self, w: int, h: int, entries: list[IconEntry], images: list[np.ndarray]):
        self.w, self.h, self.entries = w, h, entries
        size = (w * S, h * S)
        pix, masks = [], []
        for img in images:
            small = cv2.resize(img, size, interpolation=cv2.INTER_AREA).astype(np.float32)
            alpha = small[:, :, 3] / 255.0 if small.shape[2] == 4 else np.ones(small.shape[:2], np.float32)
            m = (alpha > 0.6).astype(np.float32)
            if w == 1 and h == 1:
                m[: S * 5 // 16, : S * 5 // 16] = 0
                m[S * 10 // 16 :, S * 10 // 16 :] = 0
            pix.append(small[:, :, :3] * m[:, :, None])
            masks.append(m.reshape(-1))
        art = np.stack(pix)
        self.M = np.stack(masks)
        self.colour = art.reshape(len(art), -1)
        self.grey = (art @ GREY).reshape(len(art), -1)
        self.chroma = (art.max(3) - art.min(3)).reshape(len(art), -1).sum(1) / self.M.sum(1)
        self.layouts = [self._layout(None)]
        self.layouts += [self._layout(centres) for centres in socket_layouts(w, h)]

    def _layout(self, centres):
        keep = np.ones((self.h * S, self.w * S), np.float32)
        yy, xx = np.mgrid[: self.h * S, : self.w * S]
        for cx, cy in centres or ():
            keep[(xx + 0.5 - cx * S) ** 2 + (yy + 0.5 - cy * S) ** 2 <= (SOCKET_RADIUS * S) ** 2] = 0
        k = keep.reshape(-1)
        n = np.maximum(self.M @ k, 1.0)
        out = {"keep": k}
        for name, y, count in (("colour", self.colour, 3 * n), ("grey", self.grey, n)):
            kk = np.repeat(k, 3) if name == "colour" else k
            sy = y @ kk
            out[name] = (count, sy, (y * y) @ kk - sy**2 / count)
        return out

    def _correlate(self, kind: str, layout: dict, x: np.ndarray) -> np.ndarray:
        n, sy, var_y = layout[kind]
        x = x * layout["keep"][:, None]
        sx = self.M @ x.sum(1)
        var_x = self.M @ (x * x).sum(1) - sx**2 / n
        cov = getattr(self, kind) @ x.reshape(-1) - sx * sy / n
        flat = (var_x < n * 16.0) | (var_y < n * 1.0)
        corr = np.where(flat, 0.0, cov / np.sqrt(np.maximum(var_x * var_y, 1e-6)))
        return np.clip(corr, -1.0, 1.0)

    def _best(self, corr: np.ndarray) -> tuple[int, float, float]:
        i = int(np.argmax(corr))
        lead = 1.0
        for j in np.argsort(corr)[::-1][1:6]:
            if self.entries[j].names != self.entries[i].names:
                lead = float(corr[i] - corr[j])
                break
        return i, float(corr[i]), lead

    def score(self, crop: np.ndarray, layout: int = 0, grey: bool = True) -> tuple[int, float, float]:
        x = crop.reshape(-1, 3).astype(np.float32)
        lay = self.layouts[layout]
        best = self._best(self._correlate("colour", lay, x))
        if not grey:
            return best
        as_grey = self._best(self._correlate("grey", lay, (x @ GREY)[:, None]))
        i = as_grey[0]
        chroma = float(self.M[i] @ (x.max(1) - x.min(1)) / self.M[i].sum())
        greyed = chroma < GREYED_CHROMA * self.chroma[i] or self.chroma[i] < COLOURLESS
        return as_grey if greyed and as_grey[1] > best[1] else best


def socket_layouts(w: int, h: int) -> list[tuple[tuple[float, float], ...]]:
    cx, cy = w / 2, h / 2
    if w == 1 and h > 2:
        return [((cx, cy),), ((cx, cy - 0.5), (cx, cy + 0.5))]
    if w < 2 or h < 2:
        return []
    return [((cx, cy),), ((cx, cy - 0.5), (cx, cy + 0.5)), ((cx - 0.5, cy), (cx + 0.5, cy))]


class ItemRecognizer:
    def __init__(self, icon_dir: Path = ICON_DIR, anchor_dir: Path = ANCHOR_DIR):
        entries = load_manifest(icon_dir)
        groups: dict[tuple[int, int], tuple[list, list]] = {}
        for e in entries:
            own = OWN_ART.get(e.names[0])
            path = anchor_dir / "art" / own if own else icon_dir / e.file
            img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            if img is None:
                continue
            if img.ndim == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
            es, ims = groups.setdefault((e.w, e.h), ([], []))
            es.append(e)
            ims.append(fill_footprint(img, e.w, e.h))
        self.groups = {k: _FootprintGroup(k[0], k[1], es, ims) for k, (es, ims) in groups.items()}
        self.empty_1440 = cv2.imread(str(anchor_dir / "empty_cell_1440.png"))
        self._empty_cache: dict[int, np.ndarray] = {}
        self.badge_1440 = cv2.imread(str(anchor_dir / "badge_1440.png"), cv2.IMREAD_GRAYSCALE)
        self._badge_cache: dict[int, np.ndarray] = {}
        self.corners_1440 = [cv2.imread(str(anchor_dir / f"corner_{name}_1440.png")) for name in ("first", "last")]
        self._corner_cache: dict[int, list[np.ndarray]] = {}

    def _empty(self, cell: float) -> np.ndarray:
        size = round(cell)
        if size not in self._empty_cache:
            img = self.empty_1440
            if size != img.shape[0]:
                img = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
            self._empty_cache[size] = img.astype(np.float32)
        return self._empty_cache[size]

    def occupancy(self, frame: np.ndarray, loc: FavoursLocation) -> np.ndarray:
        empty = self._empty(loc.cell)
        size = empty.shape[0]
        b = max(2, round(size * 0.05))
        occ = np.zeros((loc.rows, loc.cols), bool)
        for r in range(loc.rows):
            for c in range(loc.cols):
                x0, y0, _, _ = loc.cell_rect(c, r)
                cell = frame[y0 + b : y0 + size - b, x0 + b : x0 + size - b].astype(np.float32)
                ref = empty[b : size - b, b : size - b]
                occ[r, c] = cell.shape == ref.shape and np.abs(cell - ref).mean() > EMPTY_DIFF
        return occ

    def _corners(self, frame: np.ndarray, loc: FavoursLocation, occ: np.ndarray):
        k = loc.cell / CELL_1440
        size = round(loc.cell)
        if size not in self._corner_cache:
            self._corner_cache[size] = [
                t if size == round(CELL_1440)
                else cv2.resize(t, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
                for t in self.corners_1440
            ]
        first, last = self._corner_cache[size]
        s, m = first.shape[0], max(2, round(3 * k))

        def marked(tmpl: np.ndarray, x: int, y: int) -> bool:
            win = frame[max(0, y - m) : y + s + m, max(0, x - m) : x + s + m]
            if win.shape[0] < s or win.shape[1] < s:
                return False
            return cv2.matchTemplate(win, tmpl, cv2.TM_CCOEFF_NORMED).max() > CORNER_SCORE

        firsts, lasts = set(), set()
        for r, c in zip(*np.nonzero(occ)):
            x0, y0, x1, y1 = loc.cell_rect(int(c), int(r))
            if marked(first, x0, y0):
                firsts.add((int(c), int(r)))
            if marked(last, x1 - s, y1 - s):
                lasts.add((int(c), int(r)))
        return firsts, lasts

    def outlines(self, frame: np.ndarray, loc: FavoursLocation, occ: np.ndarray) -> list[tuple[int, int, int, int]]:
        firsts, lasts = self._corners(frame, loc, occ)
        found = []
        for c, r in firsts:
            for w, h in self.groups:
                if (c + w - 1, r + h - 1) not in lasts or not occ[r : r + h, c : c + w].all():
                    continue
                cells = {(c + i, r + j) for i in range(w) for j in range(h)}
                if len(cells & firsts) == 1 and len(cells & lasts) == 1:
                    found.append((c, r, w, h))
        return found

    def _candidates(self, frame: np.ndarray, loc: FavoursLocation, occ: np.ndarray, mode: str,
                    nudge: tuple[float, float] = (0.0, 0.0), only: set | None = None):
        moved = replace(loc, grid_x=loc.grid_x + nudge[0] * loc.cell, grid_y=loc.grid_y + nudge[1] * loc.cell)
        x0, y0, x1, y1 = moved.grid_rect()
        out = []
        if x0 < 0 or y0 < 0:
            return out
        grid = cv2.resize(
            frame[y0:y1, x0:x1], (loc.cols * S, loc.rows * S), interpolation=cv2.INTER_AREA
        )
        for (w, h), group in self.groups.items():
            for r in range(loc.rows - h + 1):
                for c in range(loc.cols - w + 1):
                    if only is not None and (c, r, w, h) not in only:
                        continue
                    if not occ[r : r + h, c : c + w].all():
                        continue
                    crop = grid[r * S : (r + h) * S, c * S : (c + w) * S]
                    for layout in range(1, len(group.layouts)) if mode == "sockets" else (0,):
                        i, score, margin = group.score(crop, layout, grey=mode != "colour")
                        out.append((score, w * h, c, r, w, h, group.entries[i], margin))
        return out

    @staticmethod
    def _striped(frame: np.ndarray, loc: FavoursLocation, c: int, r: int, w: int, h: int) -> bool:
        x0, y0, _, _ = loc.cell_rect(c, r)
        _, _, x1, y1 = loc.cell_rect(c + w - 1, r + h - 1)
        small = cv2.resize(frame[y0:y1, x0:x1], (w * S, h * S), interpolation=cv2.INTER_AREA)
        grey = small.astype(np.float32) @ GREY
        return bool(max(grey.mean(1).var(), grey.mean(0).var()) > STRIPED * grey.var())

    def looks_empty(self, frame: np.ndarray, loc: FavoursLocation, col: int, row: int) -> bool:
        empty = self._empty(loc.cell).astype(np.uint8)
        size = empty.shape[0]
        b = max(2, round(size * 0.05))
        x0, y0, _, _ = loc.cell_rect(col, row)
        cell = frame[y0 + b : y0 + size - b, x0 + b : x0 + size - b]
        ref = empty[b : size - b, b : size - b]
        if cell.shape != ref.shape:
            return False
        score = cv2.matchTemplate(cell, ref, cv2.TM_CCOEFF_NORMED)[0, 0]
        return bool(score > 0.8)

    def look(self, frame: np.ndarray, loc: FavoursLocation, det: Detection) -> np.ndarray:
        x0, y0, _, _ = loc.cell_rect(det.col, det.row)
        _, _, x1, y1 = loc.cell_rect(det.col + det.w - 1, det.row + det.h - 1)
        small = cv2.resize(frame[y0:y1, x0:x1], (det.w * LOOK, det.h * LOOK), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)

    @staticmethod
    def in_sight(before: np.ndarray, now: np.ndarray) -> bool:
        def mean(a):
            return cv2.boxFilter(a, -1, (5, 5))

        mb, mn = mean(before), mean(now)
        vb = np.maximum(mean(before * before) - mb * mb, 0)
        vn = np.maximum(mean(now * now) - mn * mn, 0)
        cov = mean(before * now) - mb * mn
        detail = vb > 25
        same = detail & (cov > LOOK_MATCH * np.sqrt(vb * vn)) & (vn > 0.15 * vb)

        def per_cell(a):
            h, w = a.shape
            return a.reshape(h // LOOK, LOOK, w // LOOK, LOOK).sum(axis=(1, 3))

        total, kept = per_cell(detail), per_cell(same)
        return bool((kept >= LOOK_VISIBLE * total)[total > LOOK * LOOK * 0.1].all())

    def is_deferred(self, frame: np.ndarray, loc: FavoursLocation, det: Detection) -> bool:
        k = loc.cell / CELL_1440
        size = round(loc.cell)
        tmpl = self._badge_cache.get(size)
        if tmpl is None:
            tmpl = self.badge_1440
            if size != round(CELL_1440):
                tmpl = cv2.resize(tmpl, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            self._badge_cache[size] = tmpl
        x, y, _, _ = loc.cell_rect(det.col + det.w - 1, det.row + det.h - 1)
        a, b, c, d = (round(v * k) for v in BADGE_BOX)
        win = frame[max(0, y + b) : y + d, max(0, x + a) : x + c]
        if win.shape[0] < tmpl.shape[0] or win.shape[1] < tmpl.shape[1]:
            return False
        gray = cv2.cvtColor(win, cv2.COLOR_BGR2GRAY)
        return bool(cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED).max() > BADGE_SCORE)

    def recognise(self, frame: np.ndarray, loc: FavoursLocation) -> list[Detection]:
        occ = self.occupancy(frame, loc)
        free = occ.copy()
        found: list[Detection] = []
        outlines = self.outlines(frame, loc, occ)
        inside = np.zeros_like(occ)
        for c, r, w, h in outlines:
            inside[r : r + h, c : c + w] = True
        close: set[tuple[int, int, int, int]] = set()
        for mode, min_score in (("colour", SURE_SCORE), ("grey", MIN_SCORE),
                                ("sockets", SOCKET_MIN_SCORE), ("nudged", NUDGED_MIN_SCORE),
                                ("lone", LONE_SCORE)):
            if not free.any():
                break
            if mode == "nudged":
                cands = [c for nudge in NUDGES
                         for c in self._candidates(frame, loc, free, "grey", nudge, close)]
            elif mode == "lone":
                cands = [c for c in self._candidates(frame, loc, free, "grey", only=close)
                         if c[1] >= 3 and c[7] >= LONE_MARGIN]
            else:
                cands = self._candidates(frame, loc, free, mode)
            if mode == "grey":
                close = {(c, r, w, h) for score, _, c, r, w, h, _, _ in cands if score >= WORTH_NUDGING}
            cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
            for score, _, c, r, w, h, entry, margin in cands:
                if score < min_score:
                    break
                if margin < MIN_MARGIN or not free[r : r + h, c : c + w].all():
                    continue
                if score < SURE_SCORE and self._striped(frame, loc, c, r, w, h):
                    continue
                if inside[r : r + h, c : c + w].any() and (c, r, w, h) not in outlines and score < SURE_SCORE:
                    continue
                free[r : r + h, c : c + w] = False
                found.append(Detection(c, r, w, h, entry, score))
        for c, r, w, h in outlines:
            if free[r : r + h, c : c + w].all():
                free[r : r + h, c : c + w] = False
                found.append(Detection(c, r, w, h, None, 0.0))
        n, labels = cv2.connectedComponents(free.astype(np.uint8), connectivity=4)
        for k in range(1, n):
            rows, cols = np.nonzero(labels == k)
            found.append(
                Detection(
                    int(cols.min()), int(rows.min()),
                    int(cols.max() - cols.min() + 1), int(rows.max() - rows.min() + 1),
                    None, 0.0,
                )
            )
        found.sort(key=lambda d: (d.col, d.row))
        return found
