from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .base import Region
from .window import GameWindow


class ReplayCapture:
    name = "replay"

    def __init__(self, image: Path) -> None:
        self.image = cv2.imdecode(np.fromfile(image, np.uint8), cv2.IMREAD_COLOR)
        if self.image is None:
            raise ValueError(f"cannot read image {image}")
        self._last: Region | None = None

    def grab(self, region: Region) -> np.ndarray | None:
        if region == self._last:
            return None
        self._last = region
        x0, y0, x1, y1 = region
        return self.image[y0:y1, x0:x1].copy()

    def find_window(self, title: str) -> GameWindow:
        h, w = self.image.shape[:2]
        return GameWindow(0, title, (0, 0, w, h))

    def close(self) -> None:
        pass
