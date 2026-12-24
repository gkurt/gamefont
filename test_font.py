"""Plays every game in the font through HarfBuzz and compares the frames with plain
Python versions of the games. Usage: test_font.py [games each] [names of games]"""
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import uharfbuzz as hb

import dino
import sokoban
import blocks
import blocks_font
import guess
import guess_font
import menu_font
from game import FOOD, KEYS, MAX_SCORE, OPPOSITE, START_CELLS, START_LEN, TICK, WORDS, step

FONT = hb.Font(hb.Face(hb.Blob.from_file_path(str(Path(__file__).parent / "dist/GameFont.ttf"))))
NAMES = [FONT.glyph_to_string(g) for g in range(FONT.face.glyph_count)]


def shape_placed(text):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(FONT, buf)
    names = [NAMES[i.codepoint] for i in buf.glyph_infos]
    return names, [p.x_advance for p in buf.glyph_positions], [(p.x_offset, p.y_offset) for p in buf.glyph_positions]


def shape(text):
    return shape_placed(text)[:2]


def seen(text):
    """What the font shows: (body cells tail to head, head kind, score state, over)."""
    names, adv = shape(text)
    body, kind, final = [], None, None
    for n, a in zip(names, adv):
        if n[:2] in ("c.", "t.", "h.", "k."):
            assert final is None and a == 0
            assert (n[0] == "t") == (not body), names
            body.append(int(n[2:5]))
            kind = n[0]
        elif n[:2] in ("s.", "g."):
            assert final is None, "two boards"
            assert a == (3950 if n[0] == "g" else 3900)
            final = ((int(n[2:4]), n[5]), n[0] == "g")
        else:
            assert a == 0, n
            assert not n.startswith("u"), f"raw letter {n}"
    return body, kind, final[0], final[1]


class Snake:
    def __init__(self):
        self.reset()

    def reset(self):
        self.body, self.d, self.state, self.kind = list(START_CELLS), "R", (0, "R"), "h"
        self.bitten = False

    @property
    def over(self):
        return self.kind != "h"

    def move(self, d):
        if self.over:
            return
        d = self.d if d == OPPOSITE[self.d] else d
        n = step(self.body[-1], d)
        self.d = d
        if n is None:
            self.kind = "k"
            return
        self.body.append(n)
        if n == FOOD.get(self.state):
            self.state = (self.state[0] + 1, d)
        self.body = self.body[-(START_LEN + self.state[0]):]
        if n in self.body[:-1]:
            self.kind = "k"
            self.bitten = True

    def view(self):
        return self.body, self.kind, self.state, self.over


def pick(game, rng, skill):
    """Mostly safe moves towards the food."""
    if rng.random() > skill:
        return rng.choice("UDLR")
    best = []
    food = FOOD.get(game.state, 0)
    for d in "UDLR":
        n = step(game.body[-1], d)
        if d == OPPOSITE[game.d] or n is None or n in game.body[1:]:
            continue
        room, todo = {n}, [n]        # do not enter pockets smaller than the snake
        while todo:
            q = todo.pop()
            for e in "UDLR":
                m = step(q, e)
                if m is not None and m not in room and m not in game.body[1:]:
                    room.add(m)
                    todo.append(m)
        dist = abs(n % 12 - food % 12) + abs(n // 12 - food // 12)
        best.append((len(room) < len(game.body), dist, rng.random(), d))
    return min(best)[3] if best else rng.choice("UDLR")


def worth_checking(text, event):
    """Each frame shapes the whole text, so in long games check every third one, plus
    scores, deaths and solved levels. State carries over, so a wrong move still shows."""
    return event or len(text) < 120 or len(text) % 3 == 0


def play(seed):
    stats = {"moves": 0, "frames": 0, "best": 0, "bites": 0, "walls": 0, "ticks": 0}
    rng = random.Random(seed)
    game, text = Snake(), rng.choice(["snake", "Snake", "SNAKE"])
    skill = rng.choice([0, 0.8, 1, 1, 1])
    assert seen(text) == game.view()
    after = 0
    for _ in range(700):
        before = (game.state, game.over)
        if rng.random() < (0.1 if game.over else 0.001):
            text += rng.choice("rR")
            game.reset()
        else:
            d = pick(game, rng, skill)
            if rng.random() < 0.5 and (d == game.d or not skill):
                d = game.d
                text += TICK
                stats["ticks"] += 1
            else:
                text += rng.choice(KEYS[d])
            was_over = game.over
            game.move(d)
            if game.over and not was_over:
                stats["bites" if game.bitten else "walls"] += 1
        stats["moves"] += 1
        if worth_checking(text, before != (game.state, game.over)):
            assert seen(text) == game.view(), (text, seen(text), game.view())
            stats["frames"] += 1
        stats["best"] = max(stats["best"], game.state[0])
        after += game.over
        if after > 25:
            break
    return stats


def sokoban_seen(text):
    """(level, solved, player, facing, boxes) as drawn, checking boxes on goals too."""
    names, adv = shape(text)
    drawn = [(g, a) for g, a in zip(names, adv) if g != "DONE"]
    assert all(a == 0 for g, a in zip(names, adv) if g != "WIDTH")
    (picture, man, *slots, width) = [g for g, _ in drawn]
    assert width == "WIDTH" and drawn[-1][1] == 3900 and len(slots) == sokoban.SLOTS, names
    kind, level = picture.split(".")
    _, player, facing = man.split(".")
    level, boxes = int(level), [g for g in slots if not g.startswith("pad.")]
    for g in boxes:
        assert g.startswith("home." if int(g.split(".")[1]) in sokoban.LEVELS[level].goals else "box."), names
    assert kind in ("board", "won")
    return level, kind == "won", int(player), facing, tuple(int(g.split(".")[1]) for g in boxes)


@cache
def solution(n):
    return sokoban.LEVELS[n].solve()


def play_sokoban(seed):
    """Follows each level's solution, with detours that are cleaned up by restarting."""
    rng = random.Random(seed)
    stats = {"moves": 0, "frames": 0, "solved": 0, "blocked": 0}
    levels = sokoban.LEVELS
    text, n = rng.choice(sokoban.WORDS), 0

    def start():
        return levels[n].player, "D", levels[n].boxes

    def check():
        solved = set(boxes) == levels[n].goals
        want = (n, solved, player, facing, boxes)
        stats["moves"] += 1
        if worth_checking(text, solved):
            assert sokoban_seen(text) == want, (text, sokoban_seen(text), want)
            stats["frames"] += 1
        return solved

    def move(d):
        nonlocal text, player, facing, boxes
        text += rng.choice(KEYS[d])
        before = player
        (player, boxes), facing = levels[n].move(player, boxes, d), d
        stats["blocked"] += player == before
        return check()

    player, facing, boxes = start()
    check()
    if seed < len(levels):                  # one straight solution per level
        plan = [(seed, 0)]
    else:
        plan = [(rng.randrange(len(levels)), rng.randint(20, 150)) for _ in range(4)]
    for target, detour in plan:
        if rng.random() < 0.75:             # every frame shapes the whole text, so keep it short
            text, n = rng.choice(sokoban.WORDS), 0
            player, facing, boxes = start()
            check()
        if rng.random() < 0.5:
            text, n = text + str(target + 1), target
            player, facing, boxes = start()
            check()
        while n != target:
            text, n = text + rng.choice("nN"), (n + 1) % len(levels)
            player, facing, boxes = start()
            check()
        for _ in range(detour):
            move(rng.choice("UDLR"))
        if detour:
            text += rng.choice("rR")
            player, facing, boxes = start()
            check()
        for d in solution(n):
            solved = move(d)
        assert solved
        stats["solved"] += 1
    return stats


def blocks_seen(text):
    """(rows, lines, next type, over, kind, height) as drawn; no piece once it is over."""
    names, adv, down = shape_placed(text)
    rows, kind, height, lines, over, coming = [0] * blocks.H, None, None, None, None, None
    slot = 0
    for i, (g, a, (x, y)) in enumerate(zip(names, adv, down)):
        assert x == 0
        part = g.split(".")
        assert a == (0 if i < len(names) - 1 else 3950 if over else 3900), (i, g, a)
        if part[0] in ("tl", "to"):
            assert lines is None, "two boards"
            lines, over = int(part[1]), part[0] == "to"
        elif part[0] == "ts":
            row, side = divmod(slot, 2)
            assert int(part[1]) == side and y == -row * blocks_font.CELL, (g, slot, y)
            rows[row] |= int(part[2]) << side * blocks.HALF
            slot += 1
        elif part[0] == "tn":
            assert coming is None
            coming = part[1]
        elif part[0] == "tp":
            assert kind is None
            kind, height = blocks.KINDS[int(part[1])], int(names[i + 1][3:]) - 1
            assert y == -height * blocks_font.CELL
        else:
            assert y == 0 and not g.startswith("u"), g
    assert slot == 2 * blocks.H
    return rows, lines, coming, over, kind, height


def blocks_plan(game, rng):
    """Rotations and sideways moves to a sensible landing place, found by trying them all."""
    def score(rows):
        cleared = [row for row in rows if row != 1023]
        rows = [0] * (blocks.H - len(cleared)) + cleared
        tops = [next((blocks.H - r for r in range(blocks.H) if rows[r] >> c & 1), 0) for c in range(blocks.W)]
        filled = sum(bin(row).count("1") for row in rows)
        return (sum(tops) * 0.5 + (sum(tops) - filled) * 4 + max(tops) * 0.3
                + sum(abs(a - b) for a, b in zip(tops, tops[1:])) * 0.4 + rng.random() * 0.01)

    best = None
    kind = game.kind
    for turns in range(len(blocks.SHAPES[kind[0]])):
        for d in "LR":
            at, steps = kind, 0
            while game.free(at, game.y):
                y = game.y
                while game.free(at, y + 1):
                    y += 1
                rows = list(game.rows)
                for r, c in blocks.cells(at, y):
                    rows[r] |= 1 << c
                option = score(rows), "W" * turns + d * steps
                best = min(best or option, option)
                if blocks.turned(at, d) == at:
                    break
                at, steps = blocks.turned(at, d), steps + 1
        kind = blocks.turned(kind, "W")
    return best[1] if best else ""


def play_blocks(seed):
    rng = random.Random(seed)
    stats = {"moves": 0, "frames": 0, "pieces": 0, "best": 0, "multi": 0, "over": 0}
    game, text = blocks.Blocks(), rng.choice(blocks.WORDS)
    skill = rng.choice([0, 0.9, 1, 1])
    plan, after = "", 0
    for _ in range(500):
        if game.over and after > 8:
            text, game, after, plan = text + rng.choice("rR"), blocks.Blocks(), 0, ""
        if not plan:                        # after a drop, or when the plan has been carried out
            plan = (blocks_plan(game, rng) if rng.random() < skill and not game.over
                    else "".join(rng.choices("LRWS", k=rng.randint(0, 6))))
            if rng.random() < 0.3:          # gravity interferes
                at = rng.randint(0, len(plan))
                plan = plan[:at] + "S" * rng.randint(1, 3) + plan[at:]
            plan += "X" if rng.random() < 0.8 else "S" * 20
        action, plan = plan[0], plan[1:]
        text += rng.choice(blocks.KEYS[action])
        queue, lines, was_over = game.queue, game.lines, game.over
        game.move(action)
        if game.queue != queue:
            plan = ""
            stats["pieces"] += 1
        after += game.over
        stats["over"] += game.over and not was_over
        stats["multi"] += game.lines - lines > 1
        stats["best"] = max(stats["best"], game.lines)
        stats["moves"] += 1
        if worth_checking(text, game.lines != lines or game.over != was_over):
            want = (game.rows, game.lines, game.queue[1], game.over,
                    None if game.over else game.kind, None if game.over else game.y)
            assert blocks_seen(text) == want, (text, blocks_seen(text), want)
            stats["frames"] += 1
    return stats


def guess_seen(text):
    """(line of text, tiles, keys) as drawn, checking where the tiles are"""
    names, adv, offsets = shape_placed(text)
    tiles, keys, label, size = [], {}, None, guess_font.TILE
    assert adv == [0] * (len(adv) - 1) + [3900] and names[-1] == "WIDTH"
    for g, at in zip(names, offsets):
        part = g.split(".")
        if part[0] == "wt":
            assert part[2] in "gy0p", g
            assert at == (len(tiles) % 5 * size, -(len(tiles) // 5) * size), (g, at)
            tiles.append((part[1], part[2].replace("0", "a")))
        else:
            assert at == (0, 0)
        if part[0] == "wk":
            assert part[1] not in keys
            keys[part[1]] = part[2]
        elif part[0] in ("wn", "wl"):
            assert label is None, "two games"
            label = g
        else:
            assert part[0] in ("wt", "we", "ww", "wx", "wnx", "wf", "WIDTH"), g
    assert len(keys) == 26
    return label, tiles, {ch: state for ch, state in keys.items() if state != "u"}


def play_guess(seed):
    rng = random.Random(seed)
    stats = {"moves": 0, "frames": 0, "won": 0, "lost": 0}
    game, text = guess.Guess(), rng.choice(guess.WORDS)

    def type_in(keys):
        nonlocal text
        for ch in keys:
            text += rng.choice([ch, ch.upper()])
            before = game.result
            game.type(ch)
            stats["moves"] += 1
            stats["frames"] += 1
            if game.result and not before:
                stats[game.result] += 1
            label = {"won": "wl.won", "lost": f"wl.{game.number:02}", None: f"wn.{game.number:02}"}[game.result]
            want = (label, game.tiles(), game.keys())
            assert guess_seen(text) == want, (text, guess_seen(text), want)

    for number in (seed % 100, rng.randrange(100), rng.randrange(1000)):
        type_in(str(number))
        answer = guess.ANSWERS[game.number]
        for _ in range(rng.randint(1, 7)):
            type_in(rng.choice([
                rng.choice(guess.ANSWERS), "".join(rng.choices(answer, k=5)), "".join(rng.sample(answer, 5)),
                "".join(rng.choices(answer + "aeiou", k=5)), rng.choice(["snake", "guess", answer])]))
        type_in("".join(rng.choices(answer, k=rng.randint(0, 4))))
    return stats


def dino_seen(text):
    """(pose, offset, track, score, over) as drawn"""
    names, adv = shape(text)
    pose = at = over = None
    tracks, digits = [], []
    for g, a in zip(names, adv):
        part = g.split(".")
        assert a == {"WIDTH": 3900, "WIDER": 3950}.get(g, 0) and not g.startswith("u"), g
        if part[0] == "da" or part[0] == "df" and len(part) > 1:
            assert pose is None, "two dinosaurs"
            pose = part[1]
        elif part[0] == "dt":
            assert int(part[1]) == len(tracks) and at in (None, int(part[3]))
            at = int(part[3])
            tracks.append(int(part[2]))
        elif part[0] == "dp":
            assert over is None and int(part[1]) == len(digits)
            digits.append(part[2])
        elif part[0] == "dover":
            over = at
    assert len(tracks) == len(digits) == 3 and over in (None, at)
    ends = [g for g in names if g in ("WIDTH", "WIDER")]
    assert ends == ["WIDTH" if over is None else "WIDER"], ends
    return pose, at, tuple(tracks), int("".join(digits)), over is not None


@cache
def dino_safe(pose, at, segment, following=None):
    """Can the dinosaur survive to the end of this segment, and of the following one?"""
    for action in dino.KEYS:
        new, next_at = dino.next_pose(pose, action), at + 1
        if next_at == dino.LENGTH:
            if following is None or dino_safe(new, 0, following):
                return True
        elif not any(dino.hits(new, dino.SEGMENTS[segment][next_at + c]) for c in dino.DINO
                     if next_at + c < dino.LENGTH) and dino_safe(new, next_at, segment, following):
            return True
    return False


def play_dino(seed):
    rng = random.Random(seed)
    stats = {"moves": 0, "frames": 0, "best": 0, "jumps": 0, "ducks": 0, "over": 0}
    game, text = dino.Dino(), rng.choice(dino.WORDS)
    skill, after = rng.choice([0.5, 0.97, 1, 1]), 0
    assert dino_seen(text) == (game.pose, game.at, game.track, game.score, game.over)
    for _ in range(400):
        if game.over and after > 5:
            text, game, after = text + rng.choice("rR"), dino.Dino(), 0
        options = rng.sample(sorted(dino.KEYS), 3)
        if rng.random() < 0.8:
            options.sort(key=lambda a: a != "run")
        action = options[0]
        if rng.random() < skill and not game.over:
            for action in options:
                trial = dino.Dino()
                trial.pose, trial.at, trial.track = game.pose, game.at, game.track
                trial.step(action)
                if not trial.over and dino_safe(trial.pose, trial.at, *trial.track[:2]):
                    break
        text += rng.choice(dino.KEYS[action])
        was_over, score = game.over, game.score
        game.step(action)
        after += game.over
        stats["moves"] += 1
        stats["over"] += game.over and not was_over
        stats["best"] = max(stats["best"], game.score)
        stats["jumps"] += game.pose == "j0"
        stats["ducks"] += game.pose == "d0"
        if worth_checking(text, game.score != score or game.over != was_over):
            want = (game.pose, game.at, game.track, game.score, game.over)
            assert dino_seen(text) == want, (text, dino_seen(text), want)
            stats["frames"] += 1
    return stats


def play_menu(seed):
    """Walks through the menu, then checks that the game it picks is the one its name starts."""
    rng = random.Random(seed)
    stats = {"moves": 0, "picks": 0, "ended": 0}
    text, screen = rng.choice(menu_font.WORDS), ("title", 0)
    ticks = rng.choice([0, 0.5, 0.95])
    while True:
        names, adv = shape(text)
        want = {"title": menu_font.title, "menu": menu_font.menu}[screen[0]](screen[1])
        assert names == [menu_font.HIDDEN] * (len(names) - 1) + [want] and sum(adv) == 3900, (text, names)
        key = "." if rng.random() < ticks else rng.choice("wasdxWASDX.\u2190\u2191\u2192\u2193" + "xz " * (stats["moves"] > 60))
        text, screen = text + key, menu_font.after(screen, key)
        stats["moves"] += 1
        if screen is None:
            assert shape(text)[0] == names + [f"u{ord(key):04X}"], text
            stats["ended"] = 1
            return stats
        if screen[0] == "pick":
            break
    stats["picks"] = 1
    word, keys = menu_font.PICKS[screen[1]], "".join(rng.choices("wasdx.r5", k=rng.randrange(12)))
    picked, plain = shape_placed(text + keys), shape_placed(word + keys)
    left = picked[0].index(menu_font.HIDDEN) + picked[0].count(menu_font.HIDDEN)
    assert left == stats["moves"] + 1 and not any(picked[1][:left])
    assert [part[left:] for part in picked] == list(plain), text + keys
    return stats


def typed(text):
    """The glyphs a browser ends up with when text is typed a letter at a time: it keeps
    everything before the last place that is safe to split, and shapes the rest again."""
    glyphs = []                             # (cluster, name, unsafe to split before it)
    for n in range(1, len(text) + 1):
        safe = max((c for c, _, unsafe in glyphs if not unsafe), default=0)
        buf = hb.Buffer()
        buf.add_str(text[safe:n])
        buf.guess_segment_properties()
        hb.shape(FONT, buf)
        glyphs = [g for g in glyphs if g[0] < safe]
        glyphs += [(i.cluster + safe, NAMES[i.codepoint], int(i.flags) & 1) for i in buf.glyph_infos]
    return [name for _, name, _ in glyphs]


def test_typing():
    moves = {"snake": "dww..aassd.r.d", "sokoban": "ssdd2wasdnar", "blocks": "aaw.x.ddxxs.r.x",
             "guess": "18craneslate7aboutzz", "dino": "...w......s..........r..w", "gamefont": "...xs.wsxdd..wrd"}
    for words in (WORDS, sokoban.WORDS, blocks.WORDS, guess.WORDS, dino.WORDS, menu_font.WORDS):
        for word in words:
            keys = moves[word.lower().replace("saur", "")]
            for text in (word + keys, "hi " + word + keys + " bye", word[:3] + word + keys, word + " " + word):
                for n in range(1, len(text) + 1):
                    assert typed(text[:n]) == shape(text[:n])[0], text[:n]


def test_plain_text():
    names, adv = shape("was sad, drew snak")
    assert all(n.startswith("u") for n in names) and set(adv) == {600}
    names, _ = shape("hi snakedd was")          # a game inside a sentence, then normal text
    assert names[:3] == ["u0068", "u0069", "u0020"]
    assert names[-4:] == ["u0020", "u0077", "u0061", "u0073"]
    names, _ = shape("snake sokoban2w ok")      # both games on one line
    assert "s.00.R" in names and "board.1" in names and names[-2:] == ["u006F", "u006B"]
    names, _ = shape("guess5crane dino..w guesssnake")
    assert sum(g == "WIDTH" for g in names) == 3 and "B" not in names
    assert "wk.c.u" in names[-30:], "keys must not show letters from the game before"
    names, _ = shape("guess7guessblocks")
    assert "wn.07" in names and sum(g.startswith("wt.") for g in names) == 11
    names, _ = shape("snakedd snakew")          # two games on one line
    assert sum(n.startswith("s.") for n in names) == 2


GAMES = {"snake": play, "sokoban": play_sokoban, "blocks": play_blocks, "guess": play_guess, "dino": play_dino,
         "menu": play_menu}


def run(job):
    return GAMES[job[0]](job[1])


if __name__ == "__main__":
    test_plain_text()
    test_typing()
    assert dino.always_winnable()[0]
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    chosen = sys.argv[2:] or list(GAMES)
    jobs = [(name, seed) for seed in range(games) for name in chosen]
    with ProcessPoolExecutor(max(1, min(12, (os.cpu_count() or 2) // 2))) as pool:
        results = list(pool.map(run, jobs))
    totals = {}
    for i, name in enumerate(chosen):
        rows = results[i::len(chosen)]
        totals[name] = {k: (max if k == "best" else sum)(row[k] for row in rows) for k in rows[0]}
        print(f"{name}: {games} games ok", totals[name])
    if games >= 100 and chosen == list(GAMES):        # did the games reach the interesting parts?
        assert totals["snake"]["best"] == MAX_SCORE and totals["snake"]["bites"] and totals["snake"]["walls"]
        assert totals["blocks"]["over"] and totals["blocks"]["multi"]
        assert totals["guess"]["won"] and totals["guess"]["lost"]
        assert totals["menu"]["picks"] and totals["menu"]["ended"]
        assert totals["dino"]["over"] and totals["dino"]["best"] > 9
    for text in ("snake" + "dsaw" * 500, "sokoban7" + "dsaw" * 125,
                 "blocks" + ("aaa.x" "ddd.x" ".x" "aw.x" "dw.x" "r") * 40,
                 "dino" + "." * 15 + ("w" + "." * 11 + "r" + "." * 17) * 66):
        t = time.perf_counter()
        shape(text)
        print(f"shaping {len(text)} characters of {text[:4]}: {(time.perf_counter() - t) * 1000:.1f} ms")
