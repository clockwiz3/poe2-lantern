from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ritual.detect.rumours import (PanelLocation, RumourReader, RumoursDetector, WorldMapDetector, difference,
                                   load_rumours, panel_lines, pick)
from ritual.rumours import RumoursTracker

FIX = Path(__file__).parent / "fixtures"
THREE, TWO = "rumours_three_1440p.png", "rumours_two_1440p.png"
TEXTS = {
    THREE: ["Endless cliffs...", "It's dry at least...", "A good fellow..."],
    TWO: ["Cold as ice...", "End of the circle...", None],
}


def img(name, height=1440):
    frame = cv2.imread(str(FIX / name))
    if height == 1440:
        return frame
    k = height / 1440
    return cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)


@pytest.fixture(scope="module")
def reader():
    return RumourReader()


def tracker(reader, height=1440):
    return RumoursTracker(RumoursDetector(height), reader)


def labels(highlights):
    return [h.label for h in highlights]


@pytest.mark.parametrize("name", [THREE, TWO])
@pytest.mark.parametrize("height", [900, 1080, 1440, 2160])
def test_rumours_are_read(reader, name, height):
    frame = img(name, height)
    loc = RumoursDetector(height).locate(frame)
    assert loc
    found = reader.read(panel_lines(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), loc))
    assert [r.en if r else None for r in found] == TEXTS[name]


def test_tiers_are_next_to_the_lines(reader):
    shown = tracker(reader).update(img(THREE))
    assert [(h.label, h.tone) for h in shown] == [("A", "A"), ("D", "D"), ("F", "F")]
    assert [round((h.tag[1] + h.tag[3]) / 2) for h in shown] == [493, 546, 605]
    assert all(2100 < h.tag[0] < h.tag[2] < 2185 for h in shown)


@pytest.mark.parametrize("language, medved, uhtred", [("en", "B · Medved", "Uhtred"), ("ru", "B · Медведь", "Утред")])
def test_bosses_are_named(reader, monkeypatch, language, medved, uhtred):
    by_text = {r.en: r for r in load_rumours()}
    monkeypatch.setattr(reader, "read", lambda lines: [by_text["End of the circle..."], by_text["Stardrinker..."], ""])
    shown = RumoursTracker(RumoursDetector(1440), reader, language).update(img(THREE))
    assert [(h.label, h.tone) for h in shown] == [(medved, "B"), (uhtred, "special")]


def test_a_boss_tag_never_covers_its_rumour():
    loc = PanelLocation(0, 0, 1.0, 1.0)
    assert loc.tag(0, 300)[0] == loc.tag(0, 372)[0] == 380
    assert loc.tag(0, 400)[0] == 408


def test_tags_follow_the_panel_and_disappear_with_it(reader):
    t = tracker(reader)
    frame = img(THREE)
    before = t.update(frame)
    assert t.update(frame, allow_search=False) is None
    after = t.update(np.roll(frame, (30, -40), (0, 1)), allow_search=False)
    assert [(b.tag[0] - a.tag[0], b.tag[1] - a.tag[1]) for a, b in zip(before, after)] == [(-40, 30)] * 3
    black = np.zeros_like(frame)
    assert t.update(black, allow_search=False) is None and not t.settled
    assert t.update(black, allow_search=False) == [] and not t.is_open


def test_another_island_in_the_same_place(reader):
    t = tracker(reader)
    frame = img(THREE)
    t.update(frame)
    frame[277:786, 1695:2217] = img(TWO)
    assert labels(t.update(frame, allow_search=False)) == ["A", "B · Medved"]


def test_an_unreadable_line_gets_a_question_mark_once_it_is_still(reader):
    t = tracker(reader)
    frame = img(THREE)
    line = frame[470:511, 1840:2080]
    frame[470:511, 1840:2080] = line[:, ::-1].copy()
    assert labels(t.update(frame)) == ["D", "F"] and not t.settled
    assert labels(t.update(frame, allow_search=False)) == ["?", "D", "F"] and t.settled


@pytest.mark.parametrize("name", [
    p.name for p in sorted(FIX.glob("*.png")) if not p.name.startswith("rumours_")])
def test_other_screens_have_no_rumours(name):
    assert RumoursDetector(1440).locate(img(name)) is None


@pytest.mark.parametrize("height", [900, 1080, 1440, 2160])
def test_the_world_map_is_noticed(height):
    frame = img(THREE, height)
    assert WorldMapDetector(frame.shape[1], frame.shape[0]).is_open(frame)


@pytest.mark.parametrize("name", [
    "closed_fullscreen_1440p.png", "open_with_inventory_1440p.png", "seer_1440p.png",
    "big_map/map_1440p.png", "big_map/before_1440p.png", "big_map/placed_1440p.png"])
def test_other_screens_are_not_the_world_map(name):
    frame = img(name)
    assert frame.shape[1] > 2500
    assert not WorldMapDetector(frame.shape[1], frame.shape[0]).is_open(frame)


def test_the_panel_is_searched_for_all_the_time_on_the_world_map(monkeypatch):
    import threading

    import ritual.pipeline as pl
    from ritual.capture import GameWindow
    from ritual.config import Settings

    monkeypatch.setattr(pl, "FULL_SEARCH_S", 60)
    with_panel = img(THREE)
    without = with_panel.copy()
    without[277:786, 1695:2217] = with_panel[300:809, 800:1322]
    h, w = without.shape[:2]
    on_map, shown = threading.Event(), threading.Event()

    class Screen:
        name = "fake"
        image = without

        def grab(self, region):
            x0, y0, x1, y1 = region
            if p.trackers[-1].map_open:
                on_map.set()
            return self.image[y0:y1, x0:x1].copy()

    class NoItems:
        groups = {}

    screen = Screen()
    p = pl.Pipeline(Settings(), screen, NoItems(), lambda: None, lambda hl, rec: shown.set(), lambda rect: None,
                    find_window=lambda title: GameWindow(1, title, (0, 0, w, h)))
    p.start()
    try:
        assert on_map.wait(5)
        screen.image = with_panel
        assert shown.wait(5)
    finally:
        p.stop()
        p.join(2)


def test_a_shared_word_does_not_count_against_a_rumour():
    fallen, drinker = "Упавшие звёзды...", "Пьющий звёзды..."
    assert difference(fallen, drinker) == pytest.approx(7 / 13)
    assert difference(fallen, "Сульфит!") == 1
    assert pick([(0.8, fallen), (0.75, drinker)]) == fallen
    assert pick([(0.8, fallen), (0.75, "Почти рай.")]) is None


def test_the_list_is_complete():
    rumours = load_rumours()
    assert len(rumours) == 20
    assert len({r.en for r in rumours}) == len({r.ru for r in rumours}) == len({r.island for r in rumours}) == 20
    assert {r.tier for r in rumours} <= set("SABCDF")


@pytest.mark.parametrize("enabled", [True, False])
def test_rumours_in_the_pipeline(enabled):
    import time

    import ritual.pipeline as pl
    from ritual.capture import GameWindow
    from ritual.config import Settings

    class Screen:
        name = "fake"

        def __init__(self, image):
            self.image = self.last = image
            self.sent = False

        def grab(self, region):
            if self.sent and self.image is self.last:
                return None
            self.last, self.sent = self.image, True
            x0, y0, x1, y1 = region
            return self.image[y0:y1, x0:x1].copy()

    class NoItems:
        groups = {}

    opened = img(THREE)
    closed = np.zeros_like(opened)
    h, w = closed.shape[:2]
    screen = Screen(opened)
    seen = []
    p = pl.Pipeline(Settings(poll_idle_hz=50, poll_open_hz=60, rumours=enabled), screen, NoItems(),
                    lambda: None, lambda hl, rec: seen.append((rec["module"], labels(hl))), lambda rect: None,
                    find_window=lambda title: GameWindow(1, title, (0, 0, w, h)))
    p.start()
    try:
        until = time.monotonic() + 5
        while not seen and time.monotonic() < until and enabled:
            time.sleep(0.05)
        screen.image = closed
        time.sleep(0.6)
    finally:
        p.stop()
        p.join(2)
    assert seen == ([("rumours", ["A", "D", "F"]), ("rumours", [])] if enabled else [])
