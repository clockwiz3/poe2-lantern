import time
from pathlib import Path

import pytest

from ritual.config import ConfigError, Settings, load_settings
from ritual.prices import Price, PriceBook, PriceUpdater, PricedItem, format_price, value_item

RATES = {"exalted": 300.0, "chaos": 27.5}
ROOT = Path(__file__).resolve().parents[1]


def book(**prices) -> PriceBook:
    return PriceBook("Test", time.time(), RATES, {n: Price(*p) for n, p in prices.items()})


def test_example_config_loads():
    s = load_settings(ROOT / "config.example.yaml")
    assert s.highlight == (10.0, "chaos") and s.poll_open_hz == 30 and "Omen of Light" in s.watch


def test_unknown_config_key_is_an_error(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("treshold: 1\n")
    with pytest.raises(ConfigError, match="unknown"):
        load_settings(p)


def test_refresh_too_often_is_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("refresh_minutes: 1\n")
    with pytest.raises(ConfigError):
        load_settings(p)


@pytest.mark.parametrize(
    "div,mode,want",
    [(12.57, "auto", "13 div"), (3.55, "auto", "3.5 div"), (0.12, "auto", "36 ex"),
     (0.5, "chaos", "14 c"), (0.5, "div", "0.5 div")],
)
def test_format_price(div, mode, want):
    assert format_price(div, RATES, mode) == want


def test_value_item_threshold_and_watch():
    s = Settings(highlight=(1.0, "div"), watch=["Cheap Watched"])
    b = book(**{"Expensive": (5.0, None), "Cheap": (0.1, None), "Cheap Watched": (0.1, None)})
    assert value_item(("Expensive",), b, s).label == "5.0 div"
    assert value_item(("Cheap",), b, s) is None
    assert value_item(("Cheap Watched",), b, s).label == "30 ex"
    assert value_item(("Not In Book",), b, s) is None


def test_value_item_shared_icon_uses_cheapest_and_marks_it():
    s = Settings(highlight=(0.5, "div"))
    b = book(A=(8.0, 50), B=(2.0, 50))
    v = value_item(("A", "B"), b, s)
    assert v.name == "B" and v.label == "~2.0 div"


def test_value_item_few_listings_marked():
    s = Settings(highlight=(0.5, "div"), min_listings=3)
    v = value_item(("U",), book(U=(12.0, 1)), s)
    assert v.label == "~12 div"


def test_ignore_list():
    s = Settings(highlight=(0.1, "div"), ignore=["X"])
    assert value_item(("X",), book(X=(9.0, None)), s) is None


def test_from_items_keeps_variant_with_most_listings():
    items = [
        PricedItem("Uniq", "Helmet", 50.0, "", listings=2),
        PricedItem("Uniq", "Helmet", 1.5, "", listings=400),
    ]
    b = PriceBook.from_items("L", items, RATES)
    assert b.get("Uniq") == Price(1.5, 400)


def test_save_load_roundtrip(tmp_path):
    b = book(A=(1.25, 7), B=(0.5, None))
    b.save(tmp_path / "prices.json")
    again = PriceBook.load(tmp_path / "prices.json")
    assert again.prices == b.prices and again.rates == RATES


def test_updater_keeps_old_book_when_fetch_fails(tmp_path):
    cache = tmp_path / "prices.json"
    book(A=(1.0, None)).save(cache)

    def broken():
        raise OSError("offline")

    up = PriceUpdater(broken, cache, interval_s=3600)
    assert up.book is not None
    assert up.refresh_now() is False
    assert up.book.get("A") == Price(1.0, None) and "offline" in up.last_error


def test_updater_swaps_in_new_book(tmp_path):
    seen = []
    up = PriceUpdater(lambda: book(A=(2.0, None)), tmp_path / "p.json", 3600, on_update=seen.append)
    assert up.book is None and up.refresh_now()
    assert up.book.get("A").div == 2.0 and len(seen) == 1
    assert PriceBook.load(tmp_path / "p.json") is not None


@pytest.mark.parametrize(
    "text,want",
    [(0.5, (0.5, "div")), ("10 chaos", (10.0, "chaos")), ("5 ex", (5.0, "exalted")),
     ("2 div", (2.0, "div")), ("1.5", (1.5, "div")), ("10c", None), ("ten chaos", None)],
)
def test_parse_amount(text, want):
    from ritual.config.settings import parse_amount

    if want is None:
        with pytest.raises(ConfigError):
            parse_amount(text)
    else:
        assert parse_amount(text) == want


def test_threshold_in_chaos_uses_current_rate():
    s = Settings(highlight=(10.0, "chaos"))
    b = book(Above=(0.4, None), Below=(0.3, None))
    assert value_item(("Above",), b, s) is not None
    assert value_item(("Below",), b, s) is None


def test_old_highlight_div_key_still_works(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("thresholds:\n  highlight_div: 0.5\n")
    assert load_settings(p).highlight == (0.5, "div")


def test_show_in_screenshots_picks_window_capture(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("show_in_screenshots: true\n")
    assert load_settings(p).capture_backend == "window"
    p.write_text("show_in_screenshots: true\ncapture_backend: dxgi\n")
    with pytest.raises(ConfigError, match="window"):
        load_settings(p)
def test_old_config_with_colour_tiers_still_loads(tmp_path):
    from ritual.config import load_settings

    path = tmp_path / "config.yaml"
    path.write_text("thresholds:\n  highlight: 5 ex\n  tiers: [0.5 div, 2 div]\n", encoding="utf-8")
    assert load_settings(path).highlight == (5.0, "exalted")
