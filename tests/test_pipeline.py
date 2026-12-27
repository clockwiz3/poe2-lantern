import threading
import time
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")

from ritual.capture.window import GameWindow
from ritual.config import Settings
from ritual.detect.library import ICON_DIR
from ritual.prices import Price, PriceBook

pytestmark = pytest.mark.skipif(not (ICON_DIR / "manifest.json").exists(), reason="icon library missing")
FIX = Path(__file__).parent / "fixtures"


class FakeScreen:
    name = "fake"

    def __init__(self, image):
        self.image = image

    def grab(self, region):
        x0, y0, x1, y1 = region
        return self.image[y0:y1, x0:x1].copy()

    def close(self):
        pass


def test_pipeline_open_and_close():
    import ritual.pipeline as pl
    from ritual.detect.items import ItemRecognizer

    closed = cv2.imread(str(FIX / "closed_fullscreen_1440p.png"))
    opened = cv2.imread(str(FIX / "open_with_inventory_1440p.png"))
    h, w = closed.shape[:2]
    find_window = lambda title: GameWindow(1, title, (0, 0, w, h))

    book = PriceBook("T", time.time(), {"exalted": 300.0, "chaos": 27.5}, {"Window to Paradise": Price(4.0, 30)})
    screen = FakeScreen(closed)
    updates, rects, reports = [], [], []
    got = threading.Event()

    def on_highlights(hl, rec):
        updates.append((hl, rec))
        got.set()

    p = pl.Pipeline(Settings(poll_idle_hz=50, poll_open_hz=60), screen, ItemRecognizer(),
                    lambda: book, on_highlights, rects.append,
                    on_report=lambda reason, rep, rec: reports.append((reason, rep)),
                    find_window=find_window)
    p.start()
    try:
        time.sleep(0.3)
        assert rects == [(0, 0, w, h)] and updates == []
        screen.image = opened
        assert got.wait(3)
        hl, rec = updates[-1]
        assert [x.label for x in hl] == ["4.0 div"] and rec["reason"] == "opened"
        assert rec["t_grab"] <= rec["t_frame"] <= rec["t_detected"] <= rec["t_recognised"]
        got.clear()
        screen.image = closed
        assert got.wait(3)
        assert updates[-1][0] == [] and updates[-1][1]["reason"] == "closed"
        reasons = [r for r, _ in reports]
        assert reasons[:1] == ["opened"] and reasons[-1] == "closed"
        opened = dict((n, (d, lit)) for n, d, lit in reports[0][1])
        assert opened["Window to Paradise"] == (4.0, True)
    finally:
        p.stop()
        p.join(2)


def test_prices_arriving_on_a_still_screen():
    import ritual.pipeline as pl
    from ritual.capture.replay import ReplayCapture
    from ritual.detect.items import ItemRecognizer

    book = PriceBook("T", time.time(), {"exalted": 300.0, "chaos": 27.5}, {"Window to Paradise": Price(4.0, 30)})
    current, opened, shown, labels = [None], threading.Event(), threading.Event(), []

    def on_highlights(hl, rec):
        labels.extend(h.label for h in hl)
        shown.set()

    screen = ReplayCapture(FIX / "open_with_inventory_1440p.png")
    p = pl.Pipeline(Settings(), screen, ItemRecognizer(), lambda: current[0], on_highlights,
                    lambda rect: None, on_report=lambda *a: opened.set(), find_window=screen.find_window)
    p.start()
    try:
        assert opened.wait(5) and not shown.is_set()
        time.sleep(0.2)
        current[0] = book
        assert shown.wait(5)
        assert labels == ["4.0 div"]
    finally:
        p.stop()
        p.join(2)


def test_snapshot_of_a_still_screen():
    import ritual.pipeline as pl
    from ritual.capture.replay import ReplayCapture
    from ritual.detect.items import ItemRecognizer

    screen = ReplayCapture(FIX / "closed_fullscreen_1440p.png")
    frames, got, windows = [], threading.Event(), [None]

    def on_snapshot(frame):
        frames.append(frame)
        got.set()

    p = pl.Pipeline(Settings(), screen, ItemRecognizer(), lambda: None, lambda *a: None, lambda rect: None,
                    find_window=lambda title: windows[0], on_snapshot=on_snapshot)
    p.start()
    try:
        p.request_snapshot()
        assert got.wait(3) and frames == [None]
        got.clear()
        windows[0] = screen.find_window("")
        time.sleep(1.5)
        p.request_snapshot()
        assert got.wait(3)
        assert (frames[1] == screen.image).all()
    finally:
        p.stop()
        p.join(2)


def test_console_report_lines():
    from ritual.console import format_report

    lines = format_report(
        "reroll",
        [("Omen of Light", 12.5, True), ("Cheap", 0.01, False), ("? (2x3 at 0,6)", None, False)],
        {"exalted": 300.0}, "0.5 div", "auto", 41.7,
    )
    text = "\n".join(lines)
    assert "Reroll: 3 items" in text and "1 highlighted" in text
    assert "12 div" in text and "3 ex" in text and "1 not recognised" in text


@pytest.mark.parametrize("enabled", [True, False])
def test_pipeline_shows_rune_combinations(enabled):
    import ritual.pipeline as pl
    from ritual.detect.items import ItemRecognizer

    closed = cv2.imread(str(FIX / "closed_fullscreen_1440p.png"))
    opened = closed.copy()
    part = cv2.imread(str(FIX / "combinations_en_1440p.png"))
    height = min(len(part), len(opened))
    opened[:height, :1000] = part[:height]
    h, w = closed.shape[:2]
    book = PriceBook("T", time.time(), {"exalted": 300.0, "chaos": 27.5}, {"Perfect Chaos Orb": Price(2.0)})
    screen = FakeScreen(closed)
    labels, reports = [], []
    p = pl.Pipeline(Settings(poll_idle_hz=50, poll_open_hz=60, expedition=enabled), screen, ItemRecognizer(),
                    lambda: book, lambda hl, rec: labels.append([x.label for x in hl]), lambda rect: None,
                    find_window=lambda title: GameWindow(1, title, (0, 0, w, h)),
                    on_combinations=lambda reason, rows, rec: reports.append((reason, len(rows), rec["module"])))
    p.start()
    try:
        time.sleep(0.4)
        screen.image = opened
        time.sleep(0.6)
        screen.image = closed
        time.sleep(0.4)
    finally:
        p.stop()
        p.join(2)
    if enabled:
        assert labels[0][0] == "6.0 div" and labels[-1] == []
        assert reports[0][1:] == (7, "expedition") and reports[-1] == ("closed", 0, "expedition")
    else:
        assert labels == [] and reports == []
