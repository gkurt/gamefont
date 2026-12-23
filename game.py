"""Constants shared by the font generator and the tests' reference implementation."""
import random

W, H = 12, 10                 # board size in cells
START_LEN = 3
MAX_SCORE = 40
DELTA = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
OPPOSITE = {"U": "D", "D": "U", "L": "R", "R": "L"}
KEYS = {"U": "wW\u2191", "D": "sS\u2193", "L": "aA\u2190", "R": "dD\u2192"}
WORDS = ("snake", "Snake", "SNAKE")
RESTART = "rR"
TICK = "."                    # snake: one step passes, keep going straight

START_CELLS = [5 * W + x for x in (2, 3, 4)]  # tail -> head, facing right

# A score state is (score, direction the last food was eaten from). The next
# food depends on both, so the way you play changes where the food goes.
STATES = [(0, "R")] + [(j, d) for j in range(1, MAX_SCORE + 1) for d in "UDLR"]


def step(cell, d):
    """Neighbouring cell, or None if that is through a wall."""
    x, y = cell % W + DELTA[d][0], cell // W + DELTA[d][1]
    return y * W + x if 0 <= x < W and 0 <= y < H else None


def _foods():
    rng = random.Random(7)
    foods, previous = {}, set(START_CELLS)
    for state in STATES:
        if state[0] == MAX_SCORE:
            continue
        if state[0] and state[1] == "U":
            previous = {c for (j, _), c in foods.items() if j == state[0] - 1}
        foods[state] = rng.choice([c for c in range(W * H) if c not in previous])
    return foods


FOOD = _foods()               # state -> cell; no entry once MAX_SCORE is reached
