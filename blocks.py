"""Rules of the falling blocks game, shared by the font generator and the tests."""
W, H, HALF = 10, 20, 5
WORDS = ("blocks", "Blocks", "BLOCKS")
KEYS = {"L": "aA\u2190", "R": "dD\u2192", "W": "wW\u2191", "S": "sS\u2193.", "X": "xX"}
MAX_LINES = 99
TYPES = "IOTSZJL"


def _turn(cells):
    return tuple(sorted((c, 2 - r) for r, c in cells))


def _shapes():
    """type -> rotations -> (row, column) cells inside the piece's box"""
    out = {"I": [((1, 0), (1, 1), (1, 2), (1, 3)), ((0, 2), (1, 2), (2, 2), (3, 2))],
           "O": [((0, 0), (0, 1), (1, 0), (1, 1))]}
    for t, rows, turns in (("T", ".#./###", 4), ("S", ".##/##.", 2), ("Z", "##./.##", 2),
                           ("J", "#../###", 4), ("L", "..#/###", 4)):
        cells = tuple((r, c) for r, row in enumerate(rows.split("/")) for c, ch in enumerate(row) if ch == "#")
        out[t] = [cells]
        for _ in range(turns - 1):
            out[t].append(_turn(out[t][-1]))
    return out


SHAPES = _shapes()
# A piece's kind is (type, rotation, box column): everything but its height.
KINDS = [(t, r, x) for t in TYPES for r, cells in enumerate(SHAPES[t]) for x in range(-2, W)
         if all(0 <= x + c < W for _, c in cells)]
_KNOWN = set(KINDS)


def cells(kind, y):
    t, r, x = kind
    return [(y + dr, x + dc) for dr, dc in SHAPES[t][r]]


def turned(kind, action):
    """The kind after a sideways move or rotation, ignoring landed blocks. Walls stop
    sideways moves and nudge rotations."""
    t, r, x = kind
    if action in "LR":
        new = (t, r, x + (1 if action == "R" else -1))
        return new if new in _KNOWN else kind
    if action == "W":
        r = (r + 1) % len(SHAPES[t])
        return next((t, r, x + d) for d in (0, -1, 1, -2, 2) if (t, r, x + d) in _KNOWN)
    return kind


def spawn(t):
    return (t, 0, 4 if t == "O" else 3), (-1 if t == "I" else 0)


# The queue is (bit set of types left in the bag, next type). What comes out of the bag
# depends on where the last piece landed.
START_TYPE, START_QUEUE = "T", (0b1111111 & ~(1 << TYPES.index("T")) & ~(1 << TYPES.index("L")), "L")
QUEUES = [(s, t) for i, t in enumerate(TYPES) for s in range(127) if not s >> i & 1]
SPIN_KINDS, SPIN_ROWS = 4, 3


def spin(kind, y):
    return KINDS.index(kind) % SPIN_KINDS, (y + 1) % SPIN_ROWS


def draw_next(queue, a, b):
    left = queue[0] or 127
    choices = [i for i in range(7) if left >> i & 1]
    i = choices[(a * SPIN_ROWS + b) % len(choices)]
    return left & ~(1 << i), TYPES[i]


class Blocks:
    def __init__(self):
        self.rows = [0] * H           # bit c set: column c is filled
        self.lines, self.queue, self.over = 0, START_QUEUE, False
        self.kind, self.y = spawn(START_TYPE)

    def free(self, kind, y):
        return all(0 <= r < H and not self.rows[r] >> c & 1 for r, c in cells(kind, y))

    def move(self, action):
        if self.over:
            return
        if action in "LRW":
            new = turned(self.kind, action)
            if self.free(new, self.y):
                self.kind = new
            return
        if self.free(self.kind, self.y + 1):
            self.y += 1
            while action == "X" and self.free(self.kind, self.y + 1):
                self.y += 1
            if action == "S":
                return
        for r, c in cells(self.kind, self.y):
            self.rows[r] |= 1 << c
        left = [row for row in self.rows if row != (1 << W) - 1]
        self.lines = min(MAX_LINES, self.lines + H - len(left))
        self.rows = [0] * (H - len(left)) + left
        coming = self.queue[1]
        self.queue = draw_next(self.queue, *spin(self.kind, self.y))
        self.kind, self.y = spawn(coming)
        self.over = not self.free(self.kind, self.y)
