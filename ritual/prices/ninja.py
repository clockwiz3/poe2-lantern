from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

BASE = "https://poe.ninja/poe2/api/economy"
USER_AGENT = "poe2-lantern/0.1 (+https://github.com/clockwiz3/poe2-lantern)"

EXCHANGE_TYPES = (
    "Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences",
    "SoulCores", "Idols", "Runes", "Ritual", "Expedition", "Delirium", "Breach",
    "Verisium", "Forgemarks",
)
UNIQUE_TYPES = (
    "UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks", "UniqueCharms",
    "UniqueJewels", "UniqueSanctumRelics", "UniqueTablets", "PrecursorTablets",
)


def ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def http_get(url: str, headers: dict[str, str] | None = None, timeout: float = 20.0):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


@dataclass(frozen=True)
class PricedItem:
    name: str
    category: str
    price_div: float
    icon_url: str
    base_type: str = ""
    listings: int | None = None


class NinjaClient:
    def __init__(self, cache_dir: Path | None = None, timeout: float = 20.0):
        self.cache_dir = cache_dir
        self.timeout = timeout

    def _get(self, path: str, params: dict[str, str] | None = None) -> dict | list:
        url = f"{BASE}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"Accept": "application/json"}
        cache = None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            safe = urllib.parse.quote(path + "_" + urllib.parse.urlencode(params or {}), safe="")
            cache = self.cache_dir / f"{safe}.json"
            if cache.exists():
                etag = json.loads(cache.read_text(encoding="utf-8")).get("etag")
                if etag:
                    headers["If-None-Match"] = etag
        try:
            with http_get(url, headers, self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if cache:
                    cache.write_text(
                        json.dumps({"etag": resp.headers.get("ETag"), "body": body}),
                        encoding="utf-8",
                    )
                return body
        except urllib.error.HTTPError as err:
            if err.code == 304 and cache:
                return json.loads(cache.read_text(encoding="utf-8"))["body"]
            raise

    def leagues(self) -> list[dict]:
        return self._get("leagues")

    def current_league(self) -> str:
        return self.leagues()[0]["id"]

    def exchange(self, league: str, type_: str) -> tuple[list[PricedItem], dict[str, float]]:
        data = self._get("exchange/current/overview", {"league": league, "type": type_})
        info = {i["id"]: i for i in data.get("items", [])}
        items = []
        for line in data.get("lines", []):
            meta = info.get(line["id"])
            if not meta:
                continue
            items.append(
                PricedItem(
                    name=meta["name"],
                    category=meta.get("category", type_),
                    price_div=float(line.get("primaryValue") or 0.0),
                    icon_url=meta.get("image", ""),
                )
            )
        return items, data.get("core", {}).get("rates", {})

    def uniques(self, league: str, type_: str) -> list[PricedItem]:
        data = self._get("stash/current/item/overview", {"league": league, "type": type_})
        return [
            PricedItem(
                name=line["name"],
                category=line.get("category", type_),
                price_div=float(line.get("primaryValue") or 0.0),
                icon_url=line.get("icon", ""),
                base_type=line.get("baseType", ""),
                listings=line.get("listingCount"),
            )
            for line in data.get("lines", [])
        ]
