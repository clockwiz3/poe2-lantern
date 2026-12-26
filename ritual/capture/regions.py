from __future__ import annotations

from .base import Region

BASE_HEIGHT = 1440

ANCHOR_TITLE_1440: Region = (690, 180, 980, 230)
FAVOURS_WINDOW_1440: Region = (360, 170, 1300, 1150)


def scale_region(region_1440: Region, client: Region) -> Region:
    left, top, right, bottom = client
    k = (bottom - top) / BASE_HEIGHT
    x0, y0, x1, y1 = region_1440
    return (
        left + round(x0 * k),
        top + round(y0 * k),
        left + round(x1 * k),
        top + round(y1 * k),
    )
