import threading
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ritual.route.ground import Ground
from ritual.route.planner import RoutePlanner, solve
from ritual.route.reader import MapReader, align

FIX = Path(__file__).parent / "fixtures" / "route"


def picture(name):
    return cv2.imread(str(FIX / f"{name}_1440p.png"))


@pytest.fixture(scope="module")
def views():
    reader = MapReader()
    return {name: reader.read(picture(name)) for name in ("map", "before", "placed")}


@pytest.fixture(scope="module")
def ground(views):
    view = views["map"]
    return Ground(view.walls, view.detonator, view.zoom)


def ask(view, roles=None, rest="maybe", **more):
    roles = roles or {}
    marks = [{"x": x, "y": y, "role": roles.get(i, rest)} for i, (x, y) in enumerate(view.remnants)]
    return {"remnants": marks, "charges": [], "total": 15, "range": None, "radius": 40, **more}


def test_icons_on_the_map(views):
    view = views["map"]
    assert len(view.remnants) == 9 and view.charges == []
    assert np.hypot(view.detonator[0] - 995, view.detonator[1] - 1152) < 4
    assert abs(view.zoom - 1.2) < 0.03
    assert len(views["before"].remnants) == 11 and abs(views["before"].zoom - 1) < 0.02


def test_the_map_is_read_on_a_1080p_screen():
    small = cv2.resize(picture("map"), None, fx=0.75, fy=0.75, interpolation=cv2.INTER_AREA)
    view = MapReader().read(small)
    assert len(view.remnants) == 9 and view.detonator


def test_ground_stays_inside_the_walls(views, ground):
    assert not ground.leaks and 0.08 < ground.free.mean() < 0.14
    line, length = ground.path(ground.start, (1186, 60 / 0.804))
    assert np.isfinite(length) and length > 1000


def test_placed_charges_land_on_the_first_picture(views):
    before, placed = views["before"], views["placed"]
    assert len(placed.charges) == 3
    shift = align(before, placed)
    x, y = shift.apply(placed.detonator)
    assert np.hypot(x - before.detonator[0], y - before.detonator[1]) < 3
    assert align(before, views["map"]) is None


def test_route_takes_what_the_charges_allow(views, ground):
    view = views["map"]
    answer = solve(ground, view.zoom, ask(view))
    assert answer["problem"] is None and len(answer["hit"]) == 8
    assert len(answer["points"]) == len(answer["legs"]) == answer["needed"] <= 15
    wire = 128 * view.zoom
    for leg in answer["legs"]:
        flat = np.array(leg) / (1, 0.804)
        assert np.hypot(*np.diff(flat, axis=0).T).sum() <= wire * 1.02


def test_too_few_charges(views, ground):
    answer = solve(ground, views["map"].zoom, ask(views["map"], rest="must"))
    assert answer["problem"] == "charges" and 15 < answer["needed"] < 22


def test_first_last_and_avoid(views, ground):
    view = views["map"]
    order = sorted(range(9), key=lambda i: -view.remnants[i][1])
    first, last, avoid = order[1], order[0], order[2]
    answer = solve(ground, view.zoom, ask(view, {first: "first", last: "last", avoid: "avoid"}))
    assert answer["problem"] is None
    assert {first, last} <= set(answer["hit"]) and avoid not in answer["hit"]
    reach = 128 * view.zoom * 0.4

    def near(i):
        spread = (np.array(answer["points"]) - view.remnants[i]) / (1, 0.804)
        return np.nonzero(np.hypot(*spread.T) < reach * 0.95)[0]

    assert near(last)[0] == len(answer["points"]) - 1
    assert len(near(avoid)) == 0
    assert near(first)[0] < near(last)[0]


def test_route_goes_on_from_placed_charges(views, ground):
    view = views["map"]
    plan = solve(ground, view.zoom, ask(view))
    answer = solve(ground, view.zoom, ask(view, charges=plan["points"][:3][::-1]))
    assert answer["measured"] and 90 <= answer["range"] <= 100
    assert answer["placed"] == plan["points"][:3]
    assert answer["left"] == 12 and answer["needed"] <= 12


def test_planner_events(tmp_path):
    events, arrived = [], threading.Semaphore(0)

    def emit(name, **data):
        events.append((name, data))
        arrived.release()

    planner = RoutePlanner(emit, tmp_path / "cache" / "route.jpg")

    def wait():
        assert arrived.acquire(timeout=60)
        return events[-1]

    planner.snapshot(None)
    assert wait() == ("route_error", {"kind": "game"})
    planner.snapshot(np.zeros((1440, 2560, 3), np.uint8))
    assert wait() == ("route_error", {"kind": "map"})
    planner.snapshot(picture("before"))
    name, first = wait()
    assert name == "route_map" and first["fresh"] and (tmp_path / "cache" / "route.jpg").exists()
    planner.snapshot(picture("placed"))
    name, again = wait()
    assert not again["fresh"] and again["id"] == first["id"] and len(again["charges"]) == 3
    planner.plan({"id": first["id"], "request": 1, "start": None})
    assert wait() == ("route_plan", {"request": 1, "problem": "start"})
