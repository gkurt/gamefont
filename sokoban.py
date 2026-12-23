"""Sokoban rules and levels, shared by the font generator and the tests."""
from pathlib import Path

from game import DELTA

W, H = 9, 7                   # grid every level is centred on
SLOTS = 4                     # most boxes a level can have
WORDS = ("sokoban", "Sokoban", "SOKOBAN")


def step(cell, d):
    x, y = cell % W + DELTA[d][0], cell // W + DELTA[d][1]
    return y * W + x if 0 <= x < W and 0 <= y < H else None


class Level:
    """# wall, . goal, $ box, * box on goal, @ player, + player on goal"""

    def __init__(self, text):
        rows = text.split("\n")
        left, top = (W - max(map(len, rows))) // 2, (H - len(rows)) // 2
        at = {(top + y) * W + left + x: ch for y, row in enumerate(rows) for x, ch in enumerate(row)}
        self.walls = {c for c, ch in at.items() if ch == "#"}
        self.goals = {c for c, ch in at.items() if ch in ".*+"}
        self.boxes = tuple(sorted(c for c, ch in at.items() if ch in "$*"))
        self.player = next(c for c, ch in at.items() if ch in "@+")
        self.floor, todo = {self.player}, [self.player]
        while todo:
            q = todo.pop()
            for n in (step(q, d) for d in DELTA):
                if n not in self.walls and n not in self.floor:
                    assert n is not None, "level is not closed"
                    self.floor.add(n)
                    todo.append(n)
        assert len(self.boxes) == len(self.goals) <= SLOTS

    def move(self, player, boxes, d):
        """(player, boxes) after a move; unchanged if it is blocked."""
        t = step(player, d)
        if t not in self.floor:
            return player, boxes
        if t in boxes:
            t2 = step(t, d)
            if t2 not in self.floor or t2 in boxes:
                return player, boxes
            boxes = tuple(t2 if b == t else b for b in boxes)
        return t, boxes

    def solve(self):
        """Shortest solution as a string of directions."""
        start = (self.player, self.boxes)
        came, todo = {start: None}, [start]
        for state in todo:
            if set(state[1]) == self.goals:
                path = ""
                while came[state]:
                    state, d = came[state]
                    path = d + path
                return path
            for d in "UDLR":
                p, b = self.move(*state, d)
                nxt = (p, tuple(sorted(b)))
                if nxt not in came:
                    came[nxt] = (state, d)
                    todo.append(nxt)
        return None


_FILE = Path(__file__).parent / "levels.txt"
LEVELS = [Level(t.strip("\n")) for t in _FILE.read_text().split("\n\n") if t.strip()] if _FILE.exists() else []
