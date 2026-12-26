from __future__ import annotations

from dataclasses import dataclass, field


def percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        raise ValueError("no samples")
    rank = max(1, round(q / 100 * len(sorted_values) + 0.5 - 1e-9))
    return sorted_values[min(rank, len(sorted_values)) - 1]


@dataclass
class LatencyStats:
    samples_ns: list[int] = field(default_factory=list)

    def add(self, ns: int) -> None:
        self.samples_ns.append(ns)

    def summary(self) -> dict[str, float]:
        ms = sorted(s / 1e6 for s in self.samples_ns)
        return {
            "n": len(ms),
            "p50_ms": round(percentile(ms, 50), 3),
            "p95_ms": round(percentile(ms, 95), 3),
            "max_ms": round(ms[-1], 3),
        }
