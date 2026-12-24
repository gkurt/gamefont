"""Builds a font that plays games using nothing but layout rules.

This file has snake, the letters and the assembly; the other games and the menu are
in their own *_font.py files.

While a game of snake is running, every move is a pair of zero-width tokens:

    c.<cell>.<dir>   where the head went on that move
    s.<score>.<dir>  the score after it (which also decides where the food is)

Both are state machines run by contextual lookups: a lookup walks the text left to
right and its backtrack sees glyphs it has already replaced, so each token is
computed from the one before. The snake's body needs no state of its own: it is the
last N head positions. The rules are in the order they run in `features()`.
"""
from pathlib import Path

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

import dino_font
import sokoban_font
import blocks_font
import guess_font
import menu_font
from chains import Contexts, chain_subtable, fill_lookup
from game import (DELTA, FOOD, H, KEYS, MAX_SCORE, OPPOSITE, RESTART, START_CELLS,
                  START_LEN, STATES, TICK, W, WORDS, step)
from pixels import COLUMNS, text_rects

OUT = Path(__file__).parent / "dist"
FAMILY = "GameFont"
CELLS, DIRS = range(W * H), "UDLR"
NAMES = WORDS + sokoban_font.WORDS + blocks_font.WORDS + guess_font.WORDS + dino_font.WORDS + menu_font.WORDS
MAX_LEN = START_LEN + MAX_SCORE
BITE_DISTANCES = range(4, MAX_LEN, 2)   # a grid walk only returns after an even count

# ---------------------------------------------------------------- glyph names


def u(ch): return f"u{ord(ch):04X}"
def c(cell, d): return f"c.{cell:03}.{d}"        # move token, drawn as body
def head(cell, d): return f"h.{cell:03}.{d}"
def crash(cell, d): return f"k.{cell:03}.{d}"    # head of a dead snake
def tail(cell): return f"t.{cell:03}"
def s(state): return f"s.{state[0]:02}.{state[1]}"   # score, food and score line
def over(state): return f"g.{state[0]:02}.{state[1]}"  # same, game over


# START  the word "snake"             B     start of a game; draws the board
# SQ     score not computed yet       X/XS  move/score after death
# Rn     score slot of a body segment with n more behind it
# H, XH  score slot of a segment that should not be drawn
BLANKS = ["START", "SQ", "mU", "mD", "mL", "mR", "mTick", "X", "XS", "XH", "H", "NUL"]
BLANKS += [f"R{n}" for n in range(MAX_LEN - 1)]

# ---------------------------------------------------------------- GSUB


def features():
    out = ["languagesystem DFLT dflt;", "languagesystem latn dflt;"]
    for d in DIRS:
        out.append(f"@m{d} = [m{d} {' '.join(c(x, d) for x in CELLS)}];")
    for x in CELLS:
        out.append(f"@c{x} = [{' '.join(c(x, d) for d in DIRS)}];")
    out += [
        f"@C = [{' '.join(f'@c{x}' for x in CELLS)}];",
        f"@H = [{' '.join(head(x, d) for x in CELLS for d in DIRS)}];",
        f"@K = [{' '.join(crash(x, d) for x in CELLS for d in DIRS)}];",
        f"@T = [{' '.join(tail(x) for x in CELLS for _ in DIRS)}];",
        f"@S = [{' '.join(map(s, STATES))}];",
        f"@G = [{' '.join(map(over, STATES))}];",
        f"@R = [{' '.join(f'R{n}' for n in range(MAX_LEN - 1))}];",
        "@M = [mU mD mL mR];",
    ]
    names, ordered = [], []

    def lookup(name, rules, run=True):
        out.append(f"lookup {name} {{\n  " + "\n  ".join(rules) + f"\n}} {name};")
        names.append(name)
        if run:
            ordered.append(name)

    # While text is being typed, browsers keep glyphs they already have unless the shaper says
    # they are unsafe to split, and would only look at the last letter of a name. A rule that
    # matches makes its letters unsafe to split, even if it does nothing.
    starts = sorted({w[:n] for w in NAMES for n in range(2, len(w))}, key=len, reverse=True)
    lookup("hold_names", [f"ignore sub {u(w[0])}' {' '.join(map(u, w[1:]))};" for w in starts])

    # Picking a game in the menu types its name, so this comes before every game.
    menu_font.features(out, lookup)

    # Before the other games, so that the guess game can use other games' names as guesses.
    guess_font.features(out, lookup)

    # 1. The word "snake" starts a game.
    lookup("boot", [f"sub {' '.join(map(u, w))} by START;" for w in WORDS])

    # 2. Letters right after a game token are moves. Anything else ends the game.
    lookup("moves", [f"sub {u(k)} by m{d} SQ;" for d in DIRS for k in KEYS[d]]
           + [f"sub {u(TICK)} by mTick SQ;"], run=False)
    lookup("restart", [f"sub {u(k)} by START;" for k in RESTART], run=False)
    keys = " ".join(u(k) for d in DIRS for k in KEYS[d])
    lookup("read_keys", [
        f"sub [START SQ] [{keys} {u(TICK)}]' lookup moves;",
        f"sub [START SQ] [{' '.join(map(u, RESTART))}]' lookup restart;",
    ])

    # 3. A new game is a board and the starting snake.
    lookup("new_game", ["sub START by B " + " ".join(f"{c(x, 'R')} SQ" for x in START_CELLS) + ";"])

    # 4. A tick keeps going straight. So does trying to reverse.
    for d in DIRS:
        lookup(f"keep_{d}", [f"sub m{OPPOSITE[d]} by m{d};", f"sub mTick by m{d};"], run=False)
    lookup("no_reverse", [f"sub @m{d} SQ [m{OPPOSITE[d]} mTick]' lookup keep_{d};" for d in DIRS])

    # 5. State machine: head position. X means it hit a wall, and is final.
    for x in CELLS:
        rules = []
        for d in DIRS:
            n = step(x, d)
            rules.append(f"sub m{d} by {'X' if n is None else c(n, d)};")
        lookup(f"from_{x}", rules, run=False)
    lookup("to_X", ["sub @M by X;"], run=False)
    lookup("walk", [f"sub @c{x} SQ @M' lookup from_{x};" for x in CELLS]
           + ["sub X SQ @M' lookup to_X;"])

    # 6. State machine: score. It goes up when the head is on the current food.
    for st in STATES:
        lookup(f"score_{st[0]}{st[1]}", [f"sub SQ by {s(st)};"], run=False)
    lookup("score_X", ["sub SQ by XS;"], run=False)
    rules = ["sub B @C SQ' lookup score_0R;", "sub X SQ' lookup score_X;"]
    for st in STATES:
        if st in FOOD:
            rules += [f"sub {s(st)} {c(FOOD[st], d)} SQ' lookup score_{st[0] + 1}{d};" for d in DIRS]
        rules.append(f"sub {s(st)} @C SQ' lookup score_{st[0]}{st[1]};")
    lookup("eat", rules)

    # 7. Biting yourself: the head's cell was last visited k moves ago and the snake is
    #    longer than k. bite_k does the length check; add_bite_rules() finds k.
    for k in BITE_DISTANCES:
        longer = [st for st in STATES if START_LEN + st[0] > k]
        lookup(f"bite_{k}", [f"sub {s(st)} by {over(st)};" for st in longer], run=False)
    lookup("bite", [f"sub {c(0, 'U')}' lookup bite_4 @S;"])   # placeholder

    # 8. Nothing happens after death.
    lookup("freeze_c", ["sub @C by X;"], run=False)
    lookup("freeze_s", ["sub @S by XS;", "sub @G by XS;"], run=False)
    lookup("freeze", ["sub [@G XS] @C' lookup freeze_c;", "sub X [@S @G]' lookup freeze_s;"])

    # 9. Right to left: count body segments back from the last move, then hide the rest.
    rules = ["rsub [@S @G]' B by H;", "rsub XS' B by XH;",
             "rsub XS' X XH by XH;", "rsub [@S @G]' X XH by H;",
             "rsub @S' @C [R0 H] by H;"]
    for n in range(1, MAX_LEN - 1):
        rules.append(f"rsub @S' @C R{n} by R{n - 1};")
    for j in range(MAX_SCORE + 1):
        final = " ".join(s(st) for st in STATES if st[0] == j)
        final += " " + " ".join(over(st) for st in STATES if st[0] == j)
        rules.append(f"rsub @S' @C [{final}] by R{START_LEN + j - 2};")
    lookup("body", rules)

    # 10. Pick what each move looks like.
    lookup("to_nul", ["sub @C by NUL;"], run=False)
    lookup("to_tail", ["sub @C by @T;"], run=False)
    lookup("to_crash", ["sub @C by @K;"], run=False)
    lookup("to_head", ["sub @C by @H;"], run=False)
    lookup("dress", [
        "sub @C' lookup to_nul H;",
        "sub @C' lookup to_tail R0;",
        "sub @C' lookup to_crash @G;",
        "sub @C' lookup to_crash @S X;",
        "sub @C' lookup to_head @S;",
    ])
    lookup("to_over", ["sub @S by @G;"], run=False)
    lookup("game_over", ["sub @S' lookup to_over X;"])

    sokoban_font.features(out, lookup)
    blocks_font.features(out, lookup)
    dino_font.features(out, lookup)

    # The same again for the games themselves. HarfBuzz does not mark letters while a lookup
    # is adding glyphs, so this one, filled in by build(), changes nothing.
    lookup("hold_games", ["sub NUL by NUL;"])

    # ccmp rather than liga/calt: it stays on when ligatures are switched off.
    out.append("feature ccmp {\n" + "\n".join(f"  lookup {n};" for n in ordered) + "\n} ccmp;")
    out += [blocks_font.positions(), guess_font.positions()]
    return "\n".join(out), names


def add_bite_rules(font, names):
    """Fills in the "bite" lookup, one subtable per cell."""
    scores, moves = [s(st) for st in STATES], [c(x, d) for x in CELLS for d in DIRS]
    SCORE, ELSEWHERE, HERE = 1, 2, 3
    subtables = []
    for x in CELLS:
        here = [c(x, d) for d in DIRS]
        # The backtrack alternates scores and moves, nearest first.
        rules = [([SCORE, ELSEWHERE] * (k - 1) + [SCORE, HERE], names.index(f"bite_{k}"))
                 for k in BITE_DISTANCES]
        subtables.append(chain_subtable(font, here, {SCORE: scores, ELSEWHERE: moves, HERE: here},
                                        rules, second=scores))
    fill_lookup(font, names.index("bite"), subtables)


# ---------------------------------------------------------------- drawing

UPM, PX = 1000, 100           # text pixel
CELL, X0, Y0 = 300, 150, 600  # board geometry; the score line sits on the baseline
ASCENT, DESCENT = Y0 + H * CELL + 100, -250
BOARD_ADVANCE = X0 * 2 + W * CELL
OVER_ADVANCE = BOARD_ADVANCE + 50   # lets a page see that the game ended by measuring the text
# Readable on both light and dark pages; the frame and text use the text colour.
PALETTE = ["#4caf57", "#2f9440", "#e0801f", "#f0483e"]
BODY, HEAD, DEAD, FOOD_COLOR = range(4)
PALETTE += ["#7d8791", "#3b82d6", "#c98a3c"]   # sokoban
PARTS = [blocks_font, guess_font, dino_font]
PALETTE += [c for part in PARTS for c in part.COLORS.values() if c not in PALETTE]
FOREGROUND = 0xFFFF           # the text colour


def corner(cell):
    return X0 + cell % W * CELL, Y0 + (H - 1 - cell // W) * CELL


def shape(rects, holes=()):
    pen = TTGlyphPen(None)
    for group, hole in ((rects, False), (holes, True)):
        for x1, y1, x2, y2 in group:
            pts = [(x1, y1), (x1, y2), (x2, y2), (x2, y1)]
            pen.moveTo(pts[0])
            for p in (pts[:0:-1] if hole else pts[1:]):
                pen.lineTo(p)
            pen.closePath()
    return pen.glyph()


def composite(glyphs, *names):
    pen = TTGlyphPen(glyphs)
    for n in names:
        pen.addComponent(n, (1, 0, 0, 1, 0, 0))
    return pen.glyph()


GAP = 30                      # between a body segment and the edge of its cell


def segment(cell, d=None, inset=GAP):
    """A body square; with a direction, joined to the segment it came from."""
    x, y = corner(cell)
    x1, y1, x2, y2 = x + inset, y + inset, x + CELL - inset, y + CELL - inset
    if d == "R":
        x1 = x - GAP
    elif d == "L":
        x2 = x + CELL + GAP
    elif d == "D":
        y2 = y + CELL + GAP
    elif d == "U":
        y1 = y - GAP
    return [(x1, y1, x2, y2)]


def eyes(cell, d, closed):
    x, y = corner(cell)
    mid = CELL // 2
    dx, dy = DELTA[d]
    out = []
    for side in (-55, 55):
        ex = x + mid + (dx * 45 if dx else side)
        ey = y + mid + (-dy * 45 if dy else side)
        w, h = (35, 10) if closed else (22, 22)
        out.append((ex - w, ey - h, ex + w, ey + h))
    return out


def label(state, is_over):
    score = state[0]
    if is_over:
        return f"GAME OVER {score:02}"
    if score == MAX_SCORE:
        return "YOU WIN!"
    return f"SCORE {score:02}" if score else "WASD TO MOVE"


def draw():
    glyphs, colors, advances = {}, {}, {}
    glyphs[".notdef"] = shape([(50, 0, 450, 700)], [(120, 70, 380, 630)])
    advances[".notdef"] = 600
    for ch in COLUMNS:
        glyphs[u(ch)] = shape(text_rects(ch, PX, 50))
        advances[u(ch)] = 600
    for n in BLANKS:
        glyphs[n] = shape([])

    # Frame plus dots at the cell corners. Nothing here may overlap the snake: browsers
    # drawing on the GPU can paint big glyphs like this one after the small ones.
    x2, y2, f = X0 + W * CELL, Y0 + H * CELL, 40
    glyphs["B"] = shape(
        [(X0 - f, Y0 - f, x2 + f, y2 + f)]
        + [(x - 12, y - 12, x + 12, y + 12)
           for x in range(X0 + CELL, x2, CELL) for y in range(Y0 + CELL, y2, CELL)],
        [(X0, Y0, x2, y2)])

    def add(name, color, *outline):
        # The colour layer needs its own glyph: browsers skip one that refers to itself.
        glyphs["o." + name] = shape(*outline)
        glyphs[name] = composite(glyphs, "o." + name)
        colors[name] = [("o." + name, color)]

    for x in CELLS:
        add(tail(x), BODY, segment(x))
        px, py = corner(x)
        glyphs[f"food.{x:03}"] = shape([(px + 60, py + 110, px + 240, py + 190),
                                        (px + 110, py + 60, px + 190, py + 240)])
        for d in DIRS:
            add(c(x, d), BODY, segment(x, d))
            add(head(x, d), HEAD, segment(x, d, 15), eyes(x, d, False))
            add(crash(x, d), DEAD, segment(x, d, 15), eyes(x, d, True))

    for st in STATES:
        for name, is_over in ((s(st), False), (over(st), True)):
            text = label(st, is_over)
            line = "label." + "".join(ch if ch.isalnum() else "_" for ch in text)
            if line not in glyphs:
                glyphs[line] = shape(text_rects(text, 50, X0))
            parts, layers = [line], [(line, FOREGROUND)]
            if st in FOOD:
                food = f"food.{FOOD[st]:03}"
                parts.append(food)
                layers.append((food, FOOD_COLOR))
            glyphs[name] = composite(glyphs, *parts)
            colors[name] = layers
            advances[name] = OVER_ADVANCE if is_over else BOARD_ADVANCE

    # The other games.
    for n in sokoban_font.blanks() + [g for part in PARTS for g in part.blanks()] + ["WIDTH", "WIDER", menu_font.HIDDEN]:
        glyphs[n] = shape([])
    advances["WIDTH"], advances["WIDER"] = BOARD_ADVANCE, OVER_ADVANCE
    advances.update(dict.fromkeys(menu_font.SCREENS, BOARD_ADVANCE))

    def add_layers(name, layers):
        parts = []
        for i, (color, outline) in enumerate(layers):
            glyphs[f"o{i}.{name}"] = outline
            parts.append((f"o{i}.{name}", FOREGROUND if color is None else PALETTE.index(color)))
        glyphs[name] = composite(glyphs, *(p for p, _ in parts))
        if parts:
            colors[name] = parts

    sokoban_font.draw(add_layers, shape, text_rects)
    for part in PARTS + [menu_font]:
        part.draw(add_layers, shape, text_rects)
    return glyphs, colors, advances


def build():
    glyphs, colors, advances = draw()
    order = [".notdef"] + [g for g in glyphs if g != ".notdef"]
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(ch): u(ch) for ch in COLUMNS} | {0xA0: u(" ")})
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    fb.setupHorizontalMetrics({g: (advances.get(g, 0), getattr(glyf[g], "xMin", 0)) for g in order})
    fb.setupHorizontalHeader(ascent=ASCENT, descent=DESCENT)
    fb.setupNameTable({"familyName": FAMILY, "styleName": "Regular",
                       "uniqueFontIdentifier": "GameFont-Regular-1.6", "fullName": FAMILY,
                       "psName": "GameFont-Regular", "version": "Version 1.600"})
    fb.setupOS2(version=4, sTypoAscender=ASCENT, sTypoDescender=DESCENT, sTypoLineGap=0,
                usWinAscent=ASCENT, usWinDescent=-DESCENT, sxHeight=500, sCapHeight=700,
                fsSelection=0x40 | 0x80)
    fb.setupPost()
    font = fb.font
    font["COLR"] = buildCOLR(colors, version=0, glyphMap=font.getReverseGlyphMap())
    font["CPAL"] = buildCPAL([[tuple(int(p[i:i + 2], 16) / 255 for i in (1, 3, 5)) + (1.0,)
                               for p in PALETTE]])
    fea, names = features()
    addOpenTypeFeaturesFromString(font, fea)
    assert len(font["GSUB"].table.LookupList.Lookup) == len(names)
    add_bite_rules(font, names)
    sokoban_font.add_push_rules(font, names)
    ctx = Contexts(font, names)
    for part in PARTS:
        part.add_rules(ctx)
    letters = set(map(u, COLUMNS))
    pieces = [g for g in order if g != ".notdef" and g not in letters]
    ctx.fill("hold_games", [ctx.rule([pieces], [pieces], [])])
    ctx.finish()

    OUT.mkdir(exist_ok=True)
    font.save(OUT / "GameFont.ttf")
    web = TTFont(OUT / "GameFont.ttf")
    web["post"].formatType = 3.0      # glyph names are only useful for debugging
    web.flavor = "woff2"
    web.save(OUT / "GameFont.woff2")
    for p in sorted(OUT.glob("GameFont.*")):
        print(f"{p.name}: {p.stat().st_size / 1024:.0f} KB")
    print(len(order), "glyphs,", len(font["GSUB"].table.LookupList.Lookup), "lookups")


if __name__ == "__main__":
    build()
