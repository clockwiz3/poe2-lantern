from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from .ground import TILT, Ground, flat, unflat, visible
from .reader import MapReader, MapView, Point, align
from .search import Task, needed, search

BASE_RANGE = 128
SPARE_RANGE = 0.97
SPARE_RADIUS = 0.95
WANTED = ("first", "last", "must", "maybe")


def in_order(ground: Ground, start: np.ndarray, charges: np.ndarray) -> tuple[list[int], list[float]]:
    left, order, lengths, at = list(range(len(charges))), [], [], start
    while left:
        legs = [ground.path(at, charges[i])[1] for i in left]
        k = int(np.argmin(legs))
        order.append(left.pop(k))
        lengths.append(legs[k])
        at = charges[order[-1]]
    return order, lengths


def solve(ground: Ground, zoom: float, request: dict) -> dict:
    if not ground or ground.leaks:
        return {"problem": "walls"}
    marks = request["remnants"]
    start = ground.start
    charges = flat(request["charges"])
    order, lengths = in_order(ground, start, charges)
    charges = charges[order]
    known = [n for n in lengths if np.isfinite(n)]
    base = BASE_RANGE * zoom
    wire = max(known) if known else base
    if request.get("range"):
        wire = base * request["range"] / 100
    blast = wire * request["radius"] / 100
    answer = {
        "range": round(100 * wire / base), "measured": bool(known) and not request.get("range"),
        "blast": round(blast, 1), "placed": unflat(charges),
        "legs": [], "points": [], "hit": [], "blocked": [], "needed": None, "problem": None,
        "left": max(0, request["total"] - len(charges)),
    }

    wanted = [i for i, m in enumerate(marks) if m["role"] in WANTED]
    goals = flat([(marks[i]["x"], marks[i]["y"]) for i in wanted])
    avoid = flat([(m["x"], m["y"]) for m in marks if m["role"] == "avoid"])
    walls = ground.open.astype(np.uint8)
    for x, y in goals:
        walls = cv2.circle(walls, (round(x), round(y)), round(4 * zoom), 1, -1)
    walls = walls > 0
    reach = blast * SPARE_RADIUS
    nodes, far = ground.spots(charges[-1] if len(charges) else start, wire * SPARE_RANGE)
    hits = visible(walls, nodes, goals, reach)
    distance = np.hypot(*(nodes[:, None] - goals[None]).transpose(2, 0, 1))
    legal = np.ones(len(nodes), bool)
    legal[0] = False
    for p in avoid:
        legal &= np.hypot(*(nodes - p).T) > blast * 1.05
    done = 0
    if len(charges):
        for k in np.nonzero(visible(walls, charges, goals, blast).any(0))[0]:
            done |= 1 << int(k)

    possible = [k for k in range(len(wanted)) if done >> k & 1 or (hits[:, k] & legal).any()]
    answer["blocked"] = [wanted[k] for k in range(len(wanted)) if k not in possible]
    roles = [marks[wanted[k]]["role"] for k in possible]
    done = sum(1 << n for n, k in enumerate(possible) if done >> k & 1)
    task = Task(far, hits[:, possible], np.where(hits, distance, 0)[:, possible].sum(1), legal)
    task.required = sum(1 << n for n, r in enumerate(roles) if r != "maybe")
    for n, role in enumerate(roles):
        if role == "first" and not done:
            task.first = n
        if role == "last" and not done >> n & 1:
            task.last = n
    if any(marks[i]["role"] != "maybe" for i in answer["blocked"]):
        answer["problem"] = "blocked"
        return answer
    found = search(task, answer["left"], done)
    if found is None:
        answer["needed"] = needed(task, done)
        answer["problem"] = "order" if answer["needed"] is None else "charges"
        return answer
    chain, mask = found
    at = nodes[0]
    for i in chain:
        line, _ = ground.path(at, nodes[i])
        line = cv2.approxPolyDP(line.astype(np.float32).reshape(-1, 1, 2), 1.5, False).reshape(-1, 2)
        answer["legs"].append(unflat(line))
        at = nodes[i]
    answer["points"] = unflat(nodes[chain])
    answer["hit"] = [wanted[k] for n, k in enumerate(possible) if mask >> n & 1]
    answer["needed"] = len(chain)
    return answer


class RoutePlanner:
    def __init__(self, emit: Callable[..., None], picture: Path):
        self.emit = emit
        self.picture = picture
        self.reader = MapReader()
        self.base: MapView | None = None
        self.charges: list[Point] = []
        self.number = 0
        self._ground: tuple[str, Ground] | None = None
        self._jobs: queue.Queue = queue.Queue()
        threading.Thread(target=self._work, name="route", daemon=True).start()

    def snapshot(self, frame: np.ndarray | None) -> None:
        if frame is None:
            self.emit("route_error", kind="game")
        else:
            self._jobs.put((self._snapshot, frame))

    def plan(self, request: dict) -> None:
        self._jobs.put((self._plan, request))

    def reset(self) -> None:
        self._jobs.put((self._forget, None))

    def _work(self) -> None:
        while True:
            job, data = self._jobs.get()
            if job == self._plan and any(j == self._plan for j, _ in list(self._jobs.queue)):
                continue
            try:
                job(data)
            except Exception as exc:
                import traceback

                traceback.print_exc()
                self.emit("route_error", kind="crash", message=f"{type(exc).__name__}: {exc}")

    def _forget(self, _) -> None:
        self.base = None
        self.charges = []
        self._ground = None

    def _snapshot(self, frame: np.ndarray) -> None:
        view = self.reader.read(frame)
        shift = align(self.base, view) if self.base else None
        if shift:
            self._add_charges(view, shift)
        elif view.remnants or view.detonator:
            self._forget(None)
            self.base = view
            self.charges = view.charges
            self.number = time.time_ns() // 1_000_000
            self.picture.parent.mkdir(parents=True, exist_ok=True)
            cv2.imencode(".jpg", view.image, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tofile(self.picture)
        else:
            self.emit("route_error", kind="map")
            return
        base = self.base
        self.emit(
            "route_map", id=self.number, at=time.time_ns() // 1_000_000, fresh=shift is None,
            width=base.image.shape[1], height=base.image.shape[0], zoom=round(base.zoom, 3),
            remnants=[_round(p) for p in base.remnants],
            start=base.detonator and _round(base.detonator),
            charges=[_round(p) for p in self.charges],
        )

    def _add_charges(self, view: MapView, shift) -> None:
        h, w = view.walls.shape
        margin = 30

        def off_screen(p: Point) -> bool:
            x, y = shift.undo(p)
            return not (margin < x < w - margin and margin < y < h - margin)

        self.charges = [p for p in self.charges if off_screen(p)] + [shift.apply(p) for p in view.charges]
        if not self.base.detonator and view.detonator:
            self.base.detonator = shift.apply(view.detonator)

    def _plan(self, request: dict) -> None:
        if not self.base or request["id"] != self.number:
            return
        if not request.get("start"):
            self.emit("route_plan", request=request["request"], problem="start")
            return
        key = repr((self.number, request["start"], request["walls"]))
        if not self._ground or self._ground[0] != key:
            walls = self.base.walls.copy()
            for stroke in request["walls"]:
                line = np.round(np.array(stroke)).astype(np.int32).reshape(-1, 1, 2)
                cv2.polylines(walls, [line], False, 1, 3)
            self._ground = key, Ground(walls, request["start"], self.base.zoom)
        self.emit("route_plan", request=request["request"],
                  **solve(self._ground[1], self.base.zoom, request))


def _round(p: Point) -> list[float]:
    return [round(float(p[0]), 1), round(float(p[1]), 1)]
