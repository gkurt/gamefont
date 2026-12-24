# GameFont

**[Play it](https://gkurt.com/gamefont/)** or [download the font](https://gkurt.com/gamefont/dist/GameFont.ttf)

An OpenType font with five games in it. They run in the font's layout rules (GSUB, plus
GPOS to put some pieces in place); there is no code outside the font.

Type `gamefont` for a title screen and a menu: `x` starts, `w` and `s` choose.
Each game has a start screen with its keys: `x` plays, `a` goes back to the menu.
Or type a game's name, then keep typing:

| Game | Keys |
| --- | --- |
| `snake` | `w` `a` `s` `d` turn, `.` goes straight on, `r` restarts. 40 foods wins |
| `sokoban` | `w` `a` `s` `d` move, `r` restarts, `n` is the next level, `1` to `8` pick one |
| `blocks` | falling pieces: `a` `d` move, `w` rotates, `s` or `.` moves down, `x` drops, `r` restarts |
| `guess` | find the five-letter word: letters are guesses, a number from 0 to 99 picks a puzzle |
| `dino` (or `dinosaur`) | `w` jumps, `s` ducks, `.` runs on, `r` restarts |

Typed arrows (`↑` `←` `↓` `→`) work in place of `w` `a` `s` `d`. Backspace undoes a move.
Anything else ends the game, and normal text follows.

The text is the save file: the same letters always give the same game. What looks random
(food, falling pieces, the runner's track) depends on how you have played so far.

A font has no clock, so snake, blocks, dino and the title screen are realtime only where
something types a `.` at a steady pace. The demo page does that with a timer. When one of them is over it is
slightly wider (3950 units instead of 3900), which is how the page knows to stop.

## Files

- `index.html`: demo page; loads the font from `dist/`
- `build.py`: generator, with the snake rules in `features()` in the order they run
- `*_font.py`: the rules and drawing for the other games; `chains.py`: helpers for writing rules
- `menu_font.py`: the title screen and menu. Starting a game turns the key into its name
- `game.py` (snake), `sokoban.py`, `blocks.py`, `guess.py`, `dino.py`: the games' settings and plain Python logic
- `levels.txt`: sokoban levels. Edit by hand (up to 9x7 and 4 boxes; keys only reach level 9), or
  regenerate with `make_levels.py`
- `test_font.py`: plays every game through HarfBuzz and compares it with the Python versions.
  `test_font.py 100 dino` tests just one

## Build and test

```
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python build.py                # writes dist/GameFont.ttf and dist/GameFont.woff2
python test_font.py
```

## Limits

- The app must apply the `ccmp` feature. Only Chromium and HarfBuzz have been tested, and
  the newer games lean on less common features (nested lookups, mark filtering sets).
- Letter glyphs are the classic 5x7 LCD set, basic ASCII only.
- Lines are about four times the font size tall, to fit the board.

Every push to `main` builds, tests and deploys the site.

## Credits

The letters follow the classic 5x7 LCD font, in the form found in Adafruit GFX.

## License

[MIT](LICENSE)
