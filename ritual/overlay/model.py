from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Highlight:
    rect: tuple[int, int, int, int]
    label: str
    name: str = ""
    price_only: bool = False
    tag: tuple[int, int, int, int] | None = None
    tone: str = ""
