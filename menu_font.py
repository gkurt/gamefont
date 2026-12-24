"""The title screen and menu: type "gamefont", then x to start and pick a game.

One token is one screen: mt.<n> is a frame of the title, mm.<n> the menu with row n
selected, ms.<n> the start screen of game n, with its keys. Each key turns into the screen after it. Starting a game turns the key into the
letters of that game's name, and the game's own rules take it from there, so this has to
run before them.
"""
from game import KEYS, TICK

WORDS = ("gamefont", "Gamefont", "GameFont", "GAMEFONT")
PICKS = ("snake", "sokoban", "blocks", "guess", "dino")
UP, DOWN, IDLE = KEYS["U"], KEYS["D"], KEYS["L"] + KEYS["R"]
SELECT = "xX"
DROP, LOOP = 6, 16            # ticks: the logo comes down, then a snake keeps crossing


def u(ch): return f"u{ord(ch):04X}"
def title(n): return f"mt.{n:02}"
def menu(n): return f"mm.{n}"
def start(n): return f"ms.{n}"


HIDDEN = "mx"                 # a screen that has been left
TITLES = [title(n) for n in range(DROP + LOOP)]
MENUS = [menu(n) for n in range(len(PICKS))]
STARTS = [start(n) for n in range(len(PICKS))]
SCREENS = TITLES + MENUS + STARTS
NAME = {"title": title, "menu": menu, "start": start}


def after(screen, key):
    """The screen after a key: (a kind in NAME, n), ("pick", n) to play, or None if the menu ends."""
    kind, n = screen
    if kind == "title":
        if key == TICK:
            return "title", n + 1 if n + 1 < DROP + LOOP else DROP
        return ("menu", 0) if key in UP + DOWN + IDLE + SELECT else None
    if kind == "start":
        if key in SELECT:
            return "pick", n
        if key in KEYS["L"]:
            return "menu", n
        return ("start", n) if key in UP + DOWN + IDLE + TICK else None
    if key in SELECT:
        return "start", n
    if key in UP + DOWN:
        return "menu", (n + (1 if key in DOWN else -1)) % len(PICKS)
    return ("menu", n) if key in IDLE + TICK else None


def features(out, lookup):
    keys = UP + DOWN + IDLE + SELECT + TICK
    rules = []
    for kind, names in (("title", TITLES), ("menu", MENUS), ("start", STARTS)):
        for n, name in enumerate(names):
            subs = []
            for key in keys:
                to, m = after((kind, n), key)
                new = NAME[to](m) if to != "pick" else \
                    " ".join([HIDDEN, *map(u, PICKS[m])])
                subs.append(f"sub {u(key)} by {new};")
            lookup(f"from_{name.replace('.', '_')}", subs, run=False)
            rules.append(f"sub {name} [{' '.join(map(u, keys))}]' lookup from_{name.replace('.', '_')};")
    lookup("menu_boot", [f"sub {' '.join(map(u, w))} by {title(0)};" for w in WORDS])
    lookup("menu_walk", rules)
    lookup("menu_hide", [f"sub [{' '.join(SCREENS)}] by {HIDDEN};"], run=False)
    lookup("menu_left", [f"sub [{' '.join(SCREENS)}]' lookup menu_hide [{' '.join([HIDDEN, *SCREENS])}];"])


# ---------------------------------------------------------------- drawing

X0, Y0, CELL, W, H = 150, 600, 300, 12, 10     # the same frame as snake's
GREEN, DARK, RED, BROWN, BLUE, GOLD = "#4caf57", "#2f9440", "#f0483e", "#c98a3c", "#22a7c4", "#c9971a"
ICONS = {
    "snake": (GREEN, ["#######", "#.....#", "#.###.#", "#.#.#.#", "#.#...#", "#.#####", "#......"]),
    "sokoban": (BROWN, ["#######", "#.....#", "#.###.#", "#.###.#", "#.###.#", "#.....#", "#######"]),
    "blocks": (BLUE, ["..###..", "..###..", "..###..", "#######", "#######", "#######", "......."]),
    "guess": (GOLD, ["#######", "##...##", "####.##", "###..##", "#######", "###.###", "#######"]),
    "dino": (DARK, ["...####", "...#.##", "...####", "#..##..", "######.", ".####..", "..#.#.."]),
}

HELP = {                      # up to four characters for the keys, seven for what they do
    "snake": [("WASD", "TURN"), ("R", "RESTART")],
    "sokoban": [("WASD", "MOVE"), ("N", "NEXT"), ("1-8", "LEVEL"), ("R", "RESTART")],
    "blocks": [("A D", "MOVE"), ("W", "TURN"), ("S", "DOWN"), ("X", "DROP"), ("R", "RESTART")],
    "guess": [("A-Z", "GUESS"), ("0-99", "PUZZLE")],
    "dino": [("W", "JUMP"), ("S", "DUCK"), ("R", "RESTART")],
}


def art(rows, x, y, px):
    """Rectangles for rows of #, with (x, y) as the bottom left corner."""
    rects = []
    for r, row in enumerate(rows):
        c = 0
        while c < len(row):
            start = c
            while c < len(row) and row[c] == "#":
                c += 1
            if c > start:
                top = y + (len(rows) - r) * px
                rects.append((x + start * px, top - px, x + c * px, top))
            c += 1
    return rects


def draw(add, shape, text_rects):
    x2, y2, f = X0 + W * CELL, Y0 + H * CELL, 40
    frame = [(X0 - f, Y0 - f, x2 + f, y2 + f)]
    logo_x, top, rest = X0 + (W * CELL - 47 * 70) // 2, y2 - 700, Y0 + 1550

    def label(text):
        return text_rects(text, 50, X0)

    for n, name in enumerate(TITLES):
        loop = n - DROP
        logo = text_rects("GAMEFONT", 70, logo_x, top - (top - rest) * min(n, DROP) // DROP)
        words = [] if loop >= 0 and loop // 4 % 2 else label("X TO START")
        layers = [(None, shape(frame + logo + words, [(X0, Y0, x2, y2)]))]
        if loop >= 0:
            def cell(col, a):
                return X0 + col * CELL + a, Y0 + CELL + a, X0 + (col + 1) * CELL - a, Y0 + 2 * CELL - a

            body = [c for c in range(loop - 3, loop) if 0 <= c < W]
            if body:
                x1, y1, _, y3 = cell(body[0], 30)
                layers.append((GREEN, shape([(x1, y1, cell(body[-1], 0)[2], y3)])))
            if loop < W:
                x1, y1, x3, y3 = cell(loop, 15)
                x1 -= 15 * bool(body)      # joined to the body
                eyes = [(x1 + 190, y1 + s, x1 + 235, y1 + s + 45) for s in (60, 165)]
                layers.append((DARK, shape([(x1, y1, x3, y3)], eyes)))
        add(name, layers)

    for n, name in enumerate(MENUS):
        holes, solid, icons = [(X0, Y0, x2, y2)], frame + label("X TO SELECT"), []
        for i, game in enumerate(PICKS):
            y = y2 - 150 - (i + 1) * 540
            words = text_rects(game.upper(), 50, X0 + 900, y + 95)
            if i == n:
                solid.append((X0 + 720, y, x2 - 120, y + 540))
                holes += words
            else:
                solid += words
            color, rows = ICONS[game]
            icons.append((color, shape(art(rows, X0 + 190, y + 95, 50))))
        add(name, [(None, shape(solid, holes)), *icons])

    for name, game in zip(STARTS, PICKS):
        color, rows = ICONS[game]
        heading = text_rects(game.upper(), 60, X0 + 810, y2 - 640)
        solid, holes = frame + heading + label("X TO PLAY"), [(X0, Y0, x2, y2)]
        for i, (keys, action) in enumerate(HELP[game]):
            y = y2 - 1160 - i * 410
            solid.append((X0 + 190, y - 50, X0 + 250 + len(keys) * 240, y + 330))
            holes += text_rects(keys, 40, X0 + 240, y)
            solid += text_rects(action, 40, X0 + 1500, y)
        add(name, [(None, shape(solid, holes)), (color, shape(art(rows, X0 + 190, y2 - 645, 60)))])
