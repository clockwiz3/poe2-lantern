from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .paths import CACHE_DIR, CONFIG_FILE, ICON_DIR, LOG_DIR, ROUTE_IMAGE


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ritual", description="Ritual Favours overlay for PoE2")
    parser.add_argument("command", nargs="?", choices=("run", "icons", "check"), default="run")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE)
    parser.add_argument("--league", default=None, help="icons: league to download, default current")
    parser.add_argument("--replay", type=Path, default=None, metavar="IMAGE",
                        help="run: read this screenshot instead of the screen")
    parser.add_argument("--language", choices=("en", "ru"), default="en", help="language of the overlay")
    parser.add_argument("--json", action="store_true", help="JSON lines on stdout (used by the launcher)")
    parser.add_argument("--wealth", action="store_true", help="read gold and the currency stash tab when they are open")
    parser.add_argument("--no-latency-log", action="store_true")
    args = parser.parse_args(argv)

    from . import console, events
    from .config import ConfigError

    events.enabled = args.json
    console.enable_ansi()
    try:
        if args.command == "icons":
            from .icons import update_icons

            return 1 if update_icons(args.league) else 0
        if args.command == "check":
            return check()
        return run(args)
    except ConfigError as exc:
        events.emit("error", kind="config", message=str(exc))
        print(f"config.yaml: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        if not events.enabled:
            raise
        import traceback

        events.emit("error", kind="crash", message=f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1


def check() -> int:
    from PySide6.QtWidgets import QApplication

    from .capture import create_capture
    from .detect import FavoursDetector
    from .detect.combinations import CombinationsDetector, RuneReader
    from .detect.digits import StackDigits
    from .detect.rumours import RumourReader, RumoursDetector
    from .detect.stash import SLOTS_FILE, GoldReader
    from .prices.ninja import ssl_context
    from .prices.recipes import RecipeBook
    from .route import MapReader

    app = QApplication(sys.argv[:1])
    FavoursDetector(1440)
    CombinationsDetector(1440)
    RuneReader()
    RecipeBook.load()
    MapReader()
    StackDigits()
    RumoursDetector(1440)
    RumourReader()
    GoldReader()
    SLOTS_FILE.read_text(encoding="utf-8")
    ssl_context()
    if sys.platform == "win32":
        import dxcam
        import windows_capture

        create_capture("mss").close()
    print("ok")
    return 0


def run(args: argparse.Namespace) -> int:
    from . import console, events
    from .capture import create_capture
    from .config import load_settings

    settings = load_settings(args.config)
    settings.language = args.language
    if not (ICON_DIR / "manifest.json").exists():
        events.emit("error", kind="icons", message="icon library missing")
        print("The icon library is missing. Run first: python -m ritual icons", file=sys.stderr)
        return 3

    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication

    from .detect.items import ItemRecognizer
    from .icons import missing_icons, update_icons
    from .overlay.paint import warm_up
    from .overlay.opening import Opening
    from .overlay.window import OverlayWindow
    from .pipeline import LatencyLog, Pipeline
    from .prices import NinjaClient, PriceBook, PriceUpdater, fetch_snapshot
    from .route import RoutePlanner
    from .wealth import WealthWatcher

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    overlay = OverlayWindow(exclude_from_capture=not settings.show_in_screenshots)

    class Bridge(QObject):
        highlights = Signal(object, object)
        game_rect = Signal(object)
        combinations = Signal(object, object)
        quit = Signal()

    bridge = Bridge()
    bridge.quit.connect(app.quit)
    log = None if args.no_latency_log else LatencyLog(LOG_DIR / "latency.jsonl")
    pending: list[dict] = []

    opening = Opening()

    raised_at = [-60.0]

    def keep_in_front():
        if overlay.highlights and overlay.is_behind(pipeline.game_hwnd):
            overlay.bring_to_front()
            if time.monotonic() - raised_at[0] > 60:
                console.info("The overlay was behind the game window, moved it to the front")
            raised_at[0] = time.monotonic()

    def on_highlights(highlights, record):
        overlay.set_highlights(highlights)
        keep_in_front()
        pending.append(record)

    def on_painted():
        while pending:
            rec = pending.pop(0)
            rec["t_painted"] = time.perf_counter_ns()
            opening.painted(rec)
            if log:
                log.write(rec)

    def on_game_rect(client):
        if client is None:
            console.note("Game window not found (waiting for 'Path of Exile 2')")
            events.emit("game", found=False)
            overlay.hide()
        else:
            w, h = client[2] - client[0], client[3] - client[1]
            console.note(f"Game window found: {w}x{h} at {client[0]},{client[1]}")
            events.emit("game", found=True, width=w, height=h)
            overlay.follow_game(client)
            overlay.show()

    overlay.on_painted = on_painted
    bridge.highlights.connect(on_highlights)
    bridge.game_rect.connect(on_game_rect)

    if settings.price_source == "snapshot":
        fetch = lambda: fetch_snapshot(settings.snapshot_url)
    else:
        client = NinjaClient(cache_dir=CACHE_DIR / "ninja")
        fetch = lambda: PriceBook.fetch(client, settings.league)

    def send_prices(book, cached=False):
        events.emit("prices", cached=cached, count=len(book.prices), league=book.league,
                    updated=book.updated, rates=book.rates)

    def on_prices(book):
        console.note(f"Prices updated: {len(book.prices)} items, league {book.league}, "
                     f"1 div = {book.rates.get('exalted', 0):.0f} ex")
        send_prices(book)
        add_new_icons(book)

    recognizer = None
    tried_icons: set[str] = set()

    def add_new_icons(book):
        missing = missing_icons(book.prices) - tried_icons
        if not missing or recognizer is None:
            return
        tried_icons.update(missing)
        console.note(f"poe.ninja has {len(missing)} new items, downloading their icons")
        try:
            update_icons(book.league, quiet=True)
            recognizer.groups = ItemRecognizer().groups
        except Exception as exc:
            console.note(f"Could not download new icons: {type(exc).__name__}: {exc}")
            return
        console.note(f"New icons added: {len(missing - missing_icons(book.prices))}")

    def on_price_error(message):
        console.note(f"Could not update prices: {message}")
        events.emit("prices_error", message=message)

    prices = PriceUpdater(fetch, CACHE_DIR / "prices.json", settings.refresh_minutes * 60,
                          on_update=on_prices, on_error=on_price_error,
                          on_start=lambda: events.emit("prices_loading"))
    if prices.book and settings.league not in ("auto", prices.book.league):
        prices.book = None
    if prices.book:
        console.note(f"Cached prices: {len(prices.book.prices)} items, "
                     f"{prices.book.age_minutes:.0f} min old")
        send_prices(prices.book, cached=True)
    else:
        console.note("No cached prices yet, downloading from poe.ninja...")
    def on_report(reason, report, record):
        book = prices.book
        ms = (record["t_recognised"] - record["t_grab"]) / 1e6
        if not events.enabled:
            print("\n".join(console.format_report(
                reason, report, book.rates if book else {},
                console.format_threshold(settings.highlight, book.rates if book else {}),
                settings.show_currency, ms,
            )), flush=True)
        if reason == "closed":
            events.emit("closed")
        else:
            items = events.roll_items(report, book, settings)
            events.emit("roll", reason=reason, items=items, unknown=len(report) - len(items), ms=round(ms))
        if log and not record.get("overlay_changed"):
            log.write(dict(record))

    def on_combinations(rows, record):
        reason = record["reason"]
        ms = opening.wait_ms(record)
        if not events.enabled:
            print("\n".join(console.format_combinations(rows, ms)), flush=True)
        if rows:
            events.emit("combinations", reason=reason, ms=ms, rows=rows)
        else:
            events.emit("combinations_closed")
        if log and not record.get("overlay_changed"):
            log.write(dict(record))

    bridge.combinations.connect(on_combinations)
    t0 = time.perf_counter()
    warm_up()
    console.note(f"Fonts loaded in {(time.perf_counter() - t0) * 1000:.0f} ms")
    console.note("Loading icon library...")
    recognizer = ItemRecognizer()
    icons = sum(len(g.entries) for g in recognizer.groups.values())
    console.note(f"{icons} icons loaded")
    find_window = None
    if args.replay:
        from .capture.replay import ReplayCapture

        capture = ReplayCapture(args.replay)
        find_window = capture.find_window
    else:
        capture = create_capture(settings.capture_backend)
    console.info(f"Screen capture: {capture.name}")
    route = RoutePlanner(events.emit, ROUTE_IMAGE)

    def on_gold(amount):
        events.emit("gold", amount=amount)
        if not events.enabled:
            console.note(f"Gold: {amount}")

    def on_tab(items, unread, unknown):
        events.emit("stash", tab="currency", items=items, unread=unread, unknown=unknown)
        if not events.enabled:
            console.note(f"Currency tab: {sum(items.values())} items, {len(unread) + unknown} not read")

    pipeline = Pipeline(
        settings,
        capture,
        recognizer,
        lambda: prices.book,
        lambda h, rec: bridge.highlights.emit(h, rec),
        bridge.game_rect.emit,
        on_report=on_report,
        on_combinations=lambda reason, rows, record: bridge.combinations.emit(rows, record),
        find_window=find_window,
        on_snapshot=route.snapshot,
        wealth=WealthWatcher(recognizer, on_gold, on_tab) if args.wealth else None,
    )
    prices.start()
    pipeline.start()
    events.emit("ready", icons=icons)
    if events.enabled:
        events.listen({
            "quit": bridge.quit.emit, "refresh": prices.refresh, "snapshot": pipeline.request_snapshot,
            "route": route.plan, "route_reset": route.reset,
        }, on_eof=bridge.quit.emit)
    else:
        console.info("Running. Open the Favours window in game. Ctrl+C here to quit.")

    import signal

    from PySide6.QtCore import QTimer

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer()
    tick.start(250)
    tick.timeout.connect(keep_in_front)

    code = app.exec()
    pipeline.stop()
    prices.stop()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
