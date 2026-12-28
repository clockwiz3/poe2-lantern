from .backends import BACKEND_NAMES, create_capture
from .base import Capture, Region
from .regions import scale_region
from .window import GameWindow, find_game_window, is_in_sight, make_dpi_aware

__all__ = [
    "BACKEND_NAMES",
    "Capture",
    "GameWindow",
    "Region",
    "create_capture",
    "find_game_window",
    "is_in_sight",
    "make_dpi_aware",
    "scale_region",
]
