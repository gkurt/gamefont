"""The sokoban part of the font.

While a level is being played, every move is a group of zero-width tokens:

    walk.<level>.<cell>.<dir>   the player got there; or
    stay.<level>.<cell>.<dir>   the player is still there, the way was blocked
    box.<cell> x 4              where each box is (pad.<n> for an unused slot)

Groups have a fixed size, so any part of the previous one is a known distance back.
"""
from itertools import permutations

from chains import chain_subtable, fill_lookup
from game import DELTA, KEYS, OPPOSITE, RESTART
from sokoban import H, LEVELS, SLOTS, W, WORDS, step

DIRS = "UDLR"
NEXT = "nN"
FLOOR = sorted(set().union(*(lv.floor for lv in LEVELS)))
PADS = [f"pad.{i}" for i in range(SLOTS)]


def u(ch): return f"u{ord(ch):04X}"
def go(n): return f"go.{n}"                      # start of level n
def key(n, d): return f"key.{n}.{d}"             # a move not worked out yet
def slot(n): return f"slot.{n}"                  # a box not worked out yet
def walk(n, x, d): return f"walk.{n}.{x:02}.{d}"
def stay(n, x, d): return f"stay.{n}.{x:02}.{d}"
def box(x): return f"box.{x:02}"
def home(x): return f"home.{x:02}"               # box on a goal
def man(x, d): return f"man.{x:02}.{d}"
def board(n): return f"board.{n}"
def won(n): return f"won.{n}"


BOXES = [box(x) for x in FLOOR]


def player_at(n, cells):
    return [f(n, x, d) for x in cells for d in DIRS for f in (walk, stay)]


def blanks():
    out = ["DONE"] + PADS
    for n, lv in enumerate(LEVELS):
        out += [go(n), slot(n)] + [key(n, d) for d in DIRS] + player_at(n, sorted(lv.floor))
    return out


def features(out, lookup):
    """Rules in the order they run. `lookup(name, rules, run)` adds one."""
    levels = range(len(LEVELS))
    out += [
        f"@Slot = [{' '.join(map(slot, levels))}];",
        f"@Box = [{' '.join(BOXES + PADS)}];",
        *(f"@Player{n} = [{' '.join(player_at(n, sorted(LEVELS[n].floor)))}];" for n in levels),
        f"@Player = [{' '.join(f'@Player{n}' for n in levels)}];",
        *(f"@Goal{n} = [{' '.join(map(box, sorted(LEVELS[n].goals)))}];" for n in levels),
        *(f"@Home{n} = [{' '.join(map(home, sorted(LEVELS[n].goals)))}];" for n in levels),
    ]

    # 1. The word "sokoban" starts level 1.
    lookup("sk_boot", [f"sub {' '.join(map(u, w))} by {go(0)};" for w in WORDS])

    # 2. Letters after a sokoban token are moves, or change level. The level number is
    #    handed along from token to token.
    rules = [f"sub {u(str(n + 1))} by {go(n)};" for n in levels]
    lookup("sk_pick", rules, run=False)
    digits = " ".join(u(str(n + 1)) for n in levels)
    letters = " ".join(u(k) for d in DIRS for k in KEYS[d])
    rules = [f"sub [{' '.join(f'{go(n)} {slot(n)}' for n in levels)}] [{digits}]' lookup sk_pick;"]
    for n in levels:
        lookup(f"sk_moves_{n}", [f"sub {u(k)} by {key(n, d)}{(' ' + slot(n)) * SLOTS};"
                                 for d in DIRS for k in KEYS[d]], run=False)
        after = go((n + 1) % len(LEVELS))
        lookup(f"sk_level_{n}", [f"sub {u(k)} by {go(n)};" for k in RESTART]
               + [f"sub {u(k)} by {after};" for k in NEXT], run=False)
        rules += [f"sub [{go(n)} {slot(n)}] [{letters}]' lookup sk_moves_{n};",
                  f"sub [{go(n)} {slot(n)}] [{' '.join(map(u, RESTART + NEXT))}]' lookup sk_level_{n};"]
    lookup("sk_read_keys", rules)

    # 3. The starting position.
    rules = []
    for n, lv in enumerate(LEVELS):
        boxes = [box(x) for x in lv.boxes] + PADS[len(lv.boxes):]
        rules.append(f"sub {go(n)} by {stay(n, lv.player, 'D')} {' '.join(boxes)};")
    lookup("sk_new_level", rules)

    # 4. State machine: player and boxes. add_push_rules() fills in "sk_push"; these are
    #    the results it picks from.
    for n, lv in enumerate(LEVELS):
        for x in sorted(lv.floor):
            lookup(f"sk_walk_{n}_{x}", [f"sub {key(n, d)} by {walk(n, x, d)};" for d in DIRS
                                        if step(x, OPPOSITE[d]) in lv.floor] or
                   [f"sub {key(n, 'U')} by {walk(n, x, 'U')};"], run=False)
            lookup(f"sk_stay_{n}_{x}", [f"sub {key(n, d)} by {stay(n, x, d)};" for d in DIRS], run=False)
    for x in FLOOR:
        lookup(f"sk_box_{x}", [f"sub @Slot by {box(x)};"], run=False)
    for p in PADS:
        lookup(f"sk_{p}", [f"sub @Slot by {p};"], run=False)
    lookup("sk_push", [f"sub {key(0, 'U')}' lookup sk_stay_0_{min(LEVELS[0].floor)} {slot(0)};"])

    # 5. Hide every group that has another one after it.
    lookup("sk_to_done", ["sub @Player by DONE;", "sub @Box by DONE;"], run=False)
    lookup("sk_hide", [f"sub @Player' lookup sk_to_done {'@Box ' * SLOTS}@Player;"]
           + [f"sub @Box' lookup sk_to_done {'@Box ' * i}@Player;" for i in range(SLOTS)])

    # 6. Draw the last group: board, player, boxes, then the width of the board.
    #    The board also says whether every box is on a goal.
    rules = []
    for n, lv in enumerate(LEVELS):
        for name, picture in (("play", board(n)), ("won", won(n))):
            lookup(f"sk_{name}_{n}", [f"sub {f(n, x, d)} by {picture} {man(x, d)};"
                                      for x in sorted(lv.floor) for d in DIRS for f in (walk, stay)], run=False)
        goals = f"[@Goal{n} {' '.join(PADS)}]"
        rules += [f"sub @Player{n}' lookup sk_won_{n} {goals} {goals} {goals} {goals};",
                  f"sub @Player{n}' lookup sk_play_{n} @Box;"]
    lookup("sk_draw", rules)
    men = " ".join(man(x, d) for x in FLOOR for d in DIRS)
    out.append(f"@Man = [{men}];")
    rules = []
    for n in levels:
        lookup(f"sk_home_{n}", [f"sub @Goal{n} by @Home{n};"], run=False)
        homes = f"[@Box @Home{n}] "
        rules += [f"sub [{board(n)} {won(n)}] @Man {homes * i}@Goal{n}' lookup sk_home_{n};"
                  for i in range(SLOTS)]
    lookup("sk_home", rules)
    last = BOXES + [home(x) for x in sorted(set().union(*(lv.goals for lv in LEVELS)))] + PADS
    lookup("sk_to_width", [f"sub {g} by {g} WIDTH;" for g in last], run=False)
    every = f"[{' '.join(last)}]"
    lookup("sk_width", [f"sub @Man {every} {every} {every} {every}' lookup sk_to_width;"])


def add_push_rules(font, names):
    index = names.index
    subtables = []

    # Player. The backtrack is the previous group, last slot first, then the player.
    ME, AT_TARGET, BEYOND, OTHER = 1, 2, 3, 4
    clear = [OTHER] * SLOTS + [ME]

    def with_boxes(places):
        return [places.get(i, OTHER) for i in range(SLOTS)] + [ME]

    for n, lv in enumerate(LEVELS):
        for x in sorted(lv.floor):
            for d in DIRS:
                t, blocked = step(x, d), index(f"sk_stay_{n}_{x}")
                classes = {OTHER: BOXES + PADS, ME: player_at(n, [x])}
                if t not in lv.floor:
                    rules = [(clear, blocked)]
                else:
                    moved, t2 = index(f"sk_walk_{n}_{t}"), step(t, d)
                    classes[AT_TARGET] = [box(t)]
                    rules = [(clear, moved)]
                    slots = range(SLOTS)
                    if t2 in lv.floor:
                        classes[BEYOND] = [box(t2)]
                        rules += [(with_boxes({i: AT_TARGET}), moved) for i in slots]
                        rules += [(with_boxes({i: BEYOND}), moved) for i in slots]
                        rules += [(with_boxes({i: AT_TARGET, j: BEYOND}), blocked)
                                  for i, j in permutations(slots, 2)]
                    else:
                        rules += [(with_boxes({i: AT_TARGET}), blocked) for i in slots]
                subtables.append(chain_subtable(font, [key(n, d)], classes, rules))

    # Boxes. A box moves if the player just walked onto its cell. The backtrack is this
    # group's earlier slots, the player, the previous group's later slots, then this slot.
    SELF, OTHER, PLAYER = 1, 2, 3
    pushed = {d: 4 + i for i, d in enumerate(DIRS)}
    players = [g for n, lv in enumerate(LEVELS) for g in player_at(n, sorted(lv.floor))]
    for me in BOXES + PADS:
        classes = {OTHER: BOXES + PADS, SELF: [me], PLAYER: players}
        rules = []

        def add(player, result):
            for i in range(SLOTS):
                rules.append(([OTHER] * i + [player] + [OTHER] * (SLOTS - 1 - i) + [SELF], result))

        if me in PADS:
            add(PLAYER, index(f"sk_{me}"))
        else:
            x = int(me[4:])
            add(PLAYER, index(f"sk_box_{x}"))
            for d in DIRS:
                t = step(x, d)
                walks = [walk(n, x, d) for n, lv in enumerate(LEVELS) if x in lv.floor and t in lv.floor]
                if walks:
                    classes[pushed[d]] = walks
                    add(pushed[d], index(f"sk_box_{t}"))
        subtables.append(chain_subtable(font, [slot(n) for n in range(len(LEVELS))], classes, rules))
    fill_lookup(font, index("sk_push"), subtables)


# ---------------------------------------------------------------- drawing

CELL = 400
BOARD = (150, 650)            # bottom left
WALL, MAN, BOX, HOME, GOAL = "#7d8791", "#3b82d6", "#c98a3c", "#2f9440", "#f0483e"


def corner(x):
    return BOARD[0] + x % W * CELL, BOARD[1] + (H - 1 - x // W) * CELL


def draw(add, shape, text_rects):
    """add(name, [(colour, or None for the text colour; outline), ...])"""
    def inset(x, a):
        px, py = corner(x)
        return px + a, py + a, px + CELL - a, py + CELL - a

    for n, lv in enumerate(LEVELS):
        near = {q for x in lv.floor for q in range(W * H)
                if abs(q % W - x % W) <= 1 and abs(q // W - x // W) <= 1}
        walls = [inset(x, 8) for x in sorted(near - lv.floor)]
        # Goals are brackets in the cell's corners. As in snake, nothing on the board may
        # overlap a moving piece, because browsers may paint them in any order.
        goals = []
        for x in sorted(lv.goals):
            x1, y1, x2, y2 = inset(x, 12)
            for ax, sx in ((x1, 1), (x2, -1)):
                for ay, sy in ((y1, 1), (y2, -1)):
                    for w, h in ((100, 26), (26, 100)):
                        bx, by = ax + sx * w, ay + sy * h
                        goals.append((min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
        last = n == len(LEVELS) - 1
        for name, text, px in ((board(n), f"LEVEL {n + 1}", 50),
                               (won(n), "ALL SOLVED!" if last else "SOLVED PRESS N", 50 if last else 42)):
            add(name, [(WALL, shape(walls)), (GOAL, shape(goals)),
                       (None, shape(text_rects(text, px, BOARD[0])))])
    for x in FLOOR:
        frame = [inset(x, 50), inset(x, 125)]
        add(box(x), [(BOX, shape(frame, [inset(x, 90)]))])
        add(home(x), [(HOME, shape(frame, [inset(x, 90)]))])
        px, py = corner(x)
        for d in DIRS:
            dx, dy = DELTA[d]
            eyes = []
            for side in (-50, 50):
                ex = px + CELL // 2 + (dx * 60 or side)
                ey = py + CELL // 2 + (-dy * 60 or side)
                eyes.append((ex - 25, ey - 25, ex + 25, ey + 25))
            x1, y1, x2, y2 = inset(x, 60)
            body = [(x1 + 45, y1, x2 - 45, y2), (x1, y1 + 45, x1 + 45, y2 - 45), (x2 - 45, y1 + 45, x2, y2 - 45)]
            add(man(x, d), [(MAN, shape(body, eyes))])
