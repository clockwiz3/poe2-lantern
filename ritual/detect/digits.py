from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ..paths import ANCHOR_DIR

MARGIN = 2
MIN_SCORE = 0.76
MIN_LEAD = 0.08
NO_DIGIT = 0.62
NEXT_DIGIT = 5
SPACE = 11

THRESHOLDS = (110, 140, 170)
EVEN_SIZE = (12, 18)
EVEN_MIN_SCORE = 0.55
EVEN_MIN_LEAD = 0.12
SHAPE_COST = 0.5


class StackDigits:
    def __init__(self, anchor_dir: Path = ANCHOR_DIR):
        strip = cv2.imread(str(anchor_dir / "digits_stack_1440.png"), cv2.IMREAD_GRAYSCALE)
        self.height = strip.shape[0]
        self.templates = []
        for glyph in np.hsplit(strip, 10):
            width = int(np.nonzero(glyph.any(axis=0))[0].max()) + 1 - MARGIN
            glyph = np.pad(glyph, ((0, 0), (0, MARGIN)))[:, : width + 2 * MARGIN]
            shape = cv2.dilate((glyph > 0).astype(np.uint8), np.ones((3, 3), np.uint8))
            self.templates.append((glyph.astype(np.float32), shape.astype(np.float32), width))

    def _scores(self, line: np.ndarray) -> np.ndarray:
        scores = np.full((10, line.shape[1]), -1.0, np.float32)
        for digit, (glyph, shape, _) in enumerate(self.templates):
            if line.shape[1] < glyph.shape[1]:
                continue
            found = cv2.matchTemplate(line, glyph, cv2.TM_CCOEFF_NORMED, mask=shape)
            found = np.where(np.isfinite(found) & (found <= 1.01), found, -1.0).max(axis=0)
            scores[digit, : len(found)] = found
        return scores

    def read(self, line: np.ndarray, first: tuple[int, int]) -> int | None:
        scores = self._scores(line.astype(np.float32))
        number, end = self._run(scores, *first)
        if number and len(number) <= 3:
            thousands, _ = self._run(scores, end + NEXT_DIGIT, end + SPACE)
            if thousands and len(thousands) == 3:
                number += thousands
        return int(number) if number else None

    def _run(self, scores: np.ndarray, start: int, stop: int) -> tuple[str | None, int]:
        number = ""
        while True:
            window = scores[:, start:stop]
            best = window.max(axis=1) if window.size else np.zeros(2)
            second, top = np.sort(best)[-2:]
            if top < NO_DIGIT:
                return number, start
            if top < MIN_SCORE or top - second < MIN_LEAD:
                return None, start
            digit = int(np.argmax(best))
            number += str(digit)
            start += int(np.argmax(window[digit])) + self.templates[digit][2]
            stop = start + NEXT_DIGIT


class GoldDigits:
    def __init__(self, anchor_dir: Path = ANCHOR_DIR):
        strip = cv2.imread(str(anchor_dir / "digits_gold_1440.png"), cv2.IMREAD_GRAYSCALE)
        self.known = []
        for glyph in np.hsplit(strip, 10):
            box = max(self._boxes(glyph, THRESHOLDS[0]), key=lambda b: b[2] * b[3])
            self.known.append((self._even(glyph, box), box[2] / box[3]))

    @staticmethod
    def _boxes(line: np.ndarray, threshold: int) -> list[list[int]]:
        _, _, stats, _ = cv2.connectedComponentsWithStats((line > threshold).astype(np.uint8), connectivity=8)
        return sorted(stats[1:, :4].tolist())

    @staticmethod
    def _even(line: np.ndarray, box: list[int]) -> np.ndarray:
        x, y, w, h = box
        glyph = cv2.resize(line[y : y + h, x : x + w], EVEN_SIZE, interpolation=cv2.INTER_LINEAR).astype(np.float32)
        glyph -= glyph.mean()
        return glyph / max(float(np.linalg.norm(glyph)), 1e-6)

    def read(self, line: np.ndarray) -> int | None:
        for threshold in THRESHOLDS:
            digits = [self._digit(line, box) for box in self._boxes(line, threshold)]
            if digits and None not in digits:
                return int("".join(map(str, digits)))
        return None

    def _digit(self, line: np.ndarray, box: list[int]) -> int | None:
        glyph, shape = self._even(line, box), box[2] / box[3]
        fits = [float((glyph * g).sum()) - SHAPE_COST * abs(np.log(shape / s)) for g, s in self.known]
        second, top = np.sort(fits)[-2:]
        if top < EVEN_MIN_SCORE or top - second < EVEN_MIN_LEAD:
            return None
        return int(np.argmax(fits))
