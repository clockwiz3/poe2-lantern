from pathlib import Path

import numpy as np
import pytest

from ritual.bench import LatencyStats, percentile
from ritual.capture.regions import ANCHOR_TITLE_1440, scale_region

FIXTURES = Path(__file__).parent / "fixtures"


def test_scale_region_identity_at_1440p():
    assert scale_region((10, 20, 30, 40), (0, 0, 2560, 1440)) == (10, 20, 30, 40)


def test_scale_region_1080p_with_offset():
    assert scale_region((100, 200, 300, 400), (100, 50, 2020, 1130)) == (175, 200, 325, 350)


def test_anchor_region_covers_title_on_fixture():
    cv2 = pytest.importorskip("cv2")
    img = cv2.imread(str(FIXTURES / "open_with_inventory_1440p.png"))
    x0, y0, x1, y1 = scale_region(ANCHOR_TITLE_1440, (0, 0, 2560, 1440))
    crop = img[y0:y1, x0:x1]
    assert crop.mean() > 100


def test_percentile_nearest_rank():
    values = sorted(float(v) for v in range(1, 101))
    assert percentile(values, 50) == 50
    assert percentile(values, 95) == 95
    assert percentile(values, 100) == 100


def test_latency_stats_summary_in_ms():
    stats = LatencyStats()
    for ms in (1, 2, 3, 4, 100):
        stats.add(ms * 1_000_000)
    s = stats.summary()
    assert s["n"] == 5 and s["p50_ms"] == 3 and s["max_ms"] == 100


def test_window_capture_crops_in_window_coordinates():
    import threading

    import numpy as np

    from ritual.capture.backends import WindowCapture

    cap = object.__new__(WindowCapture)
    cap._hwnd, cap._lock, cap._arrived = 1, threading.Lock(), threading.Event()
    cap._last_region, cap.WAIT_S = None, 0.0
    frame = np.arange(200 * 300 * 3, dtype=np.uint32).astype(np.uint8).reshape(200, 300, 3)
    cap._frame, cap._fresh = frame, True
    cap._origin = lambda: (100, 50)
    crop = cap.grab((110, 60, 130, 90))
    assert crop.shape == (30, 20, 3) and (crop == frame[10:40, 10:30]).all()
    assert cap.grab((110, 60, 130, 90)) is None
    assert cap.grab((100, 50, 110, 55)).shape == (5, 10, 3)
    assert cap.grab((90, 50, 110, 55)) is None


def test_sample_points_cover_the_window():
    from ritual.capture.window import sample_points

    points = sample_points((100, 50, 900, 550))
    assert len(points) == 40
    assert points[0] == (150, 100) and points[-1] == (850, 500)
