from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
yaml = pytest.importorskip("yaml")

from ritual.detect import FavoursDetector
from ritual.detect.library import ICON_DIR

FIXTURES = Path(__file__).parent / "fixtures"
LABELLED = sorted(p.with_suffix(".png").name for p in FIXTURES.glob("open*.yaml"))

pytestmark = pytest.mark.skipif(
    not (ICON_DIR / "manifest.json").exists(),
    reason="icon library missing: run scripts/update_icons.py",
)


@pytest.fixture(scope="module")
def recognizer():
    from ritual.detect.items import ItemRecognizer

    return ItemRecognizer()


@pytest.mark.parametrize("name", LABELLED)
def test_labelled_items(name, recognizer):
    img = cv2.imread(str(FIXTURES / name))
    loc = FavoursDetector().locate(img)
    got = {(d.col, d.row): d for d in recognizer.recognise(img, loc)}
    expected = yaml.safe_load((FIXTURES / name).with_suffix(".yaml").read_text())["items"]
    for col, row, w, h, item in expected:
        d = got.get((col, row))
        assert d is not None, f"nothing at {col},{row}"
        assert (d.w, d.h) == (w, h), f"{col},{row}: {d.w}x{d.h}, want {w}x{h}"
        assert d.name == item, f"{col},{row}: {d.name}, want {item}"


@pytest.mark.parametrize("name", LABELLED)
def test_detections_do_not_overlap(name, recognizer):
    img = cv2.imread(str(FIXTURES / name))
    loc = FavoursDetector().locate(img)
    seen = set()
    for d in recognizer.recognise(img, loc):
        cells = {(d.col + i, d.row + j) for i in range(d.w) for j in range(d.h)}
        assert not cells & seen
        seen |= cells


def test_footprint_from_url():
    from ritual.detect.library import footprint_from_url

    url = (
        "https://web.poecdn.com/gen/image/WzI1LDE0LHsiZiI6IjJESXRlbXMvQXJtb3Vycy9Cb2R5QXJtb3Vy"
        "cy9VbmlxdWVzL1BpbGdyaW1zSW1hZ2UiLCJ3IjoyLCJoIjozLCJzY2FsZSI6MSwicmVhbG0iOiJwb2UyIn1d"
        "/69db95b9aa/PilgrimsImage.png"
    )
    assert footprint_from_url(url) == (2, 3)
    assert footprint_from_url("https://assets.poe.ninja/poe2/items/omen/x.webp") == (1, 1)


def test_greyed_out_items(recognizer):
    from ritual.detect.anchor import CELL_1440, FavoursLocation

    img = cv2.imread(str(FIXTURES / "greyed_grid.png"))
    loc = FavoursLocation((0, 0), 6, 5, CELL_1440, 1.0, cols=3)
    got = {(d.col, d.row): d.name for d in recognizer.recognise(img, loc)}
    assert got == {
        (1, 0): "Omen of Refreshment", (0, 1): "Cracklecreep", (1, 1): "Omen of Refreshment",
        (0, 2): "Ming's Heart", (0, 3): "Doedre's Tenure", (0, 5): "Grip of Winter",
        (0, 7): "Legionstride", (0, 9): "Omen of Greater Exaltation",
    }


def test_small_art_is_centred_not_stretched():
    import numpy as np

    from ritual.detect.items import fill_footprint

    square = np.full((94, 94, 4), 255, np.uint8)
    out = fill_footprint(square, 2, 3)
    assert out.shape == (141, 94, 4)
    assert out[:23, :, 3].max() == 0 and out[-24:, :, 3].max() == 0
    assert (out[23:117] == 255).all()
    bow = np.full((189, 47, 4), 255, np.uint8)
    assert fill_footprint(bow, 2, 4).shape[:2] == (189, 94)
    exact = np.full((141, 94, 4), 255, np.uint8)
    assert fill_footprint(exact, 2, 3) is exact


def crossbow_grid():
    from ritual.detect.anchor import CELL_1440, FavoursLocation

    img = cv2.imread(str(FIXTURES / "crossbow_grid.png"))
    return img, FavoursLocation((0, 0), 0, 0, CELL_1440, 1.0, cols=3, rows=4)


def test_nothing_is_matched_inside_an_unknown_item(recognizer, monkeypatch):
    from ritual.detect.items import ItemRecognizer

    img, loc = crossbow_grid()
    blind = ItemRecognizer()
    group = blind.groups[2, 4]
    for i, entry in enumerate(group.entries):
        if entry.names[0] == "Gatecrasher":
            for table in (group.M, group.colour, group.grey):
                table[i] = 0
            group.layouts = [group._layout(None)]
    got = [(d.col, d.row, d.w, d.h, d.name) for d in blind.recognise(img, loc)]
    assert got == [(0, 0, 1, 1, "Omen of Catalysing Exaltation"), (0, 1, 1, 3, "Sanguine Diviner"),
                   (1, 0, 2, 4, "?")]


def test_item_borders_are_read_from_the_corners(recognizer):
    img, loc = crossbow_grid()
    assert sorted(recognizer.outlines(img, loc, recognizer.occupancy(img, loc))) == [(0, 1, 1, 3), (1, 0, 2, 4)]
