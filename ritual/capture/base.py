from __future__ import annotations

from typing import Protocol

import numpy as np

Region = tuple[int, int, int, int]


class Capture(Protocol):
    name: str

    def grab(self, region: Region) -> np.ndarray | None: ...

    def close(self) -> None: ...


def region_size(region: Region) -> tuple[int, int]:
    left, top, right, bottom = region
    return right - left, bottom - top
