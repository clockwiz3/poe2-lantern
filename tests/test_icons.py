import json

from ritual import icons
from ritual.icons import missing_icons, update_icons
from ritual.prices.ninja import PricedItem


def test_update_adds_new_items_and_keeps_unlisted_ones(tmp_path, monkeypatch):
    listed = [PricedItem("Old Omen", "Omen", 1.0, "https://x/old.webp")]

    class Client:
        def __init__(self, cache_dir=None):
            pass

        def exchange(self, league, type_):
            return listed, {}

        def uniques(self, league, type_):
            return []

    def download(url, dest):
        dest.write_bytes(b"x")
        return "new"

    monkeypatch.setattr(icons, "NinjaClient", Client)
    monkeypatch.setattr(icons, "download", download)
    monkeypatch.setattr(icons.time, "sleep", lambda s: None)
    out = tmp_path / "icons"
    update_icons("Test", out, quiet=True)
    assert missing_icons(["Old Omen", "New Omen"], out) == {"New Omen"}

    listed[:] = [PricedItem("New Omen", "Omen", 1.0, "https://x/new.webp")]
    update_icons("Test", out, quiet=True)
    assert missing_icons(["Old Omen", "New Omen"], out) == set()
    assert len(json.loads((out / "manifest.json").read_text())["icons"]) == 2
