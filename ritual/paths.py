from __future__ import annotations

import os
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]

RESOURCES = Path(getattr(sys, "_MEIPASS", _REPO))
DATA = Path(os.environ.get("RITUAL_DATA_DIR") or _REPO)

ANCHOR_DIR = RESOURCES / "data" / "anchors"
RUMOUR_DIR = RESOURCES / "data" / "rumours"
CONFIG_FILE = DATA / "config.yaml"
ICON_DIR = DATA / "data" / "icons"
CACHE_DIR = DATA / "cache"
LOG_DIR = DATA / "logs"
ROUTE_IMAGE = DATA / "cache" / "route.jpg"
