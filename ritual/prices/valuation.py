from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings
from ..config.settings import amount_to_div
from .book import PriceBook


@dataclass(frozen=True)
class Valued:
    name: str
    div: float
    label: str


def format_price(div: float, rates: dict[str, float], mode: str = "auto") -> str:
    ex_rate = rates.get("exalted") or 0.0
    chaos_rate = rates.get("chaos") or 0.0
    if mode == "auto":
        mode = "div" if div >= 1 or not ex_rate else "ex"
    if mode == "ex" and ex_rate:
        return f"{div * ex_rate:.0f} ex"
    if mode == "chaos" and chaos_rate:
        return f"{div * chaos_rate:.0f} c"
    return f"{div:.1f} div" if div < 10 else f"{div:.0f} div"


def value_item(names: tuple[str, ...], book: PriceBook, s: Settings,
               any_price: bool = False) -> Valued | None:
    if any(n in s.ignore for n in names):
        return None
    priced = [(book.get(n), n) for n in names]
    priced = [(p, n) for p, n in priced if p is not None]
    if not priced:
        return None
    price, name = min(priced, key=lambda t: t[0].div)
    watched = any(n in s.watch for n in names)
    if not any_price and price.div < amount_to_div(s.highlight, book.rates) and not watched:
        return None
    label = format_price(price.div, book.rates, s.show_currency)
    shaky = price.listings is not None and price.listings < s.min_listings
    if shaky or len(names) > 1:
        label = "~" + label
    return Valued(name, price.div, label)
