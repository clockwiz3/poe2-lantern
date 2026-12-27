import io
import json
import threading

from ritual import events
from ritual.config import Settings
from ritual.prices import Price, PriceBook

BOOK = PriceBook("T", 0.0, {"exalted": 300.0, "chaos": 27.5}, {"A": Price(3.0)})


def test_roll_items_sorted_with_reasons():
    report = [("Cheap", 0.01, False), ("? (2x3 at 0,6)", None, False), ("Unpriced", None, False),
              ("A", 3.0, True), ("Omen of Light (deferred)", 12.0, False),
              ("Watched", 0.02, True), ("Ignored", 5.0, False)]
    rows = events.roll_items(report, BOOK, Settings(watch=["Watched"], ignore=["Ignored"]))
    assert [(r["name"], r["label"], r["reason"], r["highlighted"]) for r in rows] == [
        ("Omen of Light", "12 div", "deferred", False),
        ("Ignored", "5.0 div", "ignored", False),
        ("A", "3.0 div", "threshold", True),
        ("Watched", "6 ex", "always", True),
        ("Cheap", "3 ex", "below", False),
        ("Unpriced", None, "unpriced", False),
    ]


def test_emit_is_one_ascii_json_line(monkeypatch, capsys):
    events.emit("log", text="hidden while disabled")
    monkeypatch.setattr(events, "enabled", True)
    events.emit("log", text="Mjölner\nsecond line")
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and out.isascii()
    assert json.loads(out) == {"event": "log", "text": "Mjölner\nsecond line"}


def test_listen_runs_commands_and_reports_eof(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("refresh\nnonsense\nquit\n"))
    seen, done = [], threading.Event()
    events.listen({"refresh": lambda: seen.append("refresh"), "quit": lambda: seen.append("quit")}, done.set)
    assert done.wait(2)
    assert seen == ["refresh", "quit"]


def test_commands_carry_data_and_survive_bad_lines(monkeypatch):
    lines = 'route {"id": 1}\nroute {broken\nroute\nroute {"id": 2}\n'
    monkeypatch.setattr("sys.stdin", io.StringIO(lines))
    seen, done = [], threading.Event()
    events.listen({"route": lambda data: seen.append(data["id"])}, done.set)
    assert done.wait(2) and seen == [1, 2]
