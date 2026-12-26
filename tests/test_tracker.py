import time
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ritual.config import Settings
from ritual.detect import FavoursDetector
from ritual.detect.library import ICON_DIR
from ritual.prices import Price, PriceBook

pytestmark = pytest.mark.skipif(
    not (ICON_DIR / "manifest.json").exists(), reason="icon library missing"
)
FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / name))


@pytest.fixture(scope="module")
def recognizer():
    from ritual.detect.items import ItemRecognizer

    return ItemRecognizer()


def make_tracker(recognizer):
    from ritual.tracker import Tracker

    book = PriceBook(
        "Test", time.time(), {"exalted": 300.0, "chaos": 27.5},
        {"Omen of Bartering": Price(0.9, None), "Window to Paradise": Price(4.0, 30),
         "Omen of Greater Exaltation": Price(0.01, None)},
    )
    return Tracker(FavoursDetector(), recognizer, Settings(highlight=(0.5, "div")), lambda: book)


def test_open_then_close(recognizer):
    t = make_tracker(recognizer)
    assert t.update(img("closed_fullscreen_1440p.png")) is None
    shown = t.update(img("open_with_inventory_1440p.png"))
    labels = sorted(h.label for h in shown)
    assert labels == ["270 ex", "270 ex", "4.0 div"]
    assert t.timings.reason == "opened"
    assert t.update(img("open_with_inventory_1440p.png")) is None
    assert t.update(img("closed_fullscreen_1440p.png")) == []


def test_highlight_rect_matches_item(recognizer):
    t = make_tracker(recognizer)
    shown = t.update(img("open_with_inventory_1440p.png"))
    window = next(h for h in shown if h.name == "Window to Paradise")
    loc = t.loc
    assert window.rect[:2] == loc.cell_rect(2, 3)[:2]
    assert window.rect[2:] == loc.cell_rect(3, 6)[2:]


def tooltip(frame, x0, y0, x1, y1):
    out = frame.copy()
    box = out[y0:y1, x0:x1]
    box[:] = (box * 0.08).astype(np.uint8)
    for y in range(y0 + 24, y1, 28):
        cv2.putText(out, "+56 to Stun Threshold", (x0 + 4, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 140, 130), 2)
    return out


def cursor(frame, x, y):
    out = frame.copy()
    cv2.fillPoly(out, [np.array([(x, y), (x + 38, y + 16), (x + 16, y + 40)])], (235, 225, 215))
    return out


def test_covered_item_loses_its_outline_until_the_tooltip_goes(recognizer):
    t = make_tracker(recognizer)
    base = img("open_with_inventory_1440p.png")
    first = t.update(base)
    x0, y0, _, _ = t.loc.cell_rect(1, 9)
    covered = tooltip(base, x0 - 200, y0 - 40, x0 + 80, y0 + 75)
    gone = t.update(covered)
    assert [h for h in first if h not in gone] == [h for h in first if h.rect[:2] == (x0, y0)]
    assert len(gone) == len(first) - 1
    assert t.update(covered) is None and t.shown == gone
    assert t.update(base) == first
    t.update(base)
    assert t.shown == first


def test_partly_covered_item_loses_its_outline(recognizer):
    t = make_tracker(recognizer)
    base = img("open_with_inventory_1440p.png")
    t.update(base)
    x0, y0, _, _ = t.loc.cell_rect(2, 3)
    covered = tooltip(base, x0 - 200, y0 - 200, x0 + 300, y0 + 75)
    for _ in range(3):
        t.update(covered)
        assert "Window to Paradise" not in [h.name for h in t.shown]


def test_cursor_does_not_hide_outlines(recognizer):
    base = img("open_with_inventory_1440p.png")
    t = make_tracker(recognizer)
    first = t.update(base)
    for h in first:
        x0, y0, x1, y1 = h.rect
        for x in range(x0 - 30, x1, 12):
            for y in range(y0 - 30, y1, 12):
                t.update(cursor(base, x, y))
                assert t.shown == first, (h.name, x - x0, y - y0)


def test_reroll_counter_change_resets(recognizer):
    t = make_tracker(recognizer)
    base = img("open_with_inventory_1440p.png")
    t.update(base)
    rolled = base.copy()
    x, y = t.loc.reroll_xy
    rolled[y + 40 : y + 57, x - 15 : x - 2] = 255
    x0, y0, _, _ = t.loc.cell_rect(1, 9)
    rolled[y0 : y0 + 70, x0 : x0 + 70] = cv2.imread(
        str(Path(__file__).resolve().parents[1] / "data" / "anchors" / "empty_cell_1440.png")
    )
    t.update(rolled)
    t.update(rolled)
    assert t.timings.reason == "reroll"
    assert sorted(h.label for h in t.shown) == ["270 ex", "4.0 div"]


DEFERRED = {
    "open_with_inventory_1440p.png": {(0, 0), (0, 1), (0, 2), (0, 3)},
    "open_crop_roll1.png": {(0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (0, 5)},
    "open_crop_roll3.png": set(),
    "open_contaminated_selected.png": {(0, 0), (0, 1), (0, 2), (0, 5)},
}


@pytest.mark.parametrize("name", sorted(DEFERRED))
def test_deferred_badge(recognizer, name):
    frame = img(name)
    loc = FavoursDetector().locate(frame)
    found = {(d.col, d.row) for d in recognizer.recognise(frame, loc)
             if recognizer.is_deferred(frame, loc, d)}
    assert found == DEFERRED[name]


def test_deferred_items_are_not_highlighted(recognizer):
    from ritual.tracker import Tracker

    frame = img("open_with_inventory_1440p.png")
    loc = FavoursDetector().locate(frame)
    dets = {(d.col, d.row): d for d in recognizer.recognise(frame, loc)}
    deferred = dets[(0, 3)]
    assert deferred.entry is not None
    book = PriceBook("Test", time.time(), {"exalted": 300.0, "chaos": 27.5},
                     {n: Price(50.0, 100) for n in deferred.entry.names})
    t = Tracker(FavoursDetector(), recognizer, Settings(highlight=(0.5, "div")), lambda: book)
    assert t.update(frame) is None
    assert any(name.endswith("(deferred)") and not lit for name, _, lit in t.report)


def test_new_prices_reprice_an_open_window(recognizer):
    t = make_tracker(recognizer)
    book = t.prices()
    current = [None]
    t.prices = lambda: current[0]
    frame = img("open_with_inventory_1440p.png")
    assert t.update(frame) is None
    current[0] = book
    shown = t.update(frame)
    assert t.timings.reason == "prices"
    assert sorted(h.label for h in shown) == ["270 ex", "270 ex", "4.0 div"]
    assert t.update(frame) is None


def test_covered_items_stay_in_the_report(recognizer):
    t = make_tracker(recognizer)
    base = img("open_with_inventory_1440p.png")
    t.update(base)
    before, t.fresh = list(t.report), False
    covered = base.copy()
    x0, y0, _, _ = t.loc.cell_rect(1, 9)
    covered[y0 - 40 : y0 + 75, x0 - 10 : x0 + 300] = (20, 20, 20)
    t.update(covered)
    t.update(covered)
    assert t.report == before and not t.fresh


def test_slow_fade_is_noticed(recognizer):
    t = make_tracker(recognizer)
    base = img("open_with_inventory_1440p.png")
    x0, y0, _, _ = t.detector.locate(base).cell_rect(2, 3)
    dark = base.copy()
    empty = cv2.imread(str(Path(__file__).resolve().parents[1] / "data" / "anchors" / "empty_cell_1440.png"))
    for c in range(2, 4):
        for r in range(3, 7):
            x, y, _, _ = t.detector.last.cell_rect(c, r)
            dark[y : y + 70, x : x + 70] = empty[:70, :70]
    t.update(dark)
    assert "Window to Paradise" not in [n for n, _, _ in t.report]
    for i in range(1, 41):
        t.update(cv2.addWeighted(base, i / 40, dark, 1 - i / 40, 0))
    t.update(base)
    assert "Window to Paradise" in [n for n, _, lit in t.report if lit]


def description(frame, x: int, y: int, k: float):
    out = frame.copy()
    w, h, title = round(840 * k), round(290 * k), round(44 * k)
    x0, y0 = max(0, x), max(0, y)
    out[y0 : y + h, x0 : x + w] = out[y0 : y + h, x0 : x + w] // 10
    line = max(1, round(2 * k))
    cv2.rectangle(out, (x, y), (x + w, y + title), (95, 130, 150), line)
    cv2.line(out, (x + w // 5, y + title + round(40 * k)), (x + w * 4 // 5, y + title + round(40 * k)),
             (70, 95, 110), 1)
    for i, text in enumerate(("Stack Size: 1/10", "While this item is active in your inventory your next",
                              "Alloy, Perfect or Corrupted Essence removes only prefixes",
                              "Right click this item in your inventory to set it active")):
        at = (x + round(120 * k), y + title + round((28 + 40 * i) * k))
        cv2.putText(out, text, at, cv2.FONT_HERSHEY_SIMPLEX, 0.65 * k, (220, 170, 170), line, cv2.LINE_AA)
    return out


@pytest.mark.parametrize("height", [1080, 1440])
def test_no_outlines_on_an_item_description(recognizer, height):
    from ritual.tracker import Tracker

    names = {n for g in recognizer.groups.values() for e in g.entries for n in e.names}
    book = PriceBook("Test", time.time(), {"exalted": 300.0, "chaos": 27.5},
                     {n: Price(5.0, 30) for n in names})
    k = height / 1440
    base = cv2.resize(img("open_with_inventory_1440p.png"), None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    t = Tracker(FavoursDetector(height), recognizer, Settings(highlight=(0.5, "div")), lambda: book)
    t.update(base)
    t.update(base)
    before = list(t.shown)
    x0, y0, _, _ = t.loc.cell_rect(4, 3)
    for shift in range(0, round(70 * k), 3):
        covered = description(base, x0 - round(280 * k), y0 + shift, k)
        t.update(covered)
        t.update(covered)
        assert {h.name for h in t.shown} <= {h.name for h in before}, shift
        assert {h.rect for h in t.shown} <= {h.rect for h in before}, shift
        t.update(base)
        t.update(base)
        assert t.shown == before


@pytest.mark.parametrize("shown", [False, True])
def test_prices_on_deferred_items(recognizer, shown):
    from ritual.tracker import Tracker

    book = PriceBook("Test", time.time(), {"exalted": 300.0, "chaos": 27.5},
                     {"Omen of Amelioration": Price(0.1, None), "Death Rush": Price(0.01, 30),
                      "Oaksworn": Price(2.0, 30), "Omen of Resurgence": Price(0.02, None)})
    t = Tracker(FavoursDetector(1080), recognizer,
                Settings(highlight=(0.5, "div"), show_deferred=shown), lambda: book)
    frame = img("real_1080p_original.png")
    t.update(frame)
    t.update(frame)
    got = [(h.name, h.label, h.price_only) for h in t.shown]
    assert got[-1] == ("Oaksworn", "2.0 div", False)
    assert got[:-1] == ([("Omen of Amelioration", "30 ex", True)] * 2 + [("Death Rush", "3 ex", True)]
                        if shown else [])
    assert ("Death Rush (deferred)", 0.01, False) in t.report

    x0, y0, x1, y1 = t.loc.cell_rect(0, 1)
    covered = frame.copy()
    covered[y0:y1, x0:x1] //= 10
    t.update(covered)
    t.update(covered)
    assert len(t.shown) == (3 if shown else 1)
