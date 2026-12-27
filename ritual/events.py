from __future__ import annotations

import json
import sys
import threading
from typing import Callable

from .config import Settings
from .config.settings import amount_to_div
from .prices import PriceBook, format_price

enabled = False
_lock = threading.Lock()
_DEFERRED = " (deferred)"


def emit(event: str, **data) -> None:
    if not enabled:
        return
    line = json.dumps({"event": event, **data}, ensure_ascii=True)
    with _lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def listen(commands: dict[str, Callable[..., None]], on_eof: Callable[[], None]) -> None:
    def loop():
        for line in sys.stdin:
            name, _, data = line.strip().partition(" ")
            action = commands.get(name)
            if not action:
                continue
            try:
                action(*([json.loads(data)] if data else []))
            except (ValueError, TypeError) as exc:
                print(f"Bad command {name}: {exc}", file=sys.stderr, flush=True)
        on_eof()

    threading.Thread(target=loop, name="commands", daemon=True).start()


def roll_items(report: list[tuple[str, float | None, bool]], book: PriceBook | None,
               settings: Settings) -> list[dict]:
    rates = book.rates if book else {}
    threshold = amount_to_div(settings.highlight, rates)

    def reason(name: str, div: float | None, lit: bool, deferred: bool) -> str:
        if lit:
            return "threshold" if div is not None and div >= threshold else "always"
        if deferred:
            return "deferred"
        if name in settings.ignore:
            return "ignored"
        return "below" if div is not None else "unpriced"

    rows = []
    for name, div, lit in report:
        if name.startswith("? "):
            continue
        deferred = name.endswith(_DEFERRED)
        name = name.removesuffix(_DEFERRED)
        rows.append({
            "name": name,
            "div": div,
            "label": format_price(div, rates, settings.show_currency) if div is not None else None,
            "highlighted": lit,
            "reason": reason(name, div, lit, deferred),
        })
    rows.sort(key=lambda r: -1.0 if r["div"] is None else r["div"], reverse=True)
    return rows
