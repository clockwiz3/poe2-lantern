from __future__ import annotations

import os
import sys
import time

from . import events
from .prices import format_price

_COLOUR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def enable_ansi() -> None:
    global _COLOUR
    if sys.platform != "win32" or not _COLOUR:
        return
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        handle = k32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(handle, ctypes.byref(mode)):
            k32.SetConsoleMode(handle, mode.value | 0x0004)
    except OSError:
        _COLOUR = False


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOUR else text


def stamp() -> str:
    if events.enabled:
        return ""
    return _c(time.strftime("[%H:%M:%S]"), "2")


def say(text: str) -> None:
    if events.enabled:
        events.emit("log", text=text.strip())
    else:
        print(text, flush=True)


def note(msg: str) -> None:
    if not events.enabled:
        info(msg)


def info(msg: str) -> None:
    say(msg if events.enabled else f"{stamp()} {msg}")


def format_threshold(amount: tuple[float, str], rates: dict[str, float]) -> str:
    number, unit = amount
    text = f"{number:g} {unit}"
    if unit != "div" and rates.get(unit):
        text += f" = {number / rates[unit]:.2g} div"
    return text


def format_report(reason, report, rates, threshold, mode, ms, top=6) -> list[str]:
    if reason == "closed":
        return [f"{stamp()} Favours closed"]
    known = [r for r in report if r[1] is not None]
    unknown = [r for r in report if r[1] is None]
    hl = sum(1 for r in report if r[2])
    title = {"opened": "Favours opened", "reroll": "Reroll", "change": "Window changed",
             "prices": "New prices"}.get(reason, reason)
    head = (
        f"{stamp()} {_c(title, '1')}: {len(report)} items, "
        + _c(f"{hl} highlighted", "1;33" if hl else "2")
        + f" (>= {threshold})  {ms:.0f} ms"
    )
    lines = [head]
    known.sort(key=lambda r: r[1], reverse=True)
    for name, div, lit in known[:top]:
        price = format_price(div, rates, mode).rjust(9)
        mark = _c("*", "1;33") if lit else " "
        lines.append(f"    {mark} {_c(price, '1;33') if lit else price}  {name}")
    if len(known) > top:
        lines.append(f"      ... {len(known) - top} cheaper")
    if unknown:
        lines.append(_c(f"      {len(unknown)} not recognised (no matching icon)", "2"))
    return lines


def format_combinations(rows: list[dict], ms: float) -> list[str]:
    if not rows:
        return [f"{stamp()} Runeshape Combinations closed"]
    lines = [f"{stamp()} {_c('Runeshape Combinations', '1')}: {len(rows)} rows  {ms:.0f} ms"]
    for row in sorted(rows, key=lambda r: -1.0 if r["div"] is None else r["div"], reverse=True):
        mark, colour = ("*", "1;33") if row["best"] else (" ", "0")
        name = row["name"] or "unknown: " + " ".join(r or "?" for r in row["runes"])
        lines.append(f"    {mark} {_c((row['label'] or 'no price').rjust(12), colour)}  {name}")
    return lines
