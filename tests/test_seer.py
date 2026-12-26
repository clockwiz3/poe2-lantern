import threading
import time
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ritual.config import Settings
from ritual.detect import FavoursDetector
from ritual.detect.library import ICON_DIR
from ritual.detect.seer import SeerDetector
from ritual.prices import Price, PriceBook

FIX = Path(__file__).parent / "fixtures"
SHOP = "seer_1440p.png"
PRICES = {
    "Chober Chaber": 0.001, "Frostbreath": 0.02, "The Dark Defiler": 0.03, "Geofri's Sanctuary": 0.04,
    "Crown of Thorns": 0.05, "Silverthorne": 3.0, "The Everlasting Gaze": 0.5,
}
needs_icons = pytest.mark.skipif(not (ICON_DIR / "manifest.json").exists(), reason="icon library missing")


def img(name, height=1440):
    frame = cv2.imread(str(FIX / name))
    if height == 1440:
        return frame
    k = height / 1440
    return cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


@pytest.fixture(scope="module")
def recognizer():
    from ritual.detect.items import ItemRecognizer

    return ItemRecognizer()


def book(**more):
    prices = {n: Price(p, 50) for n, p in {**PRICES, **more}.items()}
    return PriceBook("Test", time.time(), {"exalted": 300.0, "chaos": 27.5}, prices)


def make_tracker(recognizer, height=1440, **settings):
    from ritual.seer import SeerTracker

    b = book()
    return SeerTracker(SeerDetector(height), recognizer, Settings(**settings), lambda: b)


@pytest.mark.parametrize("height", [900, 1080, 1440, 2160])
def test_shop_window_is_found(height):
    detector = SeerDetector(height)
    loc = detector.locate(img(SHOP, height))
    assert loc and loc.score > 0.9
    k = height / 1440
    assert abs(loc.grid_x - 415 * k) < 1.5 and abs(loc.grid_y - 367.5 * k) < 1.5
    assert (loc.cols, loc.rows) == (12, 11)


@pytest.mark.parametrize("path", sorted(p.name for p in FIX.glob("*.png") if p.name != SHOP))
def test_other_windows_are_not_the_shop(path):
    assert SeerDetector().locate(img(path)) is None


def test_favours_is_not_found_in_the_shop():
    assert FavoursDetector().locate(img(SHOP)) is None


@needs_icons
@pytest.mark.parametrize("height", [1080, 1440, 2160])
def test_every_unique_has_a_price(recognizer, height):
    t = make_tracker(recognizer, height)
    shown = t.update(img(SHOP, height))
    assert {h.name for h in shown} == {*PRICES, "Ngamahu's Chosen"}
    assert [h.name for h in shown if not h.price_only] == ["Silverthorne"]
    labels = {h.name: h.label for h in shown}
    assert labels["Silverthorne"] == "3.0 div" and labels["Ngamahu's Chosen"] == "no price"
    assert labels["Chober Chaber"] == "<1 ex"


@needs_icons
def test_threshold_does_not_hide_prices(recognizer):
    t = make_tracker(recognizer, highlight=(100, "div"))
    assert len(t.update(img(SHOP))) == 8


@needs_icons
def test_unknown_unique_is_marked(recognizer):
    frame = img(SHOP)
    frame[640:750, 565:685] = np.random.default_rng(1).integers(0, 255, (110, 120, 3), np.uint8)
    shown = make_tracker(recognizer).update(frame)
    assert [h.label for h in shown if not h.name] == ["?"]


@needs_icons
def test_ordinary_shop_stays_clean(recognizer):
    frame = img(SHOP)
    t = make_tracker(recognizer)
    loc = t.detector.locate(frame)
    size = recognizer.corners_1440[0].shape[0] + 3
    for c, r, w, h in recognizer.outlines(frame, loc, recognizer.occupancy(frame, loc)):
        x0, y0, _, _ = loc.cell_rect(c, r)
        _, _, x1, y1 = loc.cell_rect(c + w - 1, r + h - 1)
        frame[y0 - 3 : y0 + size, x0 - 3 : x0 + size] = (40, 10, 10)
        frame[y1 - size : y1 + 3, x1 - size : x1 + 3] = (40, 10, 10)
    assert not t.update(frame)
    assert t.is_open and not t.held


@needs_icons
def test_tooltip_over_the_title_keeps_the_prices(recognizer):
    t = make_tracker(recognizer)
    frame = img(SHOP)
    before = t.update(frame)
    covered = frame.copy()
    covered[230:700, 700:1310] = (12, 12, 12)
    for _ in range(4):
        t.update(covered)
    assert t.is_open and t.shown == before
    covered[230:700, 560:1310] = (12, 12, 12)
    for _ in range(4):
        t.update(covered)
    assert "Silverthorne" in {h.name for h in t.shown}
    assert "Geofri's Sanctuary" not in {h.name for h in t.shown}
    for _ in range(4):
        t.update(frame)
    assert t.shown == before


@needs_icons
def test_prices_go_away_with_the_items_and_the_window(recognizer):
    t = make_tracker(recognizer)
    frame = img(SHOP)
    loc = t.detector.locate(frame)
    t.update(frame)
    taken = frame.copy()
    x0, y0, x1, y1 = loc.cell_rect(4, 0)
    empty = frame[y0:y1, x0:x1].copy()
    for r in range(loc.rows):
        for c in range(4):
            x, y, _, _ = loc.cell_rect(c, r)
            taken[y : y + empty.shape[0], x : x + empty.shape[1]] = empty
    for _ in range(3):
        t.update(taken)
    assert t.is_open and t.shown == []
    t.update(frame)
    t.update(np.zeros_like(frame))
    assert not t.is_open and t.shown == []


@needs_icons
def test_shop_opens_and_closes_in_the_pipeline(recognizer):
    import ritual.pipeline as pl
    from ritual.capture.window import GameWindow

    shop = img(SHOP)
    closed = img("closed_fullscreen_1440p.png")

    class Screen:
        name = "fake"
        image = closed

        def grab(self, region):
            x0, y0, x1, y1 = region
            return self.image[y0:y1, x0:x1].copy()

    screen, b = Screen(), book()
    updates, reports, got = [], [], threading.Event()

    def on_highlights(highlights, record):
        updates.append((highlights, record))
        got.set()

    h, w = shop.shape[:2]
    p = pl.Pipeline(Settings(poll_idle_hz=50, poll_open_hz=60), screen, recognizer, lambda: b,
                    on_highlights, lambda rect: None, on_report=lambda *a: reports.append(a),
                    find_window=lambda title: GameWindow(1, title, (0, 0, w, h)))
    p.start()
    try:
        screen.image = shop
        assert got.wait(5)
        assert len(updates[-1][0]) == 8 and updates[-1][1]["module"] == "seer"
        got.clear()
        screen.image = closed
        assert got.wait(5)
        assert updates[-1][0] == [] and reports == []
    finally:
        p.stop()
        p.join(2)
