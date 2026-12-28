import json
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ritual.detect.library import ICON_DIR
from ritual.detect.stash import SLOTS_FILE, CurrencyTab, GoldReader, TabReading, placements
from ritual.wealth import GoldWatcher, TabWatcher

FIX = Path(__file__).parent / "fixtures"
SHOT = "stash_currency_1440p.png"
OTHER = "stash_currency_other_1440p.png"
COUNTS = [73, 62, 9, 125, 86, 23, 62, 48, 4, 158, 12, 1, 296, 41, 0, 36, 30, 20, 22, 17, 3, 4, 0, 141, 42,
          0, 0, 9, 40, 53, 41, 51, 36, 6, 3, 8, 1]
OTHER_COUNTS = [63, 60, 3, 8, 94, 12, 84, 43, 3, 54, 15, 2, 336, 27, 0, 109, 118, 5, 21, 26, 4, 2, 0, 9, 64,
                0, 0, 8, 171, 83, 63, 91, 14, 6, 3, 8, 1]
OTHER_FREE = {"Orb of Extraction": 2, "Architect's Orb": 2, "Vaal Cultivation Orb": 4, "Bloodvial of Eldra": 2,
              "Sanguine Iron": 1, "Raw Bloodstone": 2, "Incurable Hide": 4, "Bloodvial of Rithva": 1,
              "Bloodvial of Sevira": 1}
needs_icons = pytest.mark.skipif(not (ICON_DIR / "manifest.json").exists(), reason="icon library missing")
NAMES = [name for _, _, name in json.loads(SLOTS_FILE.read_text(encoding="utf-8"))["currency"]["slots"]]


def screen(name, x=0, y=0, size=(2560, 1440)):
    part = cv2.imread(str(FIX / name))
    frame = np.zeros((size[1], size[0], 3), np.uint8)
    frame[y : y + part.shape[0], x : x + part.shape[1]] = part[: size[1] - y, : size[0] - x]
    return frame


def scaled(frame, height):
    k = height / frame.shape[0]
    return cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


def other_tab():
    return screen(OTHER, y=107)


@pytest.fixture(scope="module")
def tab():
    from ritual.detect.items import ItemRecognizer

    return CurrencyTab(ItemRecognizer())


def read(tab, frame):
    picture = tab.cut(frame, placements(frame.shape[1], frame.shape[0])[0])
    assert tab.is_open(picture)
    return tab.read(picture)


@needs_icons
@pytest.mark.parametrize("height", [1080, 1200, 1440, 2160])
def test_every_stack_is_read(tab, height):
    reading = read(tab, scaled(screen(SHOT), height))
    assert reading.slots == dict(zip(NAMES, COUNTS))
    assert reading.free == [("Cryptic Key", 3)] + [(None, 0)] * 13


@needs_icons
def test_another_skin_and_items_in_free_slots(tab):
    reading = read(tab, other_tab())
    assert reading.slots == dict(zip(NAMES, OTHER_COUNTS))
    assert {n: c for n, c in reading.free if n} == OTHER_FREE
    assert all(c is not None for _, c in reading.free)


@needs_icons
@pytest.mark.parametrize("height", [1010, 1050, 1152, 1300, 1600])
def test_unusual_sizes_never_give_a_wrong_number(tab, height):
    for frame, counts in ((screen(SHOT), COUNTS), (other_tab(), OTHER_COUNTS)):
        got = read(tab, scaled(frame, height)).slots
        wrong = {n: (got[n], c) for n, c in zip(NAMES, counts) if got[n] not in (None, c)}
        assert not wrong
        assert sum(c is None for c in got.values()) <= 6


@needs_icons
def test_a_covered_slot_is_not_an_empty_one(tab):
    frame = screen(SHOT)
    frame[150:420, 380:620] = 12
    slots = read(tab, frame).slots
    assert slots["Divine Orb"] is None and slots["Fracturing Orb"] is None
    assert slots["Exalted Orb"] == 158


@needs_icons
@pytest.mark.parametrize("path", sorted(p.name for p in FIX.glob("*_1440p.png") if not p.name.startswith("stash")))
def test_other_screens_are_not_the_tab(tab, path):
    frame = screen(path)
    assert not tab.is_open(tab.cut(frame, placements(2560, 1440)[0]))


def gold(frame):
    return GoldReader().read(frame, placements(frame.shape[1], frame.shape[0])[0])


def test_gold():
    assert gold(screen(SHOT)) == 3870961
    assert gold(screen("gold/1440p.png", 1660, 1100)) == 3196528
    assert gold(screen("open_with_inventory_1440p.png")) == 3190269
    assert gold(screen("gold/1080p.png", 1240, 820, (1920, 1080))) == 1202054
    assert gold(screen("closed_fullscreen_1440p.png")) is None


@pytest.mark.parametrize("height", [1010, 1080, 1200, 1600, 2160])
def test_gold_on_other_sizes(height):
    for frame, amount in ((screen(SHOT), 3870961), (screen("open_with_inventory_1440p.png"), 3190269)):
        assert gold(scaled(frame, height)) in (amount, None)


def test_gold_on_a_wide_screen():
    frame = np.zeros((1440, 3440, 3), np.uint8)
    frame[:, 880:] = screen("gold/1440p.png", 1660, 1100)
    assert gold(frame) == 3196528


def test_gold_is_sent_after_two_equal_reads():
    sent = []
    watcher = GoldWatcher(sent.append)
    for amount in (5, 7, 7, 7, None, 7, 7, 8, 8):
        watcher.update(amount)
    assert sent == [7, 7, 8]


class FakeTab:
    def __init__(self):
        self.opened, self.reading = True, None

    def is_open(self, picture, was_open):
        return self.opened

    def read(self, picture):
        return self.reading


def test_tab_is_sent_when_it_settles():
    fake, sent = FakeTab(), []
    watcher = TabWatcher(fake, lambda *result: sent.append(result))

    def look(shade, slots=None, free=()):
        if slots is not None:
            fake.reading = TabReading(dict(slots), list(free))
        watcher.update(np.full((40, 40, 3), shade, np.uint8))

    look(0, {"A": 1, "B": 2}, [("C", 3), (None, 0)])
    assert sent == []
    look(0)
    assert sent == [({"A": 1, "B": 2, "C": 3}, [], 0)]
    look(100, {"A": 5, "B": None}, [(None, None), (None, 0)])
    look(100)
    assert sent[1:] == [({"A": 5, "B": 2, "C": 3}, [], 0)]
    look(100)
    assert len(sent) == 2
    fake.opened = False
    look(0)
    fake.opened = True
    look(0, {"A": 5, "B": None})
    look(0)
    look(0)
    assert len(sent) == 2
    look(0)
    assert sent[2:] == [({"A": 5}, ["B"], 0)]


@needs_icons
def test_pipeline_reads_gold_and_the_tab(tab):
    import threading

    import ritual.pipeline as pl
    from ritual.capture.replay import ReplayCapture
    from ritual.config import Settings
    from ritual.wealth import WealthWatcher

    amounts, tabs, done = [], [], threading.Event()

    def on_tab(items, unread, unknown):
        tabs.append((items, unread, unknown))
        done.set()

    capture = ReplayCapture(FIX / SHOT)
    p = pl.Pipeline(Settings(), capture, tab.recognizer, lambda: None, lambda *a: None, lambda rect: None,
                    find_window=capture.find_window, wealth=WealthWatcher(tab.recognizer, amounts.append, on_tab))
    p.start()
    try:
        assert done.wait(6)
    finally:
        p.stop()
        p.join(2)
    assert amounts == [3870961]
    assert tabs[0][0]["Divine Orb"] == 141 and tabs[0][0]["Cryptic Key"] == 3 and tabs[0][1:] == ([], 0)
