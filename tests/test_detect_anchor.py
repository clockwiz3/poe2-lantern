from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")

from ritual.detect import FavoursDetector

FIXTURES = Path(__file__).parent / "fixtures"

EXPECTED = {
    "closed_fullscreen_1440p.png": None,
    "options_ui.png": None,
    "open_with_inventory_1440p.png": (409, 355, 1251, 1057),
    "open_crop_roll1.png": (45, 234, 887, 936),
    "open_crop_roll2.png": (31, 119, 873, 821),
    "open_contaminated_defer_tooltip.png": (174, 314, 1016, 1016),
    "open_contaminated_selected.png": (127, 191, 969, 893),
    "open_crop_roll3.png": (20, 258, 862, 960),
}


def load(name):
    img = cv2.imread(str(FIXTURES / name))
    assert img is not None, name
    return img


@pytest.mark.parametrize("name,expected", EXPECTED.items())
def test_locate(name, expected):
    found = FavoursDetector().locate(load(name))
    if expected is None:
        assert found is None
    else:
        assert found is not None
        for got, want in zip(found.grid_rect(), expected):
            assert abs(got - want) <= 2


def test_local_check_misses_after_window_closes():
    det = FavoursDetector()
    assert det.locate(load("open_with_inventory_1440p.png")) is not None
    assert det.check_local(load("closed_fullscreen_1440p.png")) is None


def test_local_check_hits_in_same_place():
    det = FavoursDetector()
    img = load("open_with_inventory_1440p.png")
    first = det.locate(img)
    again = det.check_local(img)
    assert again is not None and again.reroll_xy == first.reroll_xy


@pytest.mark.parametrize("height,width", [(1080, 1920), (2160, 3840)])
def test_other_resolutions(height, width):
    img = cv2.resize(load("open_with_inventory_1440p.png"), (width, height), interpolation=cv2.INTER_AREA)
    found = FavoursDetector(client_height=height).locate(img)
    assert found is not None
    k = height / 1440
    assert abs(found.grid_x - 409 * k) <= 3 and abs(found.cell - 70.2 * k) < 0.1


def test_cell_rect_tiles_grid():
    found = FavoursDetector().locate(load("open_with_inventory_1440p.png"))
    assert found.cell_rect(0, 0)[:2] == found.grid_rect()[:2]
    assert found.cell_rect(11, 9)[2:] == found.grid_rect()[2:]
