from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .ninja import EXCHANGE_TYPES, UNIQUE_TYPES, NinjaClient, PricedItem, http_get


RETRY_S = 60.0


@dataclass(frozen=True)
class Price:
    div: float
    listings: int | None = None


@dataclass
class PriceBook:
    league: str
    updated: float
    rates: dict[str, float]
    prices: dict[str, Price]

    @property
    def age_minutes(self) -> float:
        return (time.time() - self.updated) / 60

    def get(self, name: str) -> Price | None:
        return self.prices.get(name)

    @staticmethod
    def from_items(league: str, items: list[PricedItem], rates: dict[str, float]) -> "PriceBook":
        best: dict[str, PricedItem] = {}
        for it in items:
            cur = best.get(it.name)
            if cur is None or (it.listings or 0) > (cur.listings or 0):
                best[it.name] = it
        prices = {n: Price(it.price_div, it.listings) for n, it in best.items()}
        return PriceBook(league, time.time(), dict(rates), prices)

    @staticmethod
    def fetch(client: NinjaClient, league: str = "auto") -> "PriceBook":
        if league == "auto":
            league = client.current_league()
        items: list[PricedItem] = []
        rates: dict[str, float] = {}
        for t in EXCHANGE_TYPES:
            got, r = client.exchange(league, t)
            items += got
            rates = rates or r
        for t in UNIQUE_TYPES:
            items += client.uniques(league, t)
        return PriceBook.from_items(league, items, rates)

    def to_json(self) -> str:
        return json.dumps(
            {"league": self.league, "updated": self.updated, "rates": self.rates,
             "prices": {n: asdict(p) for n, p in self.prices.items()}},
            ensure_ascii=False,
        )

    @staticmethod
    def from_json(text: str) -> "PriceBook":
        d = json.loads(text)
        prices = {n: Price(float(p["div"]), p.get("listings")) for n, p in d["prices"].items()}
        return PriceBook(d["league"], float(d["updated"]), d["rates"], prices)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(self.to_json(), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def load(path: Path) -> "PriceBook | None":
        try:
            return PriceBook.from_json(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return None


def fetch_snapshot(url: str, timeout: float = 20.0) -> PriceBook:
    with http_get(url, timeout=timeout) as resp:
        return PriceBook.from_json(resp.read().decode("utf-8"))


class PriceUpdater:
    def __init__(
        self,
        fetch: Callable[[], PriceBook],
        cache_path: Path,
        interval_s: float,
        on_update: Callable[[PriceBook], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_start: Callable[[], None] | None = None,
    ):
        self._fetch = fetch
        self.cache_path = cache_path
        self.interval_s = interval_s
        self.on_update = on_update
        self.on_error = on_error
        self.on_start = on_start
        self.book: PriceBook | None = PriceBook.load(cache_path)
        self.last_error: str | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    def refresh_now(self) -> bool:
        if self.on_start:
            self.on_start()
        try:
            book = self._fetch()
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            if self.on_error:
                self.on_error(self.last_error)
            return False
        self.book = book
        self.last_error = None
        book.save(self.cache_path)
        if self.on_update:
            self.on_update(book)
        return True

    def _run(self) -> None:
        if self.book is None or self.book.age_minutes * 60 >= self.interval_s:
            self.refresh_now()
        while not self._stop.is_set():
            self._wake.wait(self.interval_s if self.book else min(RETRY_S, self.interval_s))
            self._wake.clear()
            if not self._stop.is_set():
                self.refresh_now()

    def refresh(self) -> None:
        self._wake.set()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="prices", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
