from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ritual.bench import LatencyStats
from ritual.capture import (
    BACKEND_NAMES,
    create_capture,
    find_game_window,
    make_dpi_aware,
    scale_region,
)
from ritual.capture.regions import ANCHOR_TITLE_1440, FAVOURS_WINDOW_1440


def package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def regions_for(client: tuple[int, int, int, int]) -> dict[str, tuple[int, int, int, int]]:
    return {
        "anchor": scale_region(ANCHOR_TITLE_1440, client),
        "favours": scale_region(FAVOURS_WINDOW_1440, client),
        "client": client,
    }


def bench_one(cap, region, seconds: float, rate: float) -> dict:
    stats = LatencyStats()
    new_frames = 0
    calls = 0
    period = 1.0 / rate
    for _ in range(10):
        cap.grab(region)
    deadline = time.perf_counter() + seconds
    next_tick = time.perf_counter()
    while time.perf_counter() < deadline:
        t0 = time.perf_counter_ns()
        frame = cap.grab(region)
        stats.add(time.perf_counter_ns() - t0)
        calls += 1
        if frame is not None:
            new_frames += 1
        next_tick += period
        sleep = next_tick - time.perf_counter()
        if sleep > 0:
            time.sleep(sleep)
        else:
            next_tick = time.perf_counter()
    result = stats.summary()
    result["new_frame_pct"] = round(100 * new_frames / calls, 1)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare screen capture backends")
    parser.add_argument("--backends", nargs="+", default=[*BACKEND_NAMES, "window"])
    parser.add_argument("--seconds", type=float, default=5.0, help="per backend and region")
    parser.add_argument("--rate", type=float, default=60.0, help="grabs per second")
    parser.add_argument("--title", default="Path of Exile 2", help="game window title")
    args = parser.parse_args()

    make_dpi_aware()
    game = find_game_window(args.title)
    if game is None:
        print(f"Game window '{args.title}' not found, measuring the primary screen instead.")
        client = (0, 0, 2560, 1440)
    else:
        client = game.client
        print(f"Game window found, client area {client}.")
    regions = regions_for(client)

    report = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "os": platform.platform(),
        "game_window": client if game else None,
        "packages": {p: package_version(p) for p in ("dxcam", "mss", "windows-capture", "numpy", "opencv-python")},
        "rate_hz": args.rate,
        "results": [],
    }

    print(f"\n{'backend':8} {'region':8} {'size':>10} {'p50 ms':>8} {'p95 ms':>8} {'max ms':>8} {'new %':>6}")
    for name in args.backends:
        try:
            cap = create_capture(name)
            if hasattr(cap, "set_target"):
                if game is None:
                    raise RuntimeError("needs the game window")
                cap.set_target(game.hwnd)
        except Exception as exc:
            print(f"{name:8} unavailable: {exc}")
            report["results"].append({"backend": name, "error": str(exc)})
            continue
        try:
            for region_name, region in regions.items():
                size = f"{region[2] - region[0]}x{region[3] - region[1]}"
                try:
                    r = bench_one(cap, region, args.seconds, args.rate)
                except Exception as exc:
                    print(f"{name:8} {region_name:8} {size:>10} error: {exc}")
                    report["results"].append(
                        {"backend": name, "region": region_name, "error": str(exc)}
                    )
                    continue
                print(
                    f"{name:8} {region_name:8} {size:>10} {r['p50_ms']:8.2f} "
                    f"{r['p95_ms']:8.2f} {r['max_ms']:8.2f} {r['new_frame_pct']:6.1f}"
                )
                report["results"].append(
                    {"backend": name, "region": region_name, "size": size, **r}
                )
        finally:
            cap.close()

    out_dir = Path(__file__).resolve().parents[1] / "logs"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"bench_capture_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
