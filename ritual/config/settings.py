from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

BACKENDS = ("auto", "dxgi", "winrt", "mss", "window")
CURRENCY_MODES = ("auto", "div", "ex", "chaos")


class ConfigError(ValueError):
    pass


UNITS = {"div": "div", "divine": "div", "d": "div",
         "ex": "exalted", "exalted": "exalted", "exalt": "exalted",
         "c": "chaos", "chaos": "chaos"}


def parse_amount(value) -> tuple[float, str]:
    if isinstance(value, (int, float)):
        return float(value), "div"
    parts = str(value).strip().lower().split()
    try:
        number = float(parts[0])
        unit = UNITS[parts[1]] if len(parts) == 2 else ("div" if len(parts) == 1 else None)
    except (IndexError, ValueError, KeyError):
        unit = None
    if unit is None:
        raise ConfigError(f"cannot read price {value!r}: use e.g. 0.5, '0.5 div', '10 chaos', '5 ex'")
    return number, unit


def amount_to_div(amount: tuple[float, str], rates: dict[str, float]) -> float:
    number, unit = amount
    if unit == "div":
        return number
    rate = rates.get(unit) or 0.0
    return number / rate if rate else float("inf")


@dataclass
class Settings:
    league: str = "auto"
    price_source: str = "ninja"
    snapshot_url: str = ""
    refresh_minutes: float = 30
    highlight: tuple[float, str] = (10.0, "chaos")
    show_currency: str = "auto"
    watch: list[str] = field(default_factory=list)
    ignore: list[str] = field(default_factory=list)
    poll_idle_hz: float = 10
    poll_open_hz: float = 30
    capture_backend: str = "auto"
    show_in_screenshots: bool = False
    show_deferred: bool = False
    min_listings: int = 3
    expedition: bool = True
    rumours: bool = True
    expedition_currency: str = "auto"
    language: str = "en"

    def validate(self) -> "Settings":
        if self.price_source not in ("ninja", "snapshot"):
            raise ConfigError("price_source must be 'ninja' or 'snapshot'")
        if self.price_source == "snapshot" and not self.snapshot_url:
            raise ConfigError("price_source 'snapshot' needs snapshot_url")
        if self.refresh_minutes < 5:
            raise ConfigError("refresh_minutes must be at least 5 (poe.ninja updates hourly)")
        if self.highlight[0] < 0:
            raise ConfigError("thresholds.highlight must be >= 0")
        if self.show_currency not in CURRENCY_MODES:
            raise ConfigError(f"show_currency must be one of {CURRENCY_MODES}")
        if self.expedition_currency not in CURRENCY_MODES:
            raise ConfigError(f"expedition.show_currency must be one of {CURRENCY_MODES}")
        if self.capture_backend not in BACKENDS:
            raise ConfigError(f"capture_backend must be one of {BACKENDS}")
        if self.show_in_screenshots:
            if self.capture_backend == "auto":
                self.capture_backend = "window"
            elif self.capture_backend != "window":
                raise ConfigError(
                    "show_in_screenshots needs capture_backend 'window' (or 'auto'): "
                    "a desktop capture would see the overlay's own outlines"
                )
        if not (1 <= self.poll_idle_hz <= 60 and 1 <= self.poll_open_hz <= 120):
            raise ConfigError("poll_hz values are out of range")
        return self


def load_settings(path: Path | None) -> Settings:
    if path is None or not path.exists():
        return Settings().validate()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    s = Settings()
    known = {"league", "price_source", "snapshot_url", "refresh_minutes", "show_currency",
             "watch", "ignore", "capture_backend", "min_listings", "thresholds", "poll_hz",
             "show_in_screenshots", "show_deferred", "expedition"}
    unknown = set(raw) - known
    if unknown:
        raise ConfigError(f"unknown config keys: {sorted(unknown)}")
    unknown = set(raw.get("thresholds") or {}) - {"highlight", "highlight_div", "tiers"}
    if unknown:
        raise ConfigError(f"unknown thresholds keys: {sorted(unknown)}")
    for key in ("league", "price_source", "snapshot_url", "show_currency", "capture_backend"):
        if key in raw:
            setattr(s, key, str(raw[key]))
    if "refresh_minutes" in raw:
        s.refresh_minutes = float(raw["refresh_minutes"])
    for key in ("show_in_screenshots", "show_deferred"):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise ConfigError(f"{key} must be true or false")
            setattr(s, key, raw[key])
    if "min_listings" in raw:
        s.min_listings = int(raw["min_listings"])
    s.watch = [str(x) for x in raw.get("watch") or []]
    s.ignore = [str(x) for x in raw.get("ignore") or []]
    th = raw.get("thresholds") or {}
    if "highlight" in th and "highlight_div" in th:
        raise ConfigError("thresholds: keep only one of highlight / highlight_div")
    if "highlight" in th:
        s.highlight = parse_amount(th["highlight"])
    if "highlight_div" in th:
        s.highlight = (float(th["highlight_div"]), "div")
    expedition = raw.get("expedition") or {}
    if not isinstance(expedition, dict):
        raise ConfigError("expedition must have the keys enabled, rumours and show_currency")
    unknown = set(expedition) - {"enabled", "rumours", "show_currency"}
    if unknown:
        raise ConfigError(f"unknown expedition keys: {sorted(unknown)}")
    s.expedition = expedition.get("enabled", True)
    if not isinstance(s.expedition, bool):
        raise ConfigError("expedition.enabled must be true or false")
    s.rumours = expedition.get("rumours", True)
    if not isinstance(s.rumours, bool):
        raise ConfigError("expedition.rumours must be true or false")
    s.expedition_currency = str(expedition.get("show_currency", "auto"))
    hz = raw.get("poll_hz") or {}
    s.poll_idle_hz = float(hz.get("idle", s.poll_idle_hz))
    s.poll_open_hz = float(hz.get("open", s.poll_open_hz))
    return s.validate()
