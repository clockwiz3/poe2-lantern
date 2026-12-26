from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
yaml = pytest.importorskip("yaml")

from ritual.detect import FavoursDetector
from ritual.detect.library import ICON_DIR

FIXTURES = Path(__file__).parent / "fixtures"
LABELLED = sorted(p.with_suffix(".png").name for p in FIXTURES.glob("open*.yaml"))
HEIGHTS = [768, 800, 900, 1050, 1080, 1200, 1600, 2160]
SCREENS = [
    (1920, 1080, 1080), (3840, 2160, 2160),
    (2560, 1080, 1080), (3440, 1440, 1440), (3840, 1600, 1600), (5120, 1440, 1440),
    (1280, 800, 800), (1920, 1200, 1200), (2560, 1600, 1600),
    (1280, 800, 720), (1920, 1200, 1080), (2560, 1600, 1440), (1600, 1200, 900),
]

needs_icons = pytest.mark.skipif(
    not (ICON_DIR / "manifest.json").exists(),
    reason="icon library missing: run scripts/update_icons.py",
)


def screen(width: int, height: int, ui_height: int, left: float):
    img = cv2.imread(str(FIXTURES / "open_with_inventory_1440p.png"))
    k = ui_height / 1440
    ui = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)[:height, :]
    window = ui[:, : round(1300 * k)]
    canvas = np.zeros((height, width, 3), np.uint8)
    x = round((width - window.shape[1]) * left)
    y = (height - window.shape[0]) // 2
    canvas[y : y + window.shape[0], x : x + window.shape[1]] = window
    return canvas, x, y, k


@pytest.mark.parametrize("left", [0.0, 0.5])
@pytest.mark.parametrize("width,height,ui_height", SCREENS)
def test_window_found_on_screen(width, height, ui_height, left):
    frame, x, y, k = screen(width, height, ui_height, left)
    detector = FavoursDetector.for_client(width, height)
    loc = detector.locate(frame)
    assert loc is not None
    assert detector.scale == pytest.approx(ui_height / 1440)
    want = [x + 409 * k, y + 355 * k, x + 1251 * k, y + 1057 * k]
    assert np.abs(np.array(loc.grid_rect()) - want).max() <= 2.5
    assert detector.check_local(frame) is not None


@pytest.fixture(scope="module")
def recognizer():
    from ritual.detect.items import ItemRecognizer

    return ItemRecognizer()


@needs_icons
@pytest.mark.parametrize("name", LABELLED)
@pytest.mark.parametrize("height", HEIGHTS)
def test_items_at_height(height, name, recognizer):
    k = height / 1440
    img = cv2.imread(str(FIXTURES / name))
    img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    loc = FavoursDetector(height).locate(img)
    got = {(d.col, d.row, d.w, d.h): d.name for d in recognizer.recognise(img, loc)}
    expected = yaml.safe_load((FIXTURES / name).with_suffix(".yaml").read_text())["items"]
    assert {(c, r, w, h): item for c, r, w, h, item in expected}.items() <= got.items()


@needs_icons
@pytest.mark.parametrize("name,deferred", [("real_1080p", 7), ("real_1080p_original", 4)])
def test_real_1080p_screen(name, deferred, recognizer):
    img = cv2.imread(str(FIXTURES / f"{name}.png"))
    labels = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text(encoding="utf-8"))
    loc = FavoursDetector(labels["height"]).locate(img)
    found = recognizer.recognise(img, loc)
    assert [[d.col, d.row, d.w, d.h, d.name] for d in found] == labels["items"]
    assert [d.row for d in found if recognizer.is_deferred(img, loc, d)] == list(range(deferred))
