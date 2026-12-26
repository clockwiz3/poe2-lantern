from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..paths import ICON_DIR


@dataclass(frozen=True)
class IconEntry:
    key: str
    names: tuple[str, ...]
    kind: str
    category: str
    w: int
    h: int
    file: str


def footprint_from_url(url: str) -> tuple[int, int]:
    m = re.search(r"/gen/image/([A-Za-z0-9_\-=]+)/", url)
    if not m:
        return 1, 1
    raw = m.group(1)
    try:
        data = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except ValueError:
        return 1, 1
    params = next((p for p in data if isinstance(p, dict)), {}) if isinstance(data, list) else {}
    return int(params.get("w", 1)), int(params.get("h", 1))


def load_manifest(icon_dir: Path = ICON_DIR) -> list[IconEntry]:
    data = json.loads((icon_dir / "manifest.json").read_text(encoding="utf-8"))
    return [
        IconEntry(
            key=e["key"],
            names=tuple(e["names"]),
            kind=e["kind"],
            category=e["category"],
            w=e["w"],
            h=e["h"],
            file=e["file"],
        )
        for e in data["icons"]
    ]
