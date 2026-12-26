from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ritual.bench import LatencyStats

STAGES = {
    "capture": ("t_grab", "t_frame"),
    "detect": ("t_frame", "t_detected"),
    "recognise": ("t_detected", "t_recognised"),
    "to_result": ("t_grab", "t_recognised"),
    "paint": ("t_recognised", "t_painted"),
    "total": ("t_grab", "t_painted"),
}


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "logs" / "latency.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records:
        print("no records")
        return 1
    for reason in sorted({r["reason"] for r in records}) + ["all"]:
        rows = [r for r in records if reason == "all" or r["reason"] == reason]
        print(f"\n{reason} ({len(rows)} updates)")
        for stage, (a, b) in STAGES.items():
            stats = LatencyStats()
            for r in rows:
                if a in r and b in r:
                    stats.add(r[b] - r[a])
            if stats.samples_ns:
                s = stats.summary()
                print(f"  {stage:10} p50 {s['p50_ms']:7.1f}  p95 {s['p95_ms']:7.1f}  max {s['max_ms']:7.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
