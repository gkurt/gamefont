"""The tetris part of the font.

Every move is three tokens: the piece's kind (type, rotation, column), its height, and
an end marker. When a piece lands they are followed by a whole new board:

    tb.<lines>  th.<bits> x 40   line count, then each row as two halves of 5 cells
    tg.<bag>.<type>              the queue
    tk.<kind> ty.<height> tz.n   the next piece

The board is made of base glyphs and the rest are marks. Lookup flags make a rule skip
either sort, so a move can look past any number of earlier moves to the last board, and
boards only have to be written when they change.
"""
from chains import IGNORE_BASES, IGNORE_MARKS, chain_subtable
from game import RESTART
from tetris import (H, HALF, KEYS, KINDS, MAX_LINES, QUEUES, SHAPES, SPIN_KINDS, SPIN_ROWS,
                    START_QUEUE, START_TYPE, TYPES, W, WORDS, cells, draw_next, spawn, turned)

SLOTS = 2 * H
HEIGHTS = range(H + 2)        # height n means the piece's box starts on row n - 1
FULL = (1 << HALF) - 1


def u(ch): return f"u{ord(ch):04X}"
def lines(n): return f"tb.{n:02}"
def half(p): return f"th.{p:02}"
def kind(i): return f"tk.{i:03}"                 # settled
def try_kind(i): return f"tkt.{i:03}"            # being tried
def height(n): return f"ty.{n:02}"
def try_height(n): return f"tyt.{n:02}"
def fits(n): return f"tyf.{n:02}"
def hits(n): return f"tyh.{n:02}"
def queue(q): return f"tg.{q[0]:03}.{q[1]}"
def piece(i): return f"tp.{i:03}"                # drawn
def shown(side, p): return f"ts.{side}.{p:02}"
def preview(t): return f"tn.{t}"
def score(n): return f"tl.{n:02}"
def over(n): return f"to.{n:02}"


INDEX = {k: i for i, k in enumerate(KINDS)}
LINES, HALVES = [lines(n) for n in range(MAX_LINES + 1)], [half(p) for p in range(32)]
KIND, TRY_KIND = [kind(i) for i in range(len(KINDS))], [try_kind(i) for i in range(len(KINDS))]
HEIGHT, TRY = [height(n) for n in HEIGHTS], [try_height(n) for n in HEIGHTS]
FITS, HITS = [fits(n) for n in HEIGHTS], [hits(n) for n in HEIGHTS]
QUEUE = [queue(q) for q in QUEUES]
KEY_KIND, KEY_HEIGHT = [f"tkq.{a}" for a in "LRWS"], ["tyq.same", "tyq.down"]
END = ["tz.n", "tz.d", "tz.h"]     # after a sideways move, a step down, a hard drop
# Slots waiting for a value end in q. tw: a finished board; tyx: the game is over.
BASES = LINES + HALVES + ["tbx", "tbq", "thq", "thx", "tw"]
MARKS = (KIND + TRY_KIND + HEIGHT + TRY + FITS + HITS + QUEUE + KEY_KIND + KEY_HEIGHT + END
         + ["tzl", "tkr", "tkx", "tyx", "tgq", "tksq", "tysq"])
SEE_TRIAL, SEE_QUEUE, SEE_LANDED = TRY_KIND + TRY, QUEUE + ["tgq", "tksq"], KIND + HEIGHT + ["tgq"] + QUEUE


def blanks():
    return BASES + MARKS + ["tgo"]


def half_masks(k, rel):
    """The bits piece k has in its box's row `rel`, as (left, right) halves."""
    t, r, x = k
    bits = sum(1 << (x + c) for row, c in SHAPES[t][r] if row == rel)
    return bits & FULL, bits >> HALF


MASKS = sorted({m for k in KINDS for rel in range(4) for m in half_masks(k, rel)} - {0})


def features(out, lookup):
    def group(glyphs): return "[" + " ".join(glyphs) + "]"

    def single(name, pairs):
        lookup(name, [f"sub {a} by {b};" for a, b in pairs], run=False)

    def manual(name, run=False):       # filled in by add_rules()
        lookup(name, ["sub tbx by tbx;"], run=run)

    # 1. The word "tetris" starts a game; letters after a tetris token are moves.
    lookup("tt_boot", [f"sub {' '.join(map(u, w))} by tgo;" for w in WORDS])
    rules = []
    for a, keys in KEYS.items():
        tokens = {"S": "tkq.S tyq.down tz.d", "X": "tkq.S tyq.down tz.h"}.get(a, f"tkq.{a} tyq.same tz.n")
        rules += [f"sub {u(k)} by {tokens};" for k in keys]
    lookup("tt_moves", rules, run=False)
    lookup("tt_restart", [f"sub {u(k)} by tgo;" for k in RESTART], run=False)
    after = group(["tgo"] + END)
    lookup("tt_read_keys", [f"sub {after} {group(u(k) for ks in KEYS.values() for k in ks)}' lookup tt_moves;",
                            f"sub {after} {group(map(u, RESTART))}' lookup tt_restart;"])
    k, y = spawn(START_TYPE)
    lookup("tt_new", [f"sub tgo by {lines(0)} {(half(0) + ' ') * SLOTS}{queue(START_QUEUE)} "
                      f"{kind(INDEX[k])} {height(y + 1)} tz.n;"])

    # 2. The results the state machine picks from.
    for i, k in enumerate(KINDS):
        single(f"tt_from_{i}", [(f"tkq.{a}", try_kind(INDEX[turned(k, a)])) for a in "LRWS"])
        single(f"tt_kind_{i}", [("tkr", kind(i))])
    for n in HEIGHTS[:-1]:
        single(f"tt_height_{n}", [("tyq.same", try_height(n)), ("tyq.down", try_height(n + 1))])
    for p in range(32):
        single(f"tt_half_{p}", [("thq", half(p))])
    for m in MASKS:
        single(f"tt_or_{m}", [(half(p), half(p | m)) for p in range(32)])
    for n in range(MAX_LINES + 1):
        single(f"tt_lines_{n}", [("tbq", lines(n))])
    # Copying the queue takes two steps, the bag and then the type, to need fewer lookups.
    for bag in range(127):
        first = next(q for q in QUEUES if q[0] == bag)
        single(f"tt_bag_{bag}", [("tgq", queue(first))])
    for t in TYPES:
        single(f"tt_next_{t}", [(queue(q), queue((q[0], t))) for q in QUEUES if (q[0], t) in QUEUES])
    for a in range(SPIN_KINDS):
        for b in range(SPIN_ROWS):
            single(f"tt_pick_{a}_{b}", [(queue(q), queue(draw_next(q, a, b))) for q in QUEUES])
    for t in TYPES:
        single(f"tt_spawn_{t}", [("tksq", try_kind(INDEX[spawn(t)[0]]))])
    for n in (0, 1):
        single(f"tt_spawn_at_{n}", [("tysq", try_height(n))])
    single("tt_fits", zip(TRY, FITS))
    single("tt_hits", zip(TRY, HITS))
    single("tt_lower", [(fits(n), try_height(n + 1)) for n in HEIGHTS[:-1]])
    single("tt_keep_kind", list(zip(TRY_KIND, KIND)))
    single("tt_undo_kind", [(g, "tkr") for g in TRY_KIND])
    single("tt_keep_height", list(zip(FITS + HITS, HEIGHT + HEIGHT)))
    single("tt_back_up", [(hits(n), height(n - 1)) for n in HEIGHTS[1:]])
    single("tt_land", [("tz.d", "tzl"), ("tz.h", "tzl")])
    single("tt_dead", [(g, "tkx") for g in KEY_KIND + TRY_KIND] + [(g, "tyx") for g in KEY_HEIGHT + HITS])
    board = "tbq " + "thq " * SLOTS + "tw"
    lookup("tt_new_board", [f"sub tzl by {board};", f"sub tw by {board};"], run=False)
    lookup("tt_new_piece", ["sub tw by tgq tksq tysq tz.n;"], run=False)

    # 3. The state machine itself.
    for name in ("copy", "above", "same_lines", "more_lines", "copy_bag", "copy_next", "pick", "spawn", "spawn_at",
                 "try_kind", "try_height", "test", "old_kind", "fix_kind", "fix_height", "check_landed",
                 "fix_spawn_kind", "fix_spawn_height", "settle", "land"):
        manual(f"tt_do_{name}")
    for n in HEIGHTS:
        manual(f"tt_test_{n}")
    for i in range(SLOTS):
        for rel in range(4):
            manual(f"tt_merge_{i}_{rel}")
    manual("tt_play", run=True)

    # 4. Draw the last board, piece and queue; hide the rest.
    single("tt_to_tbx", [(g, "tbx") for g in LINES])
    single("tt_to_score", [(lines(n), score(n)) for n in range(MAX_LINES + 1)])
    single("tt_to_over", [(lines(n), over(n)) for n in range(MAX_LINES + 1)])
    single("tt_to_nul", [(g, "NUL") for g in QUEUE + KIND + END])
    manual("tt_hide_boards", run=True)
    manual("tt_hide_queues", run=True)
    out += [f"@TL = {group(LINES)};", f"@TH = {group(HALVES)};", f"@TK = {group(KIND)};",
            f"@TY = {group(HEIGHT)};", f"@TZ = {group(END)};", f"@TG = {group(QUEUE)};",
            f"@TP = {group(piece(i) for i in range(len(KINDS)))};",
            f"@TN = {group(preview(q[1]) for q in QUEUES)};",
            f"@TD = {group([score(n) for n in range(100)] + [over(n) for n in range(100)])};",
            *(f"@TS{side} = {group(shown(side, p) for p in range(32))};" for side in (0, 1))]
    single("tt_to_thx", [(g, "thx") for g in HALVES])
    lookup("tt_hide_halves", ["sub [tbx thx] @TH' lookup tt_to_thx;"])
    halves = "@TH " * SLOTS
    lookup("tt_draw_score", [f"sub @TL' lookup tt_to_over {halves}@TG [@TK tkx] tyx;",
                             "sub @TL' lookup tt_to_score;"])
    for side in (0, 1):
        lookup(f"tt_side_{side}", [f"sub @TH by @TS{side};"], run=False)
    lookup("tt_draw_halves", ["sub [@TD @TS1] @TH' lookup tt_side_0;", "sub @TS0 @TH' lookup tt_side_1;"])
    lookup("tt_draw_queue", ["sub @TG by @TN;"])
    single("tt_to_width", [(g, "WIDTH") for g in END])
    single("tt_to_wider", [(g, "WIDER") for g in END])
    lookup("tt_draw_end", ["sub @TZ' lookup tt_to_nul [@TK tkx tbx @TD];", "sub tyx @TZ' lookup tt_to_wider;",
                           "sub @TZ' lookup tt_to_width;"])
    lookup("tt_to_piece", ["sub @TK by @TP;"], run=False)
    lookup("tt_draw_piece", ["sub @TK' lookup tt_to_piece @TY WIDTH;", "sub @TK' lookup tt_to_nul;"])


def positions():
    """GPOS: pieces and rows are drawn on the top row and moved down to their place."""
    out, run = [], ["tt_drop_piece", "tt_drop_rows"]
    for n in HEIGHTS:
        out.append(f"lookup tt_down_{n} {{ pos @TP <0 {-(n - 1) * CELL} 0 0>; }} tt_down_{n};")
    for r in range(1, H):
        out.append(f"lookup tt_row_{r} {{ pos [@TS0 @TS1] <0 {-r * CELL} 0 0>; }} tt_row_{r};")
    out.append("lookup tt_drop_piece {" + " ".join(
        f"pos @TP' lookup tt_down_{n} {height(n)};" for n in HEIGHTS if n != 1) + "} tt_drop_piece;")
    out.append("lookup tt_drop_rows {" + " ".join(
        f"pos @TD {'@TS0 @TS1 ' * r}{'@TS0 ' * side}@TS{side}' lookup tt_row_{r};"
        for r in range(1, H) for side in (0, 1)) + "} tt_drop_rows;")
    # Any always-on feature will do.
    return "\n".join(out) + "\nfeature mark {" + " ".join(f"lookup {n};" for n in run) + "} mark;"


def add_rules(ctx):
    font, index, rule, fill = ctx.font, ctx.names, ctx.rule, ctx.fill
    ctx.bases += BASES
    ctx.marks += MARKS
    board = LINES + HALVES
    everything = range(1, SLOTS + 1)

    # New boards. The same slot of the board before is always 41 glyphs back.
    fill("tt_do_copy", [rule([board] * SLOTS + [half(p)], ["thq"], [(0, f"tt_half_{p}")])
                        for p in range(32)], IGNORE_MARKS)
    fill("tt_do_above", [rule([board] * (SLOTS + 2) + [half(p)], ["thq"], [(0, f"tt_half_{p}")])
                         for p in range(32)], IGNORE_MARKS)
    classes = {1: HALVES} | {n + 2: [g] for n, g in enumerate(LINES)}
    for name, more in (("same", 0), ("more", 1)):
        rules = [([1] * SLOTS + [n + 2], index[f"tt_lines_{min(n + more, MAX_LINES)}"])
                 for n in range(MAX_LINES + 1)]
        fill(f"tt_do_{name}_lines", [chain_subtable(font, ["tbq"], classes, rules)], IGNORE_MARKS)

    # Merging the landed piece, which is right before the new board.
    for i in range(SLOTS):
        for rel in range(4):
            by_mask = {}
            for j, k in enumerate(KINDS):
                by_mask.setdefault(half_masks(k, rel)[i % 2], []).append(kind(j))
            by_mask.pop(0, None)
            classes = {1: HALVES, 2: LINES, 3: HEIGHT} | {4 + n: ks for n, ks in enumerate(by_mask.values())}
            fill(f"tt_merge_{i}_{rel}", [chain_subtable(font, HALVES, classes, [
                ([1] * i + [2, 3, 4 + n], index[f"tt_or_{m}"]) for n, m in enumerate(by_mask)])])
    rules = []
    for n in HEIGHTS:
        merges = [(2 * (n - 1 + rel) + side + 1, f"tt_merge_{2 * (n - 1 + rel) + side}_{rel}")
                  for rel in range(4) for side in (0, 1) if 0 <= n - 1 + rel < H]
        rules.append(rule([height(n)], ["tzl"], [(0, "tt_new_board"), (0, "tt_do_same_lines")]
                          + [(i, "tt_do_copy") for i in everything] + merges
                          + [(SLOTS + 1, "tt_do_settle")]))
    fill("tt_do_land", rules)

    # While there is a full row, write another board without it. Then bring in a piece.
    rules = []
    for r in reversed(range(H)):
        rows = [(i, "tt_do_copy" if (i - 1) // 2 > r else "tt_do_above" if i > 2 else "tt_half_0")
                for i in everything]
        rules.append(rule([HALVES] * (2 * (H - 1 - r)) + [half(FULL)] * 2, ["tw"],
                          [(0, "tt_new_board"), (0, "tt_do_more_lines")] + rows + [(SLOTS + 1, "tt_do_settle")]))
    rules.append(rule([], ["tw"], [
        (0, "tt_new_piece"), (0, "tt_do_copy_bag"), (0, "tt_do_copy_next"), (0, "tt_do_pick"), (1, "tt_do_spawn"),
        (2, "tt_do_spawn_at"), (2, "tt_do_test"), (1, "tt_do_fix_spawn_kind"), (2, "tt_do_fix_spawn_height")]))
    fill("tt_do_settle", rules, IGNORE_MARKS)
    fill("tt_do_copy_bag", [chain_subtable(
        font, ["tgq"], {bag + 1: [queue(q) for q in QUEUES if q[0] == bag] for bag in range(127)},
        [([bag + 1], index[f"tt_bag_{bag}"]) for bag in range(127)])], IGNORE_BASES, SEE_QUEUE)
    fill("tt_do_copy_next", [rule([[queue(q) for q in QUEUES if q[1] == t]], [QUEUE], [(0, f"tt_next_{t}")])
                             for t in TYPES], IGNORE_BASES, SEE_QUEUE)
    fill("tt_do_pick", [rule([[height(n) for n in HEIGHTS if n % SPIN_ROWS == b],
                              [kind(i) for i in range(len(KINDS)) if i % SPIN_KINDS == a]],
                             [QUEUE], [(0, f"tt_pick_{a}_{b}")])
                        for a in range(SPIN_KINDS) for b in range(SPIN_ROWS)], IGNORE_BASES, SEE_LANDED)
    fill("tt_do_spawn", [rule([QUEUE, [queue(q) for q in QUEUES if q[1] == t]], ["tksq"], [(0, f"tt_spawn_{t}")])
                         for t in TYPES], IGNORE_BASES, SEE_QUEUE)
    fill("tt_do_spawn_at", [rule([try_kind(INDEX[spawn("I")[0]])], ["tysq"], [(0, "tt_spawn_at_0")]),
                            rule([], ["tysq"], [(0, "tt_spawn_at_1")])])
    fill("tt_do_fix_spawn_kind", [rule([], [TRY_KIND], [(0, "tt_dead")], [HITS]),
                                  rule([], [TRY_KIND], [(0, "tt_keep_kind")])])
    fill("tt_do_fix_spawn_height", [rule([], [HITS], [(0, "tt_dead")]),
                                    rule([], [FITS], [(0, "tt_keep_height")])])

    # Does the piece being tried fit on the last board?
    for n in HEIGHTS:
        rules = []
        for i, k in enumerate(KINDS):
            rows = {r for r, _ in cells(k, n - 1)}
            if not all(0 <= r < H for r in rows):
                continue
            back = [try_kind(i)]
            for slot in reversed(range(2 * min(rows), SLOTS)):
                rel = slot // 2 - (n - 1)
                mask = half_masks(k, rel)[slot % 2] if 0 <= rel < 4 else 0
                back.append([half(p) for p in range(32) if not p & mask])
            while back[-1] == HALVES:
                back.pop()
            rules.append(rule(back, [try_height(n)], [(0, "tt_fits")]))
        rules.append(rule([], [try_height(n)], [(0, "tt_hits")]))
        fill(f"tt_test_{n}", rules, 0, SEE_TRIAL)
    fill("tt_do_test", [rule([], [try_height(n)], [(0, f"tt_test_{n}")]) for n in HEIGHTS])

    # One move. The previous move's three tokens are right before this one's.
    kinds = {1: HEIGHT, 2: END} | {i + 3: [g] for i, g in enumerate(KIND)}
    fill("tt_do_try_kind", [chain_subtable(font, KEY_KIND, kinds,
                                           [([2, 1, i + 3], index[f"tt_from_{i}"]) for i in range(len(KINDS))])])
    fill("tt_do_old_kind", [chain_subtable(font, ["tkr"], kinds,
                                           [([2, 1, i + 3], index[f"tt_kind_{i}"]) for i in range(len(KINDS))])])
    fill("tt_do_try_height", [rule([TRY_KIND, END, height(n)], [KEY_HEIGHT], [(0, f"tt_height_{n}")])
                              for n in HEIGHTS[:-1]])
    fill("tt_do_check_landed", [rule([HITS], [END[1:]], [(0, "tt_land")])])
    fill("tt_do_fix_kind", [rule([], [TRY_KIND], [(0, "tt_undo_kind"), (0, "tt_do_old_kind")], [HITS, "tz.n"]),
                            rule([], [TRY_KIND], [(0, "tt_keep_kind")])])
    fill("tt_do_fix_height", [rule([], [HITS], [(0, "tt_back_up")], ["tzl"]),
                              rule([], [FITS + HITS], [(0, "tt_keep_height")])])
    start = [(0, "tt_do_try_kind"), (1, "tt_do_try_height"), (1, "tt_do_test")]
    finish = [(2, "tt_do_check_landed"), (0, "tt_do_fix_kind"), (1, "tt_do_fix_height"), (2, "tt_do_land")]
    fall = [(1, "tt_lower"), (1, "tt_do_test")] * H
    fill("tt_play", [rule([END, "tyx"], [KEY_KIND, KEY_HEIGHT], [(0, "tt_dead"), (1, "tt_dead")]),
                     rule([], ["tkq.S", "tyq.down", "tz.h"], start + fall + finish),
                     rule([], [KEY_KIND, KEY_HEIGHT, END], start + finish)])

    fill("tt_hide_boards", [rule([], [LINES], [(0, "tt_to_tbx")], [HALVES] * SLOTS + [LINES])], IGNORE_MARKS)
    fill("tt_hide_queues", [rule([], [QUEUE], [(0, "tt_to_nul")], [QUEUE])], IGNORE_BASES, SEE_QUEUE)


# ---------------------------------------------------------------- drawing

CELL, LEFT, BOTTOM, SIDE = 175, 150, 50, 2080
LANDED = "#7d8791"
COLORS = dict(zip(TYPES, ("#22a7c4", "#d9a514", "#a259d0", "#2f9440", "#f0483e", "#3b82d6", "#e0801f")))


def draw(add, shape, text_rects):
    def block(x, y, a=8):
        return x + a, y + a, x + CELL - a, y + CELL - a

    top = BOTTOM + (H - 1) * CELL
    x2, y2 = LEFT + W * CELL, BOTTOM + H * CELL
    dots = [(x - 6, y - 6, x + 6, y + 6) for x in range(LEFT + CELL, x2, CELL)
            for y in range(BOTTOM + CELL, y2, CELL)]
    # As in the other games, the board must not overlap the pieces.
    frame = [(LEFT - 35, BOTTOM - 35, LEFT, y2), (x2, BOTTOM - 35, x2 + 35, y2), (LEFT, BOTTOM - 35, x2, BOTTOM)]
    for n in range(MAX_LINES + 1):
        text = text_rects("NEXT", 45, SIDE, y2 - 350) + text_rects("LINES", 45, SIDE, 1500) \
            + text_rects(f"{n:02}", 90, SIDE, 750)
        add(score(n), [(None, shape(frame + dots + text))])
        text += text_rects("GAME", 45, SIDE, 400) + text_rects("OVER", 45, SIDE, 0)
        add(over(n), [(None, shape(frame + dots + text))])
    for side in (0, 1):
        add(shown(side, 0), [])
        for p in range(1, 32):
            add(shown(side, p), [(LANDED, shape([block(LEFT + (side * HALF + c) * CELL, top)
                                                 for c in range(HALF) if p >> c & 1]))])
    for i, k in enumerate(KINDS):
        add(piece(i), [(COLORS[k[0]], shape([block(LEFT + c * CELL, top - r * CELL) for r, c in cells(k, 0)]))])
    for t in TYPES:
        add(preview(t), [(COLORS[t], shape([block(SIDE + c * CELL, y2 - 650 - r * CELL) for r, c in SHAPES[t][0]]))])
