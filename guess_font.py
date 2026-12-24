"""The guess part of the font.

Tokens, all marks so that rules can pick out just the ones they need:

    wn.<puzzle>          the puzzle number
    wt.<letter>.<state>  a guessed letter: g right place, 0-3 how often the answer has it,
                         p guess not finished, y elsewhere in the word (0 means absent)
    we.<row>             after every fifth letter; ww.<row> if the guess was right

The last one is followed by the empty grid and a key for every letter.
"""
from itertools import combinations
from string import ascii_lowercase as AZ

from chains import IGNORE_BASES
from guess import ANSWERS, COLS, ROWS, WORDS

STATES = "g0123py"


def u(ch): return f"u{ord(ch):04X}"
def number(n): return f"wn.{n:02}"
def lost(n): return f"wl.{n:02}"
def raw(ch): return f"wr.{ch}"
def tile(ch, state): return f"wt.{ch}.{state}"
def row(r): return f"we.{r}"
def won_row(r): return f"ww.{r}"
def keycap(ch, state="u"): return f"wk.{ch}.{state}"


RAWS = [raw(ch) for ch in AZ]
TILES = [tile(ch, s) for s in STATES for ch in AZ]
NUMBERS = [number(n) for n in range(100)]
LABELS = NUMBERS + [lost(n) for n in range(100)] + ["wl.won"]
ROW_ENDS, WINS = [row(r) for r in range(ROWS)], [won_row(r) for r in range(ROWS)]
KEYCAPS = [keycap(ch, s) for ch in AZ for s in "ugya"]
MARKS = RAWS + TILES + LABELS + ROW_ENDS + WINS + KEYCAPS + ["weq", "wx", "wnx", "wf"]
TIMES = {ch: sorted({w.count(ch) for w in ANSWERS} - {0}) for ch in AZ}


def blanks():
    return RAWS + [tile(ch, s) for s in "123" for ch in AZ] + ROW_ENDS + WINS + ["weq", "wx", "wnx"]


def group(glyphs):
    return "[" + " ".join(glyphs) + "]"


def features(out, lookup):
    def single(name, pairs):
        lookup(name, [f"sub {a} by {b};" for a, b in pairs], run=False)

    def manual(name, run=False):       # filled in by add_rules()
        lookup(name, ["sub wx by wx;"], run=run)

    out.append(f"@WN = {group(NUMBERS)};")
    letters = [ch for a in AZ for ch in (a, a.upper())]
    after = group(NUMBERS + RAWS)

    # 1. The word "guess" starts puzzle 0. Letters are guesses and digits pick a puzzle.
    #    Both are in one lookup so that during a game "guess" is a guess like any other.
    lookup("gu_boot", [f"sub {' '.join(map(u, w))} by {number(0)};" for w in WORDS], run=False)
    single("gu_raw", [(u(ch), raw(ch.lower())) for ch in letters])
    single("gu_digit", [(u(str(d)), number(d)) for d in range(10)])
    rules = [f"sub {after} {group(map(u, letters))}' lookup gu_raw;"]
    for n in range(10):
        single(f"gu_digit_{n}", [(u(str(d)), number(n * 10 + d)) for d in range(10)])
        rules.append(f"sub {number(n)} {group(u(str(d)) for d in range(10))}' lookup gu_digit_{n};")
    rules.append(f"sub {after} {group(u(str(d)) for d in range(10))}' lookup gu_digit;")
    for w in WORDS:
        first, *rest = map(u, w)
        rules.append(f"sub {first}' lookup gu_boot {' '.join(g + chr(39) for g in rest)};")
    lookup("gu_read_keys", rules)

    # 2. The end of the game's text gets the grid, the keys and the width.
    keys = " ".join(keycap(ch) for ch in AZ)
    lookup("gu_add_board", [f"sub {g} by {g} wf {keys} WIDTH;" for g in NUMBERS + RAWS], run=False)
    lookup("gu_board", [f"ignore sub {after}' {after};", f"sub {after}' lookup gu_add_board;"])

    # 3. Look up each letter in the answer, and see if the guess was right.
    for s in "g0123":
        single(f"gu_to_{s}", [(raw(ch), tile(ch, s)) for ch in AZ])
    single("gu_to_x", [(g, "wx") for g in RAWS])
    lookup("gu_row_end", [f"sub {g} by {g} weq;" for g in RAWS], run=False)
    for r in range(ROWS):
        single(f"gu_row_{r}", [("weq", row(r))])
    single("gu_win", list(zip(ROW_ENDS, WINS)))
    for name in ["count_row", "check_win"] + [f"grade_{c}" for c in range(COLS)]:
        manual(f"gu_{name}")
    manual("gu_play", run=True)

    # 4. Settle letters in the wrong place, using up right ones first.
    single("gu_to_p", [(tile(ch, s), tile(ch, "p")) for s in STATES for ch in AZ])
    single("gu_to_y", [(tile(ch, s), tile(ch, "y")) for s in "123" for ch in AZ])
    single("gu_to_absent", [(tile(ch, s), tile(ch, "0")) for s in "123" for ch in AZ])
    manual("gu_pending", run=True)
    manual("gu_misplaced", run=True)

    # 5. Hide earlier games, then draw the keys and the line of text.
    single("gu_to_nx", [(g, "wnx") for g in NUMBERS])
    single("gu_to_hidden", [(g, "wx") for g in TILES + ROW_ENDS + WINS])
    manual("gu_hide_numbers", run=True)
    lookup("gu_hide", [f"sub [wnx wx] {group(TILES + ROW_ENDS + WINS)}' lookup gu_to_hidden;"])
    for s, new in (("g", "g"), ("y", "y"), ("0", "a")):
        single(f"gu_key_{new}", [(keycap(ch), keycap(ch, new)) for ch in AZ])
        for ch in AZ:
            manual(f"gu_keys_{new}_{ch}", run=True)
    single("gu_to_won", [(g, "wl.won") for g in NUMBERS])
    single("gu_to_lost", [(number(n), lost(n)) for n in range(100)])
    manual("gu_label", run=True)


def positions():
    """GPOS: tiles are drawn in the top left corner and moved to their place."""
    out, rules = [f"@WT = {group(TILES)};", f"@WL = {group(LABELS)};"], []
    for r in range(ROWS):
        before = f"[{row(r - 1)} {won_row(r - 1)}]" if r else "@WL"
        for c in range(COLS):
            if r or c:
                out.append(f"lookup gu_at_{r}_{c} {{ pos @WT <{c * TILE} {-r * TILE} 0 0>; }} gu_at_{r}_{c};")
                rules.append(f"pos {before} {'@WT ' * c}@WT' lookup gu_at_{r}_{c};")
    out.append("lookup gu_place {" + " ".join(rules) + "} gu_place;")
    return "\n".join(out) + "\nfeature mark { lookup gu_place; } mark;"


def add_rules(ctx):
    rule, fill = ctx.rule, ctx.fill
    ctx.marks += MARKS
    START = NUMBERS + ROW_ENDS[:-1]

    fill("gu_play", [rule([["wx"] + WINS + ROW_ENDS[-1:]], [RAWS], [(0, "gu_to_x")])]
         + [rule([TILES] * c + [START], [RAWS], [(0, f"gu_grade_{c}")]) for c in range(COLS - 1)]
         + [rule([TILES] * (COLS - 1) + [START], [RAWS], [
             (0, "gu_row_end"), (0, f"gu_grade_{COLS - 1}"), (1, "gu_count_row"), (1, "gu_check_win")])])
    for c in range(COLS):
        rules = []
        for ch in AZ:
            right = [number(n) for n, w in enumerate(ANSWERS) if w[c] == ch]
            if right:
                rules.append(rule([right], [raw(ch)], [(0, "gu_to_g")]))
            for k in TIMES[ch]:
                has = [number(n) for n, w in enumerate(ANSWERS) if w.count(ch) == k]
                rules.append(rule([has], [raw(ch)], [(0, f"gu_to_{k}")]))
        fill(f"gu_grade_{c}", rules + [rule([], [RAWS], [(0, "gu_to_0")])], IGNORE_BASES, NUMBERS + RAWS)
    fill("gu_count_row", [rule([NUMBERS], ["weq"], [(0, "gu_row_0")])] + [
        rule([row(r)], ["weq"], [(0, f"gu_row_{r + 1}")]) for r in range(ROWS - 1)],
         IGNORE_BASES, NUMBERS + ROW_ENDS + ["weq"])
    fill("gu_check_win", [rule([[tile(ch, "g") for ch in AZ]] * COLS, [ROW_ENDS], [(0, "gu_win")])])

    before, after = NUMBERS + ROW_ENDS, ROW_ENDS + WINS
    fill("gu_pending", [rule([TILES] * c + [before], [TILES], [], [TILES] * (COLS - 1 - c) + [after])
                        for c in range(COLS)] + [rule([], [TILES], [(0, "gu_to_p")])])
    rules = []
    for ch in AZ:
        used = {"left": [tile(ch, "g"), tile(ch, "y")], "right": [tile(ch, "g")]}
        other = {side: [g for g in TILES if g not in used[side]] for side in used}
        for k in TIMES[ch]:
            for c in range(COLS):
                for count in range(k):
                    for where in combinations([i for i in range(COLS) if i != c], count):
                        cells = [(used if i in where else other)["left" if i < c else "right"] for i in range(COLS)]
                        rules.append(rule(cells[:c][::-1] + [before], [tile(ch, str(k))], [(0, "gu_to_y")],
                                          cells[c + 1:]))
    rules.append(rule([], [[tile(ch, s) for s in "123" for ch in AZ]], [(0, "gu_to_absent")]))
    fill("gu_misplaced", rules)

    fill("gu_hide_numbers", [rule([], [NUMBERS], [(0, "gu_to_nx")], [NUMBERS])], IGNORE_BASES, NUMBERS)
    for s, new in (("g", "g"), ("y", "y"), ("0", "a")):
        for ch in AZ:
            fill(f"gu_keys_{new}_{ch}", [rule([tile(ch, s)], [keycap(ch)], [(0, f"gu_key_{new}")])],
                 IGNORE_BASES, [tile(ch, s), keycap(ch)])
    fill("gu_label", [rule([], [NUMBERS], [(0, "gu_to_won")], [ROW_ENDS] * r + [WINS]) for r in range(ROWS)]
         + [rule([], [NUMBERS], [(0, "gu_to_lost")], [ROW_ENDS] * ROWS)], IGNORE_BASES, NUMBERS + ROW_ENDS + WINS)


# ---------------------------------------------------------------- drawing

TILE, LEFT, BOTTOM = 500, 150, 600
RING, INNER = 8, 24           # a tile's outline; the fill starts inside it
COLORS = {"g": "#2f9440", "y": "#c9971a", "a": "#7d8791"}


def draw(add, shape, text_rects):
    top = BOTTOM + (ROWS - 1) * TILE

    def square(x, y, size, a):
        return x + a, y + a, x + size - a, y + size - a

    cells = [(LEFT + c * TILE, BOTTOM + r * TILE) for r in range(ROWS) for c in range(COLS)]
    add("wf", [(COLORS["a"], shape([square(x, y, TILE, RING) for x, y in cells],
                                   [square(x, y, TILE, INNER) for x, y in cells]))])
    for i, ch in enumerate(AZ):
        letter = text_rects(ch.upper(), 50, LEFT + TILE // 2 - 125, top + TILE // 2 - 175)
        add(tile(ch, "p"), [(None, shape(letter))])
        add(tile(ch, "0"), [(COLORS["a"], shape(letter))])
        for state, color in (("g", "g"), ("y", "y")):
            add(tile(ch, state), [(COLORS[color], shape([square(LEFT, top, TILE, INNER)], letter))])
        x, y = 2830 + i % 4 * 240, BOTTOM + 2570 - i // 4 * 330
        letter = text_rects(ch.upper(), 28, x + 50, y + 62)
        add(keycap(ch), [(None, shape(letter))])
        # Shapes tell the states apart too, so that a palette with few colours still works.
        add(keycap(ch, "a"), [(COLORS["a"], shape([(x + 95, y + 135, x + 145, y + 185)]))])
        for state in "gy":
            add(keycap(ch, state), [(COLORS[state], shape([(x + 5, y, x + 235, y + 320)], letter))])
    for n, answer in enumerate(ANSWERS):
        add(number(n), [(None, shape(text_rects(f"GUESS {n}", 50, LEFT)))])
        add(lost(n), [(None, shape(text_rects(f"IT WAS {answer.upper()}", 48, LEFT)))])
    add("wl.won", [(COLORS["g"], shape(text_rects("SOLVED!", 50, LEFT)))])
