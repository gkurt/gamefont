"""The runner part of the font.

Every step is two marks: the dinosaur's pose and how far into the current segment of track
it is. Every 12 steps they are followed by bases for the track and the score:

    dj.<pose> do.<offset>   ds.<segment> x 3   dn.<digit> x 3

The last step is followed by copies of those six, which are what gets drawn.
"""
from chains import IGNORE_BASES, IGNORE_MARKS
from dino import (DINO, KEYS, LENGTH, POSES, SEGMENTS, START, VIEW, WORDS, hits, next_pose,
                  rows_of, shuffle_by_digit, shuffle_by_pose)
from game import RESTART

GROUP = 6                     # glyphs in a track and score


def u(ch): return f"u{ord(ch):04X}"
def pose(p): return f"dj.{p}"
def offset(o): return f"do.{o:02}"
def try_pose(p): return f"djt.{p}"               # being worked out
def try_offset(o): return f"dot.{o:02}"
def dead(o): return f"dx.{o:02}"
def segment(s, view=False): return f"d{'v' * view}s.{s}"
def digit(n, view=False): return f"d{'v' * view}n.{n}"
def track(which, s, o): return f"dt.{which}.{s}.{o:02}"
def score(place, n): return f"dp.{place}.{n}"
def runner(p): return f"da.{p}"
def fallen(p): return f"df.{p}"


POSE, OFFSET, DEAD = [pose(p) for p in POSES], [offset(o) for o in range(LENGTH)], [dead(o) for o in range(LENGTH)]
TRY_POSE, TRY_OFFSET = [try_pose(p) for p in POSES], [try_offset(o) for o in range(LENGTH)]
SEGMENT, DIGIT = [segment(s) for s in range(len(SEGMENTS))], [digit(n) for n in range(10)]
VIEW_SEGMENT, VIEW_DIGIT = [segment(s, True) for s in range(len(SEGMENTS))], [digit(n, True) for n in range(10)]
KEY = [f"dk.{a}" for a in KEYS]
BASES = SEGMENT + DIGIT + VIEW_SEGMENT + VIEW_DIGIT + ["dsq", "dnq", "dvsq", "dvnq"]
MARKS = POSE + OFFSET + TRY_POSE + TRY_OFFSET + DEAD + KEY + ["doq", "dow", "djx", "dox"]


def blanks():
    return BASES + MARKS + ["dgo"]


def group(glyphs):
    return "[" + " ".join(glyphs) + "]"


def features(out, lookup):
    def single(name, pairs):
        lookup(name, [f"sub {a} by {b};" for a, b in pairs], run=False)

    def manual(name, run=False):       # filled in by add_rules()
        lookup(name, ["sub dox by dox;"], run=run)

    # 1. The word "dino" starts a game; every key after it is a step.
    lookup("dn_boot", [f"sub {' '.join(map(u, w))} by dgo;" for w in WORDS])
    lookup("dn_step", [f"sub {u(k)} by dk.{a} doq;" for a, keys in KEYS.items() for k in keys], run=False)
    lookup("dn_restart", [f"sub {u(k)} by dgo;" for k in RESTART], run=False)
    lookup("dn_read_keys", [
        f"sub [dgo doq] {group(u(k) for keys in KEYS.values() for k in keys)}' lookup dn_step;",
        f"sub [dgo doq] {group(map(u, RESTART))}' lookup dn_restart;"])
    lookup("dn_new", [f"sub dgo by {pose('r0')} {offset(0)} {' '.join(map(segment, START))} dn.0 dn.0 dn.0;"])

    # 2. The results the state machine picks from.
    for p in POSES:
        single(f"dn_from_{p}", [(f"dk.{a}", try_pose(next_pose(p, a))) for a in KEYS])
    for o in range(LENGTH):
        single(f"dn_offset_{o}", [("doq", try_offset(o) if o else "dow")])
    for s in range(len(SEGMENTS)):
        single(f"dn_segment_{s}", [("dsq", segment(s)), ("dvsq", segment(s, True))])
    for n in range(10):
        single(f"dn_digit_{n}", [("dnq", digit(n)), ("dvnq", digit(n, True))])
        single(f"dn_shuffle_{n}", [(segment(s), segment(shuffle_by_digit(s, n))) for s in range(8)])
    for i in range(4):
        single(f"dn_mix_{i}", [(segment(s), segment(shuffle_by_pose(s, POSES[i]))) for s in range(8)])
    single("dn_die", list(zip(TRY_OFFSET, DEAD)))
    single("dn_settle", list(zip(TRY_POSE + TRY_OFFSET, POSE + OFFSET)))
    single("dn_stop", [(g, "djx") for g in KEY] + [("doq", "dox")])
    lookup("dn_new_group", [f"sub dow by {offset(0)} dsq dsq dsq dnq dnq dnq;"], run=False)
    for name in ("pose", "offset", "check", "copy", "copy_last", "shuffle", "mix", "count_0", "count_1", "count_2", "wrap"):
        manual(f"dn_do_{name}")
    manual("dn_play", run=True)

    # 3. Copy the last track and score to the end, and draw them where they are by then.
    lookup("dn_add_view", [f"sub {g} by {g} dvsq dvsq dvsq dvnq dvnq dvnq {end};"
                           for glyphs, end in ((OFFSET[1:] + DIGIT, "df WIDTH"), (DEAD, "df dover WIDER")) for g in glyphs], run=False)
    manual("dn_view", run=True)
    manual("dn_view_new", run=True)
    manual("dn_copy_view", run=True)
    for o in range(LENGTH):
        for which in range(3):
            single(f"dn_track_{which}_{o}", [(segment(s, True), track(which, s, o)) for s in range(len(SEGMENTS))])
    for place in range(3):
        single(f"dn_place_{place}", [(digit(n, True), score(place, n)) for n in range(10)])
    out += [f"@DV = {group(VIEW_SEGMENT)};", f"@DN = {group(VIEW_DIGIT)};",
            f"@DT = {group(track(w, s, o) for w in range(3) for s in range(len(SEGMENTS)) for o in range(LENGTH))};",
            f"@DP = {group(score(p, n) for p in range(3) for n in range(10))};"]
    # The first step of a segment has the new track between it and the copies.
    out.append(f"@DS = {group(SEGMENT)}; @DD = {group(DIGIT)};")
    fresh = "@DS @DS @DS @DD @DD @DD "
    lookup("dn_draw_track", [f"sub [{offset(o)} {dead(o)}] {'' if o else fresh}{'@DT ' * w}@DV' lookup dn_track_{w}_{o};"
                             for o in range(LENGTH) for w in range(3)])
    lookup("dn_draw_score", [f"sub @DT @DT @DT {'@DP ' * p}@DN' lookup dn_place_{p};" for p in range(3)])
    single("dn_to_runner", [(pose(p), runner(p)) for p in POSES])
    single("dn_to_fallen", [(pose(p), fallen(p)) for p in POSES])
    lookup("dn_draw_dino", [f"sub {group(POSE)}' lookup dn_to_fallen {group(DEAD)} @DT;",
                            f"sub {group(POSE)}' lookup dn_to_runner {group(OFFSET[1:])} @DT;",
                            f"sub {group(POSE)}' lookup dn_to_runner {offset(0)} {fresh}@DT;"])


def add_rules(ctx):
    rule, fill = ctx.rule, ctx.fill
    ctx.bases += BASES
    ctx.marks += MARKS

    # Steps are next to each other once bases are skipped, and so are tracks without marks.
    fill("dn_do_pose", [rule([OFFSET, pose(p)], [KEY], [(0, f"dn_from_{p}")]) for p in POSES], IGNORE_BASES)
    fill("dn_do_offset", [rule([TRY_POSE, offset(o)], ["doq"], [(0, f"dn_offset_{(o + 1) % LENGTH}")])
                          for o in range(LENGTH)], IGNORE_BASES)
    any_base, any_view = SEGMENT + DIGIT + ["dsq", "dnq"], VIEW_SEGMENT + VIEW_DIGIT
    # The new track is the old one moved along by one segment.
    fill("dn_do_copy", [rule([any_base] * (GROUP - 2) + [segment(s)], ["dsq"], [(0, f"dn_segment_{s}")])
                        for s in range(len(SEGMENTS))], IGNORE_MARKS)
    # The new last one is the old last one changed twice: by the score, then by the pose.
    fill("dn_do_copy_last", [rule([any_base] * (GROUP - 1) + [segment(s)], ["dsq"], [(0, f"dn_segment_{s}")])
                             for s in range(len(SEGMENTS))], IGNORE_MARKS)
    fill("dn_do_shuffle", [rule([any_base] * 2 + [digit(n)], [SEGMENT], [(0, f"dn_shuffle_{n}")])
                           for n in range(10)], IGNORE_MARKS)
    # A digit goes up when all the ones after it were nines. Nearest first, the backtrack is
    # the new track and digits before this one, then the old score from its end.
    for place in range(3):
        new, later = [any_base] * (3 + place), 2 - place
        fill(f"dn_do_count_{place}",
             [rule(new + [digit(9)] * later + [digit(n)], ["dnq"], [(0, f"dn_digit_{(n + 1) % 10}")])
              for n in range(10)]
             + [rule(new + [any_base] * later + [digit(n)], ["dnq"], [(0, f"dn_digit_{n}")]) for n in range(10)],
             IGNORE_MARKS)
    fill("dn_do_mix", [rule([SEGMENT, SEGMENT, OFFSET, [pose(p) for j, p in enumerate(POSES) if j % 4 == i]],
                                  [SEGMENT], [(0, f"dn_mix_{i}")]) for i in range(4)])
    fill("dn_do_wrap", [rule([], ["dow"], [
        (0, "dn_new_group"), (1, "dn_do_copy"), (2, "dn_do_copy"), (3, "dn_do_copy_last"), (3, "dn_do_shuffle"),
        (3, "dn_do_mix"),
        (4, "dn_do_count_0"), (5, "dn_do_count_1"), (6, "dn_do_count_2")])])

    rules = []
    for o in range(1, LENGTH):
        for cell in DINO:
            if o + cell >= LENGTH:
                continue
            for kind in "stb":
                rules.append(rule([[try_pose(p) for p in POSES if hits(p, kind)]] + [DIGIT] * 3 + [SEGMENT] * 2
                                  + [[segment(s) for s, cells in enumerate(SEGMENTS) if cells[o + cell] == kind]],
                                  [try_offset(o)], [(0, "dn_die")]))
    fill("dn_do_check", [r for r in rules if all(c.glyphs for c in r.BacktrackCoverage)], 0,
         TRY_POSE + TRY_OFFSET)
    fill("dn_play", [
        rule([DEAD + ["dox"]], [KEY, "doq"], [(0, "dn_stop"), (1, "dn_stop")]),
        rule([], [KEY, "doq"], [(0, "dn_do_pose"), (1, "dn_do_offset"), (1, "dn_do_check"),
                               (0, "dn_settle"), (1, "dn_settle"), (1, "dn_do_wrap")])],
         IGNORE_BASES)

    seen = OFFSET + DEAD
    fill("dn_view", [rule([], [seen], [], [seen]), rule([], [OFFSET[1:] + DEAD], [(0, "dn_add_view")])],
         IGNORE_BASES, seen)
    new = [DIGIT] * 2 + [SEGMENT] * 3 + [offset(0)]
    fill("dn_view_new", [rule(new, [DIGIT], [], [POSE]), rule(new, [DIGIT], [(0, "dn_add_view")])])
    old = SEGMENT + DIGIT + any_view
    fill("dn_copy_view", [rule([old] * (GROUP - 1) + [segment(s)], ["dvsq"], [(0, f"dn_segment_{s}")])
                          for s in range(len(SEGMENTS))]
         + [rule([old] * (GROUP - 1) + [digit(n)], ["dvnq"], [(0, f"dn_digit_{n}")]) for n in range(10)],
         IGNORE_MARKS)


# ---------------------------------------------------------------- drawing

CELL, LEFT, GROUND, PIXEL = 200, 150, 900, 40
COLORS = {"dino": "#5d6b75", "cactus": "#2f9440", "bird": "#c98a3c", "dead": "#e0801f"}
BODY = ["....#####.", "....#.####", "....#####.", "....###...", "#..#####..", "##.####.#.", "#######...",
        ".#####...."]
RUN = [[".#..##....", ".##......."], [".##..#....", ".....##..."]]
JUMP = [".#...#....", ".##..##..."]
DUCK = ["#...######", "######.###", ".#########", "..#...#...", "..##..##.."]
CACTUS = ["..#..", "#.#.#", "#####", "..#..", "..#.."]
TALL = ["..#..", "..#.#", "#.#.#", "#.#.#", "#.###", "###..", "..#..", "..#..", "..#..", "..#.."]
BIRD = ["...#......", "..###.....", "#########.", "...######.", "....##...."]


def draw(add, shape, text_rects):
    def art(rows, x, y):
        """Pixel rows as rectangles, standing on (x, y)"""
        out = []
        for r, line in enumerate(rows):
            top, c = y + (len(rows) - r) * PIXEL, 0
            while c < len(line):
                end = c
                while end < len(line) and line[end] == "#":
                    end += 1
                if end > c:
                    out.append((x + c * PIXEL, top - PIXEL, x + end * PIXEL, top))
                c = end + 1
        return out

    pictures = {"s": CACTUS, "t": TALL}
    for which in range(3):
        for s, cells in enumerate(SEGMENTS):
            for o in range(LENGTH):
                green, brown, pebbles = [], [], []
                for c, kind in enumerate(cells):
                    x = which * LENGTH + c - o
                    if not 0 <= x < VIEW:
                        continue
                    x = LEFT + x * CELL
                    if (c * 7 + s * 3) % 5 < 2:       # something to see moving on empty track
                        y = GROUND - 90 - (c * 5 + s) % 3 * 50
                        pebbles.append((x + c % 3 * 50, y, x + c % 3 * 50 + 60, y + 20))
                    if kind == "b":
                        half = c - cells.index("b")
                        brown += art([line[half * 5:half * 5 + 5] for line in BIRD], x, GROUND + 10 + CELL)
                    elif kind in pictures:
                        green += art(pictures[kind], x, GROUND + 10)
                layers = [(COLORS["cactus"], green), (COLORS["bird"], brown), (None, pebbles)]
                add(track(which, s, o), [(color, shape(rects)) for color, rects in layers if rects])
    for p in POSES:
        n = int(p[1:])
        lift = 0
        if p[0] == "j":
            lift, rows = min(rows_of(p)), BODY + JUMP
        else:
            rows = DUCK if p[0] == "d" else BODY + RUN[n]
        x, y = LEFT + DINO[0] * CELL, GROUND + 10 + lift * CELL
        add(runner(p), [(COLORS["dino"], shape(art(rows, x, y)))])
        add(fallen(p), [(COLORS["dead"], shape(art(rows, x, y)))])
    for place in range(3):
        for n in range(10):
            add(score(place, n), [(None, shape(text_rects(str(n), 50, LEFT + VIEW * CELL - (3 - place) * 300, 0)))])
    add("df", [(None, shape([(LEFT, GROUND - 20, LEFT + VIEW * CELL, GROUND)]))])
    add("dover", [(None, shape(text_rects("GAME OVER", 42, LEFT, 0)))])
