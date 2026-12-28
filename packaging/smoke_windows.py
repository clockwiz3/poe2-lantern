from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import tkinter
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab, ImageTk

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "open_with_inventory_1440p.png"
CLOSED = ROOT / "tests" / "fixtures" / "closed_fullscreen_1440p.png"
TIMEOUT_S = 90
user32 = ctypes.windll.user32


def process_windows(exe_name: str) -> list[tuple[str, tuple[int, int, int, int]]]:
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh", "/fi", f"imagename eq {exe_name}"],
                         capture_output=True, text=True).stdout
    pids = {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"')}
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            rect, title = wintypes.RECT(), ctypes.create_unicode_buffer(200)
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            user32.GetWindowTextW(hwnd, title, 200)
            found.append((title.value, (rect.left, rect.top, rect.right, rect.bottom)))
        return True

    user32.EnumWindows(visit, 0)
    return found


def memory() -> dict[str, tuple[int, float, float]]:
    query = ("Get-CimInstance Win32_PerfRawData_PerfProc_Process | "
             "Where-Object { $_.Name -match '^(Lantern|ritual-engine)(#|$)' } | "
             "Select-Object Name, WorkingSetPrivate, PrivateBytes | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True).stdout
    rows = json.loads(out or "[]")
    total: dict[str, tuple[int, float, float]] = {}
    for row in rows if isinstance(rows, list) else [rows]:
        name = row["Name"].split("#")[0]
        n, resident, private = total.get(name, (0, 0.0, 0.0))
        total[name] = (n + 1, resident + row["WorkingSetPrivate"] / 2**20, private + row["PrivateBytes"] / 2**20)
    return total


def report_memory(title: str, samples: list[dict[str, tuple[int, float, float]]]) -> None:
    for name in ("Lantern", "ritual-engine"):
        found = [s[name] for s in samples if name in s]
        if found:
            resident, private = [f[1] for f in found], [f[2] for f in found]
            print(f"memory | {title} | {name} x{found[-1][0]} | average {sum(resident) / len(resident):.0f} MB, "
                  f"first {resident[0]:.0f}, last {resident[-1]:.0f}, max {max(resident):.0f} | "
                  f"committed {sum(private) / len(private):.0f} MB")


def painted(latency: Path) -> list[dict]:
    lines = latency.read_text().splitlines() if latency.exists() else []
    return [r for r in map(json.loads, lines) if r.get("t_painted")]


def main() -> int:
    app_dir, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = out / "data-dir"
    (data / "data").mkdir(parents=True, exist_ok=True)
    if not (data / "data" / "icons").exists():
        shutil.copytree(ROOT / "data" / "icons", data / "data" / "icons")
    config = (ROOT / "config.example.yaml").read_text(encoding="utf-8")
    (data / "config.yaml").write_text(config.replace("highlight: 10 chaos", "highlight: 2 ex"), encoding="utf-8")

    root = tkinter.Tk()
    root.title("Path of Exile 2")
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    print(f"screen {w}x{h}")
    root.overrideredirect(True)
    root.geometry(f"{w}x{h}+0+0")
    photo, closed = (ImageTk.PhotoImage(Image.open(f).convert("RGB").resize((w, h), Image.LANCZOS))
                     for f in (FIXTURE, CLOSED))
    screen = tkinter.Label(root, image=photo, borderwidth=0)
    screen.pack()

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    def measure(title: str, seconds: float, reopen: bool = False) -> None:
        samples, end = [], time.time() + seconds
        while time.time() < end:
            for picture in (closed, photo) if reopen else ():
                screen.configure(image=picture)
                pump(1)
            pump(0 if reopen else 2)
            samples.append(memory())
        report_memory(title, samples)

    pump(1)
    env = {**os.environ, "RITUAL_DATA_DIR": str(data)}
    exe = app_dir / "Lantern.exe"
    launcher = subprocess.Popen([str(exe), "--hidden"], env=env)
    latency = data / "logs" / "latency.jsonl"
    record, overlay = None, []
    deadline = time.time() + TIMEOUT_S
    while time.time() < deadline:
        pump(1)
        lines = latency.read_text().splitlines() if latency.exists() else []
        record = next((r for r in map(json.loads, lines) if r.get("t_painted")), None)
        overlay = process_windows("ritual-engine.exe")
        if record and overlay:
            break
    print("painted record:", record)
    log = data / "logs" / "overlay.log"
    print("overlay log:", log.read_text(encoding="utf-8") if log.exists() else "missing")
    if not record:
        print("latency log:", latency.read_text()[:2000] if latency.exists() else "missing")
    print("overlay windows:", overlay)

    pump(10)
    measure("Favours open", 20)
    measure("Favours opened again and again", 60, reopen=True)
    screen.configure(image=closed)
    pump(5)
    measure("Favours closed", 20)
    screen.configure(image=photo)

    pump(5)
    before = len(painted(latency))
    screen.configure(image=closed)
    pump(3)
    closed_at = len(painted(latency))
    video = tkinter.Toplevel(root)
    video.title("Path of Exile 2 - YouTube")
    video.geometry(f"{w}x{h}+0+0")
    tkinter.Label(video, image=photo, borderwidth=0).pack()
    video.update()
    video.overrideredirect(True)
    video.lift()
    video.focus_force()
    pump(6)
    ImageGrab.grab().save(out / "video.png")
    from_video = len(painted(latency)) - closed_at
    video.destroy()
    screen.configure(image=photo)
    pump(5)
    after_video = len(painted(latency)) - closed_at - from_video
    print(f"records: {before} before, {closed_at} closed, {from_video} from the video, {after_video} after it")

    subprocess.Popen([str(exe)], env=env)
    pump(6)
    print("launcher windows:", process_windows("Lantern.exe"))
    ImageGrab.grab().save(out / "desktop.png")

    measure("launcher window open", 20)

    launcher.kill()
    pump(6)
    left = process_windows("ritual-engine.exe")
    print("overlay windows after the launcher died:", left)

    paint_ms = (record["t_painted"] - record["t_grab"]) / 1e6 if record else float("inf")
    print(f"from capture to paint: {paint_ms:.0f} ms")
    checks = {
        "overlay painted highlights": bool(record),
        "highlights appear within 500 ms": paint_ms < 500,
        "a video over the game is not read": from_video == 0,
        "the game is read again after the video": after_video > 0,
        "overlay window is visible": any(r[2] - r[0] > w // 2 for _, r in overlay),
        "overlay quits with the launcher": not left,
    }
    for name, ok in checks.items():
        print("ok  " if ok else "FAIL", name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
