from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..paths import RESOURCES
from .book import PriceBook
from .valuation import format_price

RECIPES_FILE = RESOURCES / "data" / "recipes.json"
KNOWN_SHARE = 0.6


@dataclass(frozen=True)
class Reward:
    name: str
    count: int


@dataclass(frozen=True)
class Offer:
    rewards: tuple[Reward, ...]
    low: float | None = None
    high: float | None = None
    label: str | None = None

    @property
    def title(self) -> str:
        titles = [r.name if r.count == 1 else f"{r.count}x {r.name}" for r in self.rewards]
        return titles[0] if len(titles) == 1 else f"{titles[0]} … {titles[-1]}"


class RecipeBook:
    def __init__(self, recipes: list[tuple[tuple[str, ...], Reward]]):
        self.by_runes: dict[tuple[str, ...], tuple[Reward, ...]] = {}
        for runes, reward in recipes:
            self.by_runes[runes] = (*self.by_runes.get(runes, ()), reward)

    @classmethod
    def load(cls, path: Path = RECIPES_FILE) -> RecipeBook:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls([(tuple(runes), Reward(name, count)) for runes, name, count in data["recipes"]])

    def find(self, runes: tuple[str | None, ...]) -> tuple[Reward, ...]:
        if None not in runes:
            return self.by_runes.get(runes, ())
        if sum(r is not None for r in runes) < max(2, KNOWN_SHARE * len(runes)):
            return ()
        fits = [rewards for recipe, rewards in self.by_runes.items()
                if len(recipe) == len(runes) and all(a in (None, b) for a, b in zip(runes, recipe))]
        return fits[0] if len(fits) == 1 else ()

    def offer(self, runes: tuple[str | None, ...], book: PriceBook | None, mode: str = "auto") -> Offer:
        rewards = self.find(runes)
        prices = [(book.get(r.name), r.count) for r in rewards] if book else []
        totals = sorted(p.div * count for p, count in prices if p is not None)
        if not totals:
            return Offer(rewards)
        low, high = (format_price(v, book.rates, mode) for v in (totals[0], totals[-1]))
        if low == high:
            label = low
        elif low.split()[-1] == high.split()[-1]:
            label = f"{low.split()[0]}-{high}"
        else:
            label = f"{low} - {high}"
        if len(totals) < len(prices):
            label = "~" + label
        return Offer(rewards, totals[0], totals[-1], label)
