"""Generates levels.txt: random rooms, each started from the position furthest from solved."""
import os
import random
from concurrent.futures import ProcessPoolExecutor

from game import DELTA
from sokoban import H, W, Level, step

# (boxes, most pushes, room width, room height) per level
SPECS = [(1, 7, 7, 5), (2, 10, 7, 5), (2, 16, 7, 6), (3, 18, 7, 6),
         (3, 25, 8, 6), (3, 34, 8, 7), (4, 38, 8, 7), (4, 60, 9, 7)]
TRIES = 2000


def region(player, boxes, floor):
    seen, todo = {player}, [player]
    while todo:
        q = todo.pop()
        for d in DELTA:
            n = step(q, d)
            if n in floor and n not in boxes and n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def attempt(args):
    index, seed = args
    boxes_n, most, w, h = SPECS[index]
    rng = random.Random(index * 100000 + seed)
    inside = [y * W + x for y in range(1, h - 1) for x in range(1, w - 1)]
    floor = set(inside) - set(rng.sample(inside, rng.randint(len(inside) // 6, len(inside) // 3)))
    if len(floor) < boxes_n * 2 + 3 or region(min(floor), (), floor) != floor:
        return None
    goals = frozenset(rng.sample(sorted(floor), boxes_n))
    # Breadth-first over pulls, from every solved position.
    seen, layer, depth = set(), [], 0
    for p in sorted(floor - goals):
        key = (goals, min(region(p, goals, floor)))
        if key not in seen:
            seen.add(key)
            layer.append(key)
    while layer:
        last, layer = layer, []
        for boxes, player in last:
            reach = region(player, boxes, floor)
            for b in boxes:
                for d in DELTA:
                    p = step(b, d)
                    back = step(p, d) if p in reach else None
                    if back in floor and back not in boxes:
                        moved = boxes - {b} | {p}
                        key = (moved, min(region(back, moved, floor)))
                        if key not in seen:
                            seen.add(key)
                            layer.append(key)
        depth += bool(layer)
    starts = [s for s in last if not s[0] & goals] or last
    if not 0 < depth <= most:
        return None
    boxes, player = min(starts, key=lambda s: (sorted(s[0]), s[1]))
    near = {(c % W + dx, c // W + dy) for c in floor for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    rows = []
    for y in range(H):
        row = ""
        for x in range(W):
            c = y * W + x
            row += (" #"[(x, y) in near] if c not in floor else
                    "* $"[(c not in goals) * 2] if c in boxes else
                    ".+"[c == player] if c in goals else " @"[c == player])
        rows.append(row.rstrip())
    rows = [r for r in rows if r]
    left = min(len(r) - len(r.lstrip()) for r in rows)
    # Prefer long, tight puzzles.
    return depth - len(floor) / 4, depth, "\n".join(r[left:] for r in rows)


if __name__ == "__main__":
    jobs = [(i, s) for i in range(len(SPECS)) for s in range(TRIES)]
    with ProcessPoolExecutor(max(1, min(12, (os.cpu_count() or 2) // 2))) as pool:
        found = list(pool.map(attempt, jobs, chunksize=8))
    levels = []
    for i in range(len(SPECS)):
        options = [f for (j, _), f in zip(jobs, found) if j == i and f]
        if not options:
            raise SystemExit(f"level {i + 1}: no candidates, widen its spec")
        score, pushes, text = max(options)
        levels.append(text)
        print(f"level {i + 1}: {len(options)} candidates, {pushes} pushes, {len(Level(text).solve())} moves\n{text}\n")
    with open("levels.txt", "w", newline="\n") as f:
        f.write("\n\n".join(levels) + "\n")
