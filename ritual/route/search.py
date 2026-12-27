from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MOST_CHARGES = 40


@dataclass
class Task:
    far: np.ndarray
    hits: np.ndarray
    miss: np.ndarray
    legal: np.ndarray
    required: int = 0
    first: int | None = None
    last: int | None = None

    def allowed(self, done: int, bits: np.ndarray) -> np.ndarray:
        ok = self.legal.copy()
        new = bits & ~done
        if self.first is not None and done == 0:
            ok &= ((new == 0) | (new == 1 << self.first))
        if self.last is not None:
            end = 1 << self.last
            before = self.required & ~end
            ok &= (((new & end) == 0) | ((new == end) & (done & before == before)))
            if done & end:
                ok[:] = False
        return ok


def search(task: Task, charges: int, done: int = 0) -> tuple[list[int], int] | None:
    count = task.hits.shape[1]
    bits = (task.hits * (1 << np.arange(count))).sum(1).astype(np.int64)
    reach = np.isfinite(task.far).astype(np.float32)
    start = np.zeros(len(bits), bool)
    start[0] = True
    layers, seen = [{done: start}], {done: start.copy()}
    everything = (1 << count) - 1
    finished = lambda mask: mask & task.required == task.required
    best = (done.bit_count(), 0, done) if finished(done) else None
    for step in range(1, charges + 1):
        layer = layers[-1]
        masks = list(layer)
        if not masks:
            break
        spread = np.stack([layer[m] for m in masks]).astype(np.float32) @ reach > 0
        found: dict[int, np.ndarray] = {}
        for mask, can in zip(masks, spread):
            can = can & task.allowed(mask, bits)
            result = mask | bits
            for new in np.unique(result[can]).tolist():
                where = found.setdefault(new, np.zeros(len(bits), bool))
                where |= can & (result == new)
        for mask in list(found):
            old = seen.setdefault(mask, np.zeros(len(bits), bool))
            found[mask] &= ~old
            old |= found[mask]
            if not found[mask].any():
                del found[mask]
            elif finished(mask) and (best is None or mask.bit_count() > best[0]):
                best = mask.bit_count(), step, mask
        layers.append(found)
        if everything in found:
            break
    if best is None:
        return None
    _, step, mask = best
    return _walk_back(task, layers, bits, step, mask), mask


def _walk_back(task: Task, layers: list[dict], bits: np.ndarray, step: int, mask: int) -> list[int]:
    if step == 0:
        return []
    ends = np.nonzero(layers[step][mask])[0]
    at = int(ends[task.miss[ends].argmin()])
    chain = []
    for k in range(step, 0, -1):
        chain.append(at)
        best = None
        for before, where in layers[k - 1].items():
            if before | int(bits[at]) != mask or not task.allowed(before, bits)[at]:
                continue
            from_ = np.nonzero(where & np.isfinite(task.far[:, at]))[0]
            if len(from_):
                cost = task.far[from_, at] + task.miss[from_]
                i = int(cost.argmin())
                if best is None or cost[i] < best[0]:
                    best = float(cost[i]), int(from_[i]), before
        _, at, mask = best
    return chain[::-1]


def needed(task: Task, done: int = 0) -> int | None:
    keep = [i for i in range(task.hits.shape[1]) if task.required >> i & 1]
    if not keep:
        return 0
    small = lambda mask: sum(1 << n for n, i in enumerate(keep) if mask >> i & 1)
    place = lambda i: keep.index(i) if i in keep else None
    only = Task(task.far, task.hits[:, keep], task.miss, task.legal, small(task.required),
                place(task.first), place(task.last))
    found = search(only, MOST_CHARGES, small(done))
    return len(found[0]) if found else None
