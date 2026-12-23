"""Runner rules, shared by the font generator and the tests. Every character is one step."""
WORDS = ("dinosaur", "Dinosaur", "DINOSAUR", "dino", "Dino", "DINO")
KEYS = {"run": ".", "jump": "wW\u2191", "duck": "sS\u2193"}

HEIGHT = [1, 2, 3, 3, 3, 2, 1]                     # of each step of a jump
POSES = ["r0", "r1"] + [f"j{i}" for i in range(len(HEIGHT))] + [f"d{i}" for i in range(4)]
LAST_JUMP, LAST_DUCK = f"j{len(HEIGHT) - 1}", "d3"

# The track is made of segments 12 cells long. Obstacles keep clear of the first four
# cells: s small cactus, t tall cactus, b half a bird (at head height, so duck).
LENGTH, VIEW, DINO = 12, 18, (2, 3)                # DINO: the cells it stands on
SEGMENTS = ["......s.....", "......t.....", ".....ss.....", "......sss...", "......bb....",
            "........t...", ".....tt.....", "........s...", "............"]
EMPTY = 8                                          # only used at the start
START = (EMPTY, 0, 4)
MAX_SCORE = 999


def next_pose(pose, action):
    kind, n = pose[0], int(pose[1:])
    if kind == "j":
        if action == "duck" and pose != LAST_JUMP:
            return LAST_JUMP                       # drop out of a jump
        return "r0" if pose == LAST_JUMP else f"j{n + 1}"
    if action != "run":
        return "j0" if action == "jump" else "d0"
    if kind == "d":
        return "r0" if pose == LAST_DUCK else f"d{n + 1}"
    return f"r{1 - n}"


def rows_of(pose):
    """The heights the dinosaur takes up"""
    if pose[0] == "d":
        return {0}
    h = HEIGHT[int(pose[1:])] if pose[0] == "j" else 0
    return {h, h + 1}


OBSTACLES = {"s": {0}, "t": {0, 1}, "b": {1}}


def hits(pose, obstacle):
    return bool(rows_of(pose) & OBSTACLES.get(obstacle, set()))


# A new segment depends on the last one, the score, and the pose when it appears.
def shuffle_by_digit(segment, digit): return (segment * 5 + digit * 3 + 1) % 8
def shuffle_by_pose(segment, pose): return (segment + POSES.index(pose) % 4 * 3) % 8


class Dino:
    def __init__(self):
        self.pose, self.at, self.track, self.score, self.over = "r0", 0, START, 0, False

    def step(self, action):
        if self.over:
            return
        self.pose = next_pose(self.pose, action)
        self.at += 1
        if self.at == LENGTH:
            new = shuffle_by_pose(shuffle_by_digit(self.track[2], self.score % 10), self.pose)
            self.at, self.track = 0, (*self.track[1:], new)
            self.score = (self.score + 1) % (MAX_SCORE + 1)
        self.over = any(hits(self.pose, SEGMENTS[self.track[0]][self.at + c])
                        for c in DINO if self.at + c < LENGTH)


def always_winnable():
    """Is there a way through whatever comes next, from every pose a good player can be in?"""
    def ends(pose, segment):
        poses = {pose}
        for at in range(1, LENGTH + 1):
            poses = {p for q in poses for p in (next_pose(q, a) for a in KEYS)
                     if at + 3 >= LENGTH or not any(hits(p, SEGMENTS[segment][at + c]) for c in DINO)}
        return poses

    good = set(POSES)
    while True:
        # The next segment is visible in time, so the player may choose how to end this one.
        keep = {p for p in good if all(ends(p, s) & good for s in range(8))}
        if keep == good:
            return bool(ends("r0", EMPTY) & good), good
        good = keep
