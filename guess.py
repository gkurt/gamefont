"""Rules and answers of the word guessing game, shared by the font generator and the tests."""
ROWS, COLS = 6, 5
WORDS = ("guess", "Guess", "GUESS")
ANSWERS = """
crane light house plant brave storm piano grape sugar tiger
smile bread ocean chair knife lemon music night olive queen
river sheep train uncle voice water youth zebra apple beach
cloud dream eagle flame ghost heart ivory jelly koala llama
mango noise onion pearl quilt robot snake toast ultra vivid
whale extra yacht zesty amber blaze candy dance elbow fairy
globe happy index joker karma label magic nerve opera paper
quick radio salad table union vault wheat oxide yield angel
bacon coral daisy event frost giant honey igloo jewel kayak
laser melon ninja orbit puppy ranch spoon tulip upset level
""".split()
assert len(set(ANSWERS)) == 100 and all(len(w) == COLS for w in ANSWERS)


def grade(guess, answer):
    """One letter per tile: g right place, y elsewhere in the word, a absent."""
    out = ["g" if a == b else "a" for a, b in zip(guess, answer)]
    left = [b for a, b in zip(guess, answer) if a != b]
    for i, ch in enumerate(guess):
        if out[i] == "a" and ch in left:
            out[i] = "y"
            left.remove(ch)
    return "".join(out)


class Guess:
    def __init__(self, number=0):
        self.number, self.letters = number, ""

    @property
    def rows(self):
        return [self.letters[i:i + COLS] for i in range(0, len(self.letters), COLS)]

    @property
    def result(self):
        """"won", "lost" or None while playing"""
        if ANSWERS[self.number] in self.rows:
            return "won"
        return "lost" if len(self.letters) == ROWS * COLS else None

    def type(self, ch):
        """A letter is part of a guess. Digits pick a puzzle, up to two at a time."""
        if not ch.isdigit():
            if not self.result:
                self.letters += ch.lower()
        elif not self.letters and self.number < 10:
            self.number = self.number * 10 + int(ch)
        else:
            self.number, self.letters = int(ch), ""

    def tiles(self):
        """(letter, state) for every tile; p is a guess that is not finished"""
        out = []
        for row in self.rows:
            out += zip(row, grade(row, ANSWERS[self.number]) if len(row) == COLS else "p" * COLS)
        return out

    def keys(self):
        """The best state of every letter guessed so far"""
        best = {}
        for ch, state in self.tiles():
            if state != "p":
                best[ch] = min(state, best.get(ch, "a"), key="gya".index)
        return best
