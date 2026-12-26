from __future__ import annotations

import hashlib
import json
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

from . import events
from .console import say as console_say
from .detect.library import ICON_DIR, footprint_from_url, load_manifest
from .prices.ninja import (
    EXCHANGE_TYPES,
    UNIQUE_TYPES,
    NinjaClient,
    http_get,
)


GIVE_UP_AFTER = 8


def progress(done: int, total: int, failed: int) -> None:
    if events.enabled:
        if done % 10 == 0 or done == total:
            events.emit("icons_progress", done=done, total=total, failed=failed)
    elif sys.stdout.isatty():
        width = 30
        filled = width * done // total
        bar = "#" * filled + "-" * (width - filled)
        print(f"\r  [{bar}] {done}/{total}  failed: {failed}", end="", flush=True)
    elif done % 100 == 0 or done == total:
        print(f"  icons {done}/{total}, failed {failed}", flush=True)


def icon_key(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def download(url: str, dest: Path) -> str:
    if dest.exists() and dest.stat().st_size > 0:
        return "cached"
    try:
        with http_get(url, timeout=15) as resp:
            data = resp.read()
    except Exception as exc:
        return f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return "new"


def missing_icons(names, out: Path = ICON_DIR) -> set[str]:
    known = {n for e in load_manifest(out) for n in e.names}
    return set(names) - known


def update_icons(league: str | None = None, out: Path = ICON_DIR, quiet: bool = False) -> int:
    say = (lambda *_: None) if quiet else console_say
    client = NinjaClient(cache_dir=out.parent / "ninja_cache")
    league = league or client.current_league()
    say(f"League: {league}")
    say("Fetching item lists from poe.ninja...")

    by_url: dict[str, dict] = {}

    def add(item, kind: str) -> None:
        if not item.icon_url:
            return
        entry = by_url.setdefault(
            item.icon_url,
            {"names": [], "kind": kind, "category": item.category, "url": item.icon_url},
        )
        if item.name not in entry["names"]:
            entry["names"].append(item.name)

    for type_ in EXCHANGE_TYPES:
        items, _ = client.exchange(league, type_)
        for it in items:
            add(it, "exchange")
        say(f"  exchange/{type_}: {len(items)}")
        time.sleep(0.3)
    for type_ in UNIQUE_TYPES:
        items = client.uniques(league, type_)
        for it in items:
            add(it, "unique")
        say(f"  unique/{type_}: {len(items)}")
        time.sleep(0.3)

    say(f"Downloading {len(by_url)} icons (already present ones are skipped)...")
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for url, entry in by_url.items():
        ext = Path(url.split("?")[0]).suffix or ".png"
        entry["key"] = icon_key(url)
        entry["file"] = entry["key"] + ext
        entry["w"], entry["h"] = footprint_from_url(url)
        jobs.append((url, out / entry["file"]))

    results: dict[str, str] = {}
    host_fail: dict[str, int] = {}
    host_ok: set[str] = set()
    lock = threading.Lock()

    def job(url: str, dest: Path) -> str:
        host = urlparse(url).hostname or "?"
        with lock:
            if host not in host_ok and host_fail.get(host, 0) >= GIVE_UP_AFTER:
                return f"skipped: {host} kept failing"
        res = download(url, dest)
        with lock:
            if res in ("new", "cached"):
                host_ok.add(host)
            else:
                host_fail[host] = host_fail.get(host, 0) + 1
        return res

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(job, u, d): u for u, d in jobs}
        for n, fut in enumerate(as_completed(futures), 1):
            url = futures[fut]
            results[url] = fut.result()
            if results[url] not in ("new", "cached") and not results[url].startswith("skipped"):
                if not quiet and sys.stdout.isatty():
                    print()
                say(f"  ! {urlparse(url).hostname}: {results[url]}")
            bad = sum(r not in ("new", "cached") for r in results.values())
            if not quiet:
                progress(n, len(jobs), bad)
    if not quiet and sys.stdout.isatty():
        print()
    failed = {u: r for u, r in results.items() if r not in ("new", "cached")}
    new = sum(r == "new" for r in results.values())
    ok = [e for u, e in by_url.items() if u not in failed]
    listed = {n for e in by_url.values() for n in e["names"]}
    if (out / "manifest.json").exists():
        old = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["icons"]
        ok += [e for e in old if not listed & set(e["names"]) and (out / e["file"]).exists()]
    manifest = {"league": league, "updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "icons": sorted(ok, key=lambda e: e["key"])}
    tmp = out / "manifest.json.part"
    tmp.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    tmp.replace(out / "manifest.json")
    if failed:
        hosts: dict[str, list[str]] = {}
        for url, err in failed.items():
            hosts.setdefault(urlparse(url).hostname or "?", []).append(err)
        say(f"{len(failed)} icons failed and were left out (run again to retry):")
        for host, errs in hosts.items():
            say(f"  {host}: {len(errs)} x {errs[0]}")
    say(f"{len(ok)} icons ({new} new), manifest written to {out}")
    if not quiet:
        events.emit("icons_done", total=len(ok), new=new, failed=len(failed), league=league)
    return len(failed)
