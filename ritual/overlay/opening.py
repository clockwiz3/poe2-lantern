from __future__ import annotations

import time


class Opening:
    def __init__(self) -> None:
        self.ms: int | None = None
        self.absent = 0

    def painted(self, record: dict) -> None:
        if record["module"] == "expedition" and record["reason"] == "opened" and self.absent != record["t_absent"]:
            self.absent = record["t_absent"]
            self.ms = round((record["t_painted"] - record["t_absent"]) / 1e6)

    def wait_ms(self, record: dict) -> int:
        if self.ms is None or self.absent != record["t_absent"]:
            return round((time.perf_counter_ns() - record["t_absent"]) / 1e6)
        return self.ms
