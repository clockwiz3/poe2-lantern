import time
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from ritual.config import Settings
from ritual.config.settings import ConfigError, load_settings
from ritual.detect.combinations import CombinationsDetector, RuneReader
from ritual.expedition import ExpeditionTracker
from ritual.overlay.opening import Opening
from ritual.prices import Price, PriceBook
from ritual.prices.recipes import RecipeBook, Reward

FIX = Path(__file__).parent / "fixtures"
ENGLISH = [
    "Adaptive Sky Oath Rage Earth Power Tempest Life Volcanic",
    "Adaptive Life Soul Stone Bond Oath Power Death Toxic",
    "Adaptive Death Opulent Tempest Time Life Moon Cold",
    "Adaptive Time Opulent Fire Time Vision Bloodletting Rebirth",
    "Adaptive Rebirth Moon Toxic Power Oath",
    "Adaptive Celestial Oath Power Opulent Celestial",
    "Adaptive Life Earth Power Opulent Oath",
]
RUSSIAN = [
    "Adaptive Death Sky Oath Celestial",
    "Adaptive Time Sky Tidal Rebirth",
    "Adaptive Oath Death Rebirth Tempest",
    "Adaptive Rebirth Time Arcane Electrocuting",
    "Adaptive Opulent Death Tempest Tidal",
    "Adaptive Rebirth Soul Fire",
    "Adaptive Oath Fire Rebirth",
    "Adaptive Moon Tidal Electrocuting",
    "Adaptive Moon Soul Cyclonic",
    "Adaptive Rebirth Prismatic",
    "Adaptive Tidal Bloodletting",
]
RATES = {"exalted": 300.0, "chaos": 25.0}
PRICES = {
    "Perfect Chaos Orb": Price(2.2), "Perfect Exalted Orb": Price(2.1),
    "Perfect Orb of Transmutation": Price(0.06), "Perfect Orb of Augmentation": Price(0.2),
    "Sovereign Alloy": Price(0.16), "Chaos Orb": Price(0.04), "Exalted Orb": Price(1 / 300),
    "Orb of Alchemy": Price(0.0033), "Swift Alloy": Price(0.015),
}


def img(name):
    return cv2.imread(str(FIX / name))


def runes(text):
    return tuple(None if r == "?" else r for r in text.split())


@pytest.fixture(scope="module")
def reader():
    return RuneReader()


@pytest.fixture
def book():
    return PriceBook("Test", time.time(), RATES, PRICES)


def tracker(reader, book, height=1440, **settings):
    return ExpeditionTracker(CombinationsDetector(height), reader, RecipeBook.load(),
                             Settings(**settings), lambda: book)


def read(reader, frame, height):
    loc = CombinationsDetector(height).check_local(frame)
    return [r.runes for r in reader.read(reader.view(frame, loc))]


@pytest.mark.parametrize("height", [768, 900, 1080, 1200, 1440, 2160])
def test_english_rows_at_height(reader, height):
    k = height / 1440
    frame = cv2.resize(img("combinations_en_1440p.png"), None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    assert read(reader, frame, height) == [runes(r) for r in ENGLISH]


def test_russian_rows(reader):
    got = read(reader, img("combinations_ru_1080p.png"), 1080)
    want = [runes(r) for r in RUSSIAN]
    assert len(got) == len(want)
    for a, b in zip(got, want):
        assert len(a) == len(b) and all(x == y for x, y in zip(a, b) if y)


@pytest.mark.parametrize("name", ["closed_fullscreen_1440p.png", "open_with_inventory_1440p.png"])
def test_other_screens_are_not_the_list(name):
    assert CombinationsDetector().check_local(img(name)) is None
    assert CombinationsDetector().locate(img(name)) is None


def test_two_rows(reader, book):
    t = tracker(reader, book)
    frame = img("combinations_two_1440p.png")
    assert len(t.update(frame)) == 2
    t.update(frame)
    assert [r["name"] for r in t.report] == ["Greater Jeweller's Orb", "2x Chaos Orb"]


def test_wait_is_counted_from_the_last_look_without_the_list():
    opening = Opening()
    record = {"module": "expedition", "reason": "opened", "t_absent": 1_000_000, "t_painted": 151_000_000}
    opening.painted(record)
    opening.painted({**record, "t_painted": 900_000_000})
    assert opening.wait_ms(record) == 150
    assert opening.wait_ms({**record, "t_absent": time.perf_counter_ns() - 80_000_000}) >= 80


def test_list_is_found_away_from_its_usual_place(reader):
    frame = np.zeros((1600, 2560, 3), np.uint8)
    frame[80:1520, 40:1040] = img("combinations_en_1440p.png")
    detector = CombinationsDetector.for_client(2560, 1600)
    assert detector.check_local(frame) is None
    loc = detector.locate(frame)
    assert (loc.x, loc.y, loc.scale) == (600, 208, 1.0)
    assert detector.check_local(frame) is not None


@pytest.mark.parametrize("name,height,rows", [("combinations_en_1440p.png", 1440, ENGLISH),
                                              ("combinations_ru_1080p.png", 1080, RUSSIAN)])
def test_a_rune_without_a_picture_is_a_gap_not_a_shorter_row(name, height, rows):
    frame = img(name)
    known = {r for row in rows for r in row.split()} - {"?", "Adaptive"}
    for missing in sorted(known):
        reader = RuneReader()
        keep = [i for i, n in enumerate(reader.names) if n != missing]
        reader.names = [reader.names[i] for i in keep]
        reader.library = reader.library[keep]
        got = read(reader, frame, height)
        assert [len(r) for r in got] == [len(r.split()) for r in rows], missing
        for a, b in zip(got, rows):
            assert all(x == y for x, y in zip(a, b.split()) if x and y != "?"), missing


def test_prices_and_best_row(reader, book):
    t = tracker(reader, book)
    frame = img("combinations_en_1440p.png")
    shown = t.update(frame)
    assert [h.label for h in shown] == ["6.6 div", "6.3 div", "54 ex", "180 ex", "48 ex", "2.2 div", "2.1 div"]
    assert [h.price_only for h in shown] == [False] + [True] * 6
    assert shown[0].rect == (66, 199, 726, 304)
    assert all(h.tag[0] >= 726 and h.tag[2] <= 792 for h in shown)
    assert t.report == []
    assert t.update(frame) is None and t.fresh
    assert [r["name"] for r in t.report][:2] == ["3x Perfect Chaos Orb", "3x Perfect Exalted Orb"]
    assert t.update(frame) is None
    black = np.zeros_like(frame)
    assert t.update(black) is None and t.update(black) is None
    assert t.update(black) == [] and t.report == [] and not t.is_open


@pytest.mark.parametrize("language,text", [("en", "no price"), ("ru", "без цены")])
def test_reward_without_a_price(reader, book, language, text):
    t = tracker(reader, book, 1080, language=language)
    frame = img("combinations_ru_1080p.png")
    t.update(frame)
    t.update(frame)
    assert {h.name: h.label for h in t.shown}["5x Random Currency"] == text
    assert [h.name for h in t.shown if not h.price_only] == ["Perfect Orb of Augmentation"]


def test_prices_arrive_while_the_list_is_open(reader, book):
    t = tracker(reader, book)
    current = [None]
    t.prices = lambda: current[0]
    frame = img("combinations_en_1440p.png")
    t.update(frame)
    t.update(frame)
    assert {h.label for h in t.shown} == {"no price"}
    current[0] = book
    assert t.update(frame)[0].label == "6.6 div" and t.timings.reason == "prices"


def test_outline_goes_around_a_short_row(reader, book):
    t = tracker(reader, book, 1080)
    frame = img("combinations_ru_1080p.png")
    t.update(frame)
    t.update(frame)
    _, top, _, bottom = next(h.rect for h in t.shown if not h.price_only)
    paper = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)[top - 6 : bottom + 6, 330:380].mean(1) > 125
    inside = np.flatnonzero(paper[6:-6]) + top
    assert 2 <= inside[0] - top <= 5 and 2 <= bottom - inside[-1] <= 5


class LongList:
    def __init__(self, rows):
        self.base = img("combinations_en_1440p.png")
        tiles = {}
        for r, row in enumerate(ENGLISH):
            for c, name in enumerate(row.split()):
                tiles.setdefault((name, c == 0), self.base[200 + 108 * r : 252 + 108 * r, 74 + 54 * c : 128 + 54 * c])
        strip = np.repeat(self.base[196:304, 640:641], 660, axis=1)
        self.sheet = np.concatenate([strip] * len(rows))
        for r, row in enumerate(rows):
            for c, name in enumerate(row.split()):
                tile = tiles.get((name, c == 0))
                if tile is None:
                    tile = tiles[name, True]
                self.sheet[108 * r + 4 : 108 * r + 56, 8 + 54 * c : 62 + 54 * c] = tile

    def at(self, scroll):
        frame = self.base.copy()
        part = self.sheet[scroll : scroll + 722]
        frame[196:918, 66:726] = self.sheet[60, 640]
        frame[196 : 196 + len(part), 66:726] = part
        return frame


LONG = ENGLISH[4:5] + ENGLISH[2:4] + ENGLISH[5:7] + [
    "Adaptive Oath Fire Rebirth", "Adaptive Oath Death Rebirth Tempest", "Adaptive Death Sky Oath Celestial",
    "Adaptive Rebirth Soul Fire", ENGLISH[0], ENGLISH[1]]


def test_scrolling_keeps_labels_and_remembers_the_best_row(reader, book):
    screen = LongList(LONG)
    t = tracker(reader, book)
    end = len(screen.sheet) - 722
    path = list(range(0, end, 37)) + [end, end] + list(range(end, 0, -53)) + [0, 0]
    for scroll in path:
        t.update(screen.at(scroll))
        for h in t.shown:
            if h.name and not h.label.startswith(("↑", "↓")):
                row = ((h.tag[1] + h.tag[3]) / 2 - 196 + scroll) / 108
                want = t.recipes.find(runes(LONG[int(row)]))[0]
                assert h.name.endswith(want.name), (scroll, row)
    assert len(t.report) == len(LONG)
    best = [h for h in t.shown if not h.price_only]
    assert [h.label for h in best] == ["↓ 6.6 div"] and best[0].tag[1] > 918


def test_another_list_replaces_the_old_one(reader, book):
    t = tracker(reader, book)
    first, second = LongList(ENGLISH), LongList(LONG[5:9])
    for frame in [first.at(0)] * 2 + [second.at(0)] * 4:
        t.update(frame)
    assert [r["runes"] for r in t.report] == [r.split() for r in LONG[5:9]]


def test_mouse_cursor_over_a_rune_keeps_the_price(reader, book):
    t = tracker(reader, book)
    frame = img("combinations_en_1440p.png")
    first = t.update(frame)
    t.update(frame)
    covered = frame.copy()
    cv2.fillPoly(covered, [np.array([(150, 215), (188, 231), (166, 255)])], (235, 225, 215))
    for _ in range(3):
        t.update(covered)
        assert t.shown == first


def tooltip(frame, x0, y0, x1, y1):
    out = frame.copy()
    out[y0:y1, x0:x1] = (18, 14, 12)
    for y in range(y0 + 12, y1 - 20, 30):
        cv2.putText(out, "Stack Size: 1 / 20", (x0 + 20, y + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (150, 190, 200), 2)
    return out


@pytest.mark.parametrize("box", [(540, 60, 1000, 420), (100, 860, 700, 1010), (150, 200, 600, 600),
                                 (60, 190, 1000, 540)])
def test_tooltip_keeps_the_prices(reader, book, box):
    t = tracker(reader, book)
    frame = img("combinations_en_1440p.png")
    t.update(frame)
    t.update(frame)
    first = t.shown
    labels = {(h.name, h.label) for h in first}
    for shot in [tooltip(frame, *box)] * 8 + [frame] * 4:
        t.update(shot)
        assert t.is_open and {(h.name, h.label) for h in t.shown} == labels
    assert t.shown == first and t.settled


@pytest.mark.parametrize("box", [(540, 60, 1000, 420), (100, 860, 700, 1010)])
def test_list_opens_under_a_tooltip(reader, book, box):
    t = tracker(reader, book)
    frame = img("combinations_en_1440p.png")
    t.update(tooltip(frame, *box))
    assert t.is_open and (t.loc.x, t.loc.y) == (560, 128)
    assert "2.2 div" in [h.label for h in t.shown]


@pytest.mark.parametrize("name", ["closed_fullscreen_1440p.png", "open_with_inventory_1440p.png"])
def test_other_screens_do_not_open_the_list(reader, book, name):
    t = tracker(reader, book)
    assert t.update(img(name)) is None and not t.is_open


def test_flickering_picture_does_not_shake_the_prices(reader, book):
    t = tracker(reader, book, 1080)
    frame = img("combinations_ru_1080p.png")
    rng = np.random.default_rng(1)
    for _ in range(3):
        t.update(frame)
    first = t.shown
    for _ in range(25):
        noise = rng.normal(0, 9, frame.shape)
        shot = np.clip(frame * rng.uniform(0.85, 1.1) + noise, 0, 255).astype(np.uint8)
        t.update(np.roll(shot, int(rng.integers(0, 2)), axis=0))
        assert [(h.label, h.price_only) for h in t.shown] == [(h.label, h.price_only) for h in first]
        assert all(abs(a.tag[1] - b.tag[1]) <= 1 for a, b in zip(t.shown, first))
    assert len(t.report) == len(RUSSIAN)


def test_one_wrong_rune_does_not_drop_the_list(reader, book):
    t = tracker(reader, book)
    frame = img("combinations_en_1440p.png")
    for _ in range(3):
        t.update(frame)
    first = t.shown
    wrong = frame.copy()
    wrong[200:252, 128:182] = frame[200:252, 182:236]
    t.update(wrong)
    assert t.shown == first and len(t.seen) == len(ENGLISH)


def test_recipe_lookup():
    recipes = RecipeBook([(("A", "B", "C"), Reward("One", 1)), (("A", "B", "D"), Reward("Two", 2)),
                          (("A", "E", "F"), Reward("Low", 1)), (("A", "E", "F"), Reward("High", 1))])
    assert recipes.find(("A", None, "D")) == (Reward("Two", 2),)
    assert recipes.find(("A", "B", None)) == ()
    assert recipes.find(("A", None, None)) == ()
    assert recipes.find(("A", "C", "D")) == ()
    book = PriceBook("T", 0, RATES, {"Two": Price(1.0), "Low": Price(0.1), "High": Price(2.0)})
    assert recipes.offer(("A", "B", "D"), book).label == "2.0 div"
    ranged = recipes.offer(("A", "E", "F"), book)
    assert (ranged.label, ranged.low, ranged.high) == ("30 ex - 2.0 div", 0.1, 2.0)
    assert recipes.offer(("A", "B", "C"), book).label is None


def test_recipes_are_sound(reader):
    recipes = RecipeBook.load().by_runes
    assert all(2 <= len(r) <= 10 for r in recipes)
    assert all(reward.count > 0 for rewards in recipes.values() for reward in rewards)
    assert set(reader.names) <= {rune for r in recipes for rune in r} | {"Adaptive"}
    assert {r.name for r in recipes["Vision", "Protective"]} == {"Rebirth Rune", "Vision Rune"}


def test_settings(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("expedition:\n  enabled: false\n  show_currency: chaos\n")
    s = load_settings(path)
    assert (s.expedition, s.expedition_currency) == (False, "chaos")
    path.write_text("league: auto\n")
    assert load_settings(path).expedition is True
    path.write_text("expedition:\n  enabled: maybe\n")
    with pytest.raises(ConfigError):
        load_settings(path)
