"""Santa's Countdown: the scenes.

Every scene is a pure function of (days, phase, width): the same arguments
always give the same pixels, so a frame can be redrawn from any thread and
tested without a display. `phase` is an integer animation step; each scene
cycles its moving parts on it (legs, a blinking nose, falling snow, chasing
lights, elves tossing presents), and the caller decides how fast it advances.

All the art is drawn here, in code: no image files.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

H = 32  # every scene is drawn 32 rows high; the plugin scales for taller panels

# ── palette ────────────────────────────────────────────────────────────────
PAL = {
    "R": (220, 0, 0), "r": (120, 0, 0), "W": (255, 255, 255), "w": (190, 190, 200),
    "S": (255, 190, 150), "k": (0, 0, 0), "Y": (255, 200, 0), "y": (180, 130, 0),
    "B": (130, 75, 30), "b": (95, 55, 20), "T": (200, 160, 100), "N": (255, 30, 30),
    "n": (110, 0, 0), "G": (0, 170, 0), "g": (0, 110, 0), "O": (255, 120, 0),
    "P": (200, 0, 200), "C": (0, 160, 255), "L": (230, 150, 70),
}
BULBS = [PAL["R"], PAL["G"], PAL["Y"], PAL["C"], PAL["P"], PAL["O"]]
WHITE, GOLD, GREEN, RED = (255, 255, 255), (255, 200, 0), (0, 200, 0), (255, 0, 0)
GROUND = (235, 240, 255)   # snow on the ground: brighter than a falling flake, so the two never match

# ── fonts ──────────────────────────────────────────────────────────────────
_FONT_NAME = "PressStart2P-Regular.ttf"
_fonts: Dict[int, ImageFont.ImageFont] = {}


def _font_path() -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for base in (Path.cwd(), here.parent.parent, here.parent.parent.parent):
        p = base / "assets" / "fonts" / _FONT_NAME
        if p.exists():
            return p
    return None


def font(size: int) -> ImageFont.ImageFont:
    if size not in _fonts:
        path = _font_path()
        try:
            _fonts[size] = ImageFont.truetype(str(path), size) if path else ImageFont.load_default()
        except OSError:
            _fonts[size] = ImageFont.load_default()
    return _fonts[size]


# ── sprites ────────────────────────────────────────────────────────────────
_sprite_cache: Dict[Tuple[str, ...], Image.Image] = {}


def sprite(rows: List[str], subs: Optional[Dict[str, Tuple[int, int, int]]] = None) -> Image.Image:
    key = tuple(rows) + tuple(sorted((subs or {}).items()))
    im = _sprite_cache.get(key)
    if im is None:
        pal = dict(PAL, **(subs or {}))
        w = max(len(r) for r in rows)
        im = Image.new("RGBA", (w, len(rows)), (0, 0, 0, 0))
        px = im.load()
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch in pal:
                    px[x, y] = tuple(pal[ch]) + (255,)
        _sprite_cache[key] = im
    return im


def paste(img: Image.Image, sp: Image.Image, x: int, y: int) -> None:
    img.paste(sp, (x, y), sp)


_DEER_TOP = [
    "..........T.T...",
    "...........TT...",
    "..........TTTT..",
    "..........bbb..q",
    "..........bkbbNN",
    "...........bb..q",
    "W.bbbbbbbbbbb...",
    ".bbbbbbbbbbbb...",
    "..bbbbbbbbbb....",
]
DEER_LEGS = (
    ["..b.b....b.b....",
     ".b...b..b...b..."],      # stretched out, mid-gallop
    ["...bb.....bb....",
     "...b.b....b.b..."],      # tucked
)

SLEIGH_BODY = [
    "Y.....................Y.",
    "YYYYYYYYYYYYYYYYYYYYYYY.",
    "RRRRRRRRRRRRRRRRRRRRRR..",
    ".RRRRRRRRRRRRRRRRRRRR...",
    "..RRRRRRRRRRRRRRRRRR....",
    "...Y...........Y........",
    "YYYYYYYYYYYYYYYYYYYYYYY.",
    ".......................Y",
]
# A big Santa ("make him bigger", 2026-11-08): 8 wide, 12 rows, facing the
# reindeer, his belt on the sleigh's rim.
SANTA = [
    ".W......",
    ".RR.....",
    "..RRR...",
    "..RRRR..",
    ".WWWWWW.",
    ".SSSSkS.",
    ".SSSSSS.",
    "WWWWWWWW",
    ".WWWWWW.",
    "RRWWWWRR",
    "RRRRRRRR",
    "bbbYYbbb",
]
# His waving arm, (x, y, char) over SANTA: up, the hand swinging in, then out.
SANTA_WAVE = (
    [(8, 10, "R"), (9, 9, "R"), (9, 8, "R"), (9, 7, "R"), (9, 6, "S"), (10, 6, "S")],
    [(8, 10, "R"), (9, 9, "R"), (10, 8, "R"), (11, 7, "R"), (11, 6, "S"), (12, 6, "S")],
)
#: Santa sits forward of the tower of presents with a gap ("move Santa up in
#: the sleigh just a little bit, not attached to the packages").
SANTA_X = 10
SLEIGH_RIM = len(SANTA) - 1      # the body's first row, in the sleigh sprite


# The tower, bottom to top: (width, height, box, ribbon). 21 rows of presents.
TOWER = ((7, 5, PAL["G"], PAL["R"]), (6, 4, PAL["C"], WHITE), (7, 3, PAL["P"], PAL["Y"]),
         (5, 3, PAL["R"], WHITE), (6, 3, PAL["Y"], PAL["R"]), (4, 3, PAL["G"], WHITE))


def present_tower(img: Image.Image, x: int, base: int, phase: int,
                  count: Optional[int] = None, lean: bool = True) -> None:
    """Presents stacked from row `base` up, in the back of the sleigh; the top
    three boxes teeter a pixel or two to the side on alternate steps. `count`
    stacks only the first few (the sleigh being loaded); the bow goes on top
    of a full tower."""
    d = ImageDraw.Draw(img)
    boxes = TOWER if count is None else TOWER[:count]
    y = base
    for i, (w, h, box, rib) in enumerate(boxes):
        tip = (0, 0, 0, 1, 1, 2)[i] if lean and phase % 2 else 0
        bx = x + (7 - w) // 2 + tip
        top = y - h + 1
        d.rectangle([bx, top, bx + w - 1, y], fill=box)
        cx = bx + w // 2
        d.line([(cx, top), (cx, y)], fill=rib)
        d.line([(bx, top + h // 2), (bx + w - 1, top + h // 2)], fill=rib)
        y = top - 1
    if len(boxes) == len(TOWER):
        cx = x + 3 + (2 if lean and phase % 2 else 0)
        d.point([(cx - 1, y), (cx + 1, y), (cx, y)], fill=PAL["Y"])     # a bow on top


def sleigh(pose: int) -> Image.Image:
    """The sleigh with Santa in it, waving: 24 wide, the rim on row SLEIGH_RIM."""
    santa = [list(r) + ["."] * 6 for r in SANTA]
    for x, y, ch in SANTA_WAVE[pose % 2]:
        santa[y][x] = ch
    rows = [["."] * 24 for _ in range(SLEIGH_RIM)] + [list(r) for r in SLEIGH_BODY]
    for y, row in enumerate(santa):
        for x, ch in enumerate(row):
            if ch != "." and SANTA_X + x < 24:
                rows[y][SANTA_X + x] = ch
    return sprite(["".join(r) for r in rows])

# A big snowman ("make the snowman bigger ... it's hard to see the hat", the
# owner, 2026-11-08): 19 wide and 28 rows, nearly the card's height. The hat
# was black -- an unlit LED, so it vanished; now grey with a lighter edge, a
# red band and a sprig of holly. His eyes, smile and buttons stay black: on
# white they read as coal.
SNOWMAN = [
    "......hhhhhhH......",
    "......hhhhhhH......",
    "......hhhhhhH......",
    "......RRRRRgr......",
    "....hhhhhhhhhhH....",
    ".....WWWWWWWWW.....",
    "....WWWkWWWkWWW....",
    "....WWWWWWWOOOO....",
    "....WWWWWWWWWWW....",
    ".....WWkWkWkWW.....",
    "......WWWWWWW......",
    "....RRRRRRRRRRR....",
    ".....WWWWWWRRWW....",
    "....WWWWWWWRRWWW...",
    "...WWWWWWkWWWWWWW..",
    "...WWWWWWWWWWWWWW..",
    "...WWWWWWkWWWWWWW..",
    "....WWWWWWWWWWWW...",
    "..WWWWWWWWWWWWWWW..",
    ".WWWWWWWWkWWWWWWWW.",
    ".WWWWWWWWWWWWWWWWW.",
    "WWWWWWWWWWWWWWWWWWW",
    "WWWWWWWWWkWWWWWWWWW",
    "WWWWWWWWWWWWWWWWWWW",
    ".WWWWWWWWWWWWWWWWW.",
    "..WWWWWWWWWWWWWWW..",
    "....WWWWWWWWWWW....",
]
SNOWMAN_HAT = {"h": (95, 95, 115), "H": (155, 155, 175), "g": PAL["G"], "r": RED}
SNOWMAN_Y = 29 - len(SNOWMAN) + 1      # his base on row 29, the ground below


GINGER_TOP = [
    "....LLLL....",
    "...LLLLLL...",
    "...LkLLkL...",
    "...LLLLLL...",
    "...LWWWWL...",
    "....LLLL....",
]
GINGER_ARMS = (
    ["LLLLLLLLLLLL",
     "LWLLLRLLLLWL"],          # arms out
    ["W..LLLLLL..W",
     "LLLLLRLLLLLL"],          # arms up, waving
)
GINGER_BODY = [
    "...LLLLLL...",
    "...LLRLLL...",
    "...LLLLLL...",
    "...LLRLLL...",
    "..LLL..LLL..",
    "..LL....LL..",
    ".WLL....LLW.",
    ".LL......LL.",
]


ELF_HAT = (
    ["........Y..",
     ".......GG..",
     "......GGG..",
     ".....GGG...",
     "....GGGG...",
     "...GGGGGG..",
     "..WWWWWWW.."],
    [".........Y.",
     "........GG.",
     "......GGG..",
     ".....GGG...",
     "....GGGG...",
     "...GGGGGG..",
     "..WWWWWWW.."],           # the hat's tip swings and the bell jingles
)
ELF_FACE = [
    "..SSSSSSS..",
    "SSSkSSSkSSS",             # pointy ears
    "..SSSRSSS..",
    "...SSSSS...",
]
ELF_BODY = (
    ["..GGGYGGG..",
     ".GGGGGGGGG.",
     "SGGGGYGGGGS",            # hands down
     ".GkkkYkkkG."],
    ["SGGGGYGGGGS",            # hands up, catching
     ".GGGGGGGGG.",
     ".GGGGYGGGG.",
     ".GkkkYkkkG."],
)
ELF_LEGS = [
    "..GGGGGGG..",
    "..RR...RR..",
    "..WW...WW..",
    "..RR...RR..",
    ".bbb...bbb.",
]


def elf(pose: int) -> Image.Image:
    return sprite(ELF_HAT[pose % 2] + ELF_FACE + ELF_BODY[pose % 2] + ELF_LEGS)


RUDOLPH = (255, 0, 0)          # full red, always lit: a dim blink step vanished on the panel
#: The blink grows the nose from 2 to 4 pixels, all the same red. The glow was
#: a pale (255, 110, 90), which the owner's photo showed as yellow on the nose
#: (2026-11-08); any lighter red tips toward yellow on these LEDs.
RUDOLPH_GLOW = RUDOLPH


def reindeer(pose: int, rudolph: bool = False, glow: bool = False) -> Image.Image:
    """A reindeer; Rudolph has a 2-pixel red nose that is always lit and grows
    a pixel above and below on alternate steps."""
    rows = _DEER_TOP + DEER_LEGS[pose % 2]
    if not rudolph:
        return sprite([r.replace("N", "k").replace("q", ".") for r in rows])
    if not glow:
        rows = [r.replace("q", ".") for r in rows]
    return sprite(rows, {"N": RUDOLPH, "q": RUDOLPH_GLOW})


def snowman(img: Image.Image, x: int, wave: int) -> None:
    """The big snowman at x, his stick arms out from his middle: the left one
    steady, the right one waving up and down a step at a time."""
    paste(img, sprite(SNOWMAN, SNOWMAN_HAT), x, SNOWMAN_Y)
    d = ImageDraw.Draw(img)
    y = SNOWMAN_Y + 15
    d.line([(x + 2, y), (x - 2, y - 3)], fill=PAL["B"])           # left arm
    d.point([(x - 3, y - 5), (x - 3, y - 3)], fill=PAL["B"])
    if wave % 2:
        d.line([(x + 16, y), (x + 20, y - 5)], fill=PAL["B"])     # right arm up
        d.point([(x + 21, y - 7), (x + 22, y - 5)], fill=PAL["B"])
    else:
        d.line([(x + 16, y), (x + 20, y - 1)], fill=PAL["B"])     # right arm out
        d.point([(x + 21, y - 3), (x + 22, y - 1)], fill=PAL["B"])


def gingerbread(pose: int) -> Image.Image:
    return sprite(GINGER_TOP + GINGER_ARMS[pose % 2] + GINGER_BODY)


# ── texture: stars, snow ───────────────────────────────────────────────────
# Drawn LAST, over the finished card, and only where the card is dark for a
# pixel all round: so the sky fills the whole width, including between and
# after the words, and never touches a letter or the art. (Drawn first, the
# words' cleared margin wiped it from the words to the edge -- "some of the
# snow was just on half the card", 2026-11-08.)
def _clear_around(base, w: int, x: int, y: int) -> bool:
    if not (0 <= x < w and 0 <= y < H):
        return False
    for yy in range(max(0, y - 1), min(H, y + 2)):
        for xx in range(max(0, x - 1), min(w, x + 2)):
            if base[xx, yy] != (0, 0, 0):
                return False
    return True


def stars(img: Image.Image, n: int, seed: int, phase: int) -> None:
    rnd = random.Random(seed)
    base = img.copy().load()
    px = img.load()
    w = img.width
    for i in range(n):
        x, y = rnd.randrange(w), rnd.randrange(H)
        if _clear_around(base, w, x, y):
            v = (60, 120, 200)[(i + phase) % 3]
            px[x, y] = (v, v, v)


def snow(img: Image.Image, n: int, seed: int, phase: int, floor: int = H) -> None:
    rnd = random.Random(seed)
    base = img.copy().load()
    px = img.load()
    w = img.width
    for _ in range(n):
        x0, y0 = rnd.randrange(w), rnd.randrange(floor)
        big = rnd.random() < 0.2
        drift = rnd.choice((-1, 0, 1))
        y = (y0 + phase * (2 if big else 1)) % floor
        x = (x0 + drift * (phase // 2)) % w
        if big:
            dots, colour = [(x, y), (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)], (200, 220, 255)
        else:
            dots, colour = [(x, y)], (220, 230, 255)
        for dx, dy in dots:
            if _clear_around(base, w, dx, dy):
                px[dx, dy] = colour


# ── text ───────────────────────────────────────────────────────────────────
def _draw(img: Image.Image) -> ImageDraw.ImageDraw:
    d = ImageDraw.Draw(img)
    d.fontmode = "1"
    return d


def text_width(s: str, size: int) -> int:
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    return int(d.textlength(s, font=font(size)))


class Words:
    """What a scene says: the count (or the day itself) and two short lines.

    Three sizes, tried in order until one fits beside the art: the number with
    both lines (0), the number with one word (1), the number alone (2).
    """

    def __init__(self, days: int, top: str, bottom: str):
        self.days = days
        if days <= 0:
            self.big, self.top, self.bottom, self.word = "", "MERRY", "CHRISTMAS!", "XMAS!"
        else:
            self.big = str(days)
            self.top = top if days != 1 else top.replace("DAYS", "DAY")
            self.bottom = bottom
            self.word = "DAY" if days == 1 else "DAYS"

    def _lines(self, level: int) -> List[str]:
        if level == 0:
            return [self.top, self.bottom]
        if level == 1 or not self.big:
            return [self.word]
        return []

    def width(self, level: int = 0) -> int:
        big = text_width(self.big, 16) if self.big else 0
        lines = self._lines(level)
        gap = 5 if big and lines else 0
        return big + gap + max([text_width(t, 8) for t in lines] or [0])

    def draw(self, img: Image.Image, x: int, colours, level: int = 0) -> int:
        """Clears a margin round the words, draws them at x; returns the right edge.

        colours = (big, top, bottom)."""
        right = x + self.width(level)
        ImageDraw.Draw(img).rectangle([x - 2, 4, right + 1, 28], fill=(0, 0, 0))
        d = _draw(img)
        if self.big:
            d.text((x, 8), self.big, font=font(16), fill=colours[0])
            x += text_width(self.big, 16) + 5
        lines = self._lines(level)
        if len(lines) == 2:
            d.text((x, 7), lines[0], font=font(8), fill=colours[1])
            d.text((x, 18), lines[1], font=font(8), fill=colours[2])
        elif lines:
            d.text((x, 12), lines[0], font=font(8), fill=colours[1])
        return right


def place_words(img: Image.Image, words: Words, art_right: int, colours) -> int:
    """The words after the art, as large as fits; the number over the art if nothing does.

    Returns the words' right edge."""
    w = img.width
    for level in (0, 1, 2):
        if art_right + 6 + words.width(level) <= w:
            return words.draw(img, art_right + 6, colours, level)
    return words.draw(img, max(2, w - words.width(2) - 1), colours, 2)


def spare(img: Image.Image, right: int, need: int, count: int = 1, gap: int = 4) -> List[int]:
    """Where up to `count` decorations `need` wide fit after `right`, centred in
    the space left on the card. Empty when not even one fits: the owner's
    complaint was a black right-hand side, so every scene fills it when it can.
    """
    room = img.width - right - 2
    n = min(count, (room + gap) // (need + gap)) if room >= need else 0
    if n <= 0:
        return []
    span = n * need + (n - 1) * gap
    x0 = right + 1 + (room - span) // 2
    return [x0 + i * (need + gap) for i in range(n)]


def light_string(img: Image.Image, phase: int, bottom: bool = False) -> None:
    """A string of bulbs across the card, chasing; along the bottom it hangs upward."""
    d = ImageDraw.Draw(img)
    w = img.width
    sag = [1 + int(2.5 * (1 - abs(((x % 32) - 16) / 16.0))) for x in range(w)]
    ys = [H - 1 - y for y in sag] if bottom else sag
    d.line(list(zip(range(w), ys)), fill=(0, 90, 0))
    shift = 3 if bottom else 0
    for i, x in enumerate(range(4, w, 8)):
        on = (i + phase + shift) % 3 != 0
        c = BULBS[(i + phase + shift) % len(BULBS)] if on else (40, 40, 40)
        y = ys[x]
        if bottom:
            d.rectangle([x, y - 3, x + 1, y - 1], fill=c)
        else:
            d.rectangle([x, y + 1, x + 1, y + 3], fill=c)


# ── the scenes ─────────────────────────────────────────────────────────────
def scene_sleigh(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TILL CHRISTMAS")
    team = 4 if width >= 192 else (1 if width >= 96 else 0)
    x = 2
    sleigh_y = 15 + (phase % 2)
    paste(img, sleigh(phase), x, sleigh_y + 7 - SLEIGH_RIM)   # the rim stays on sleigh_y + 7
    present_tower(img, x, sleigh_y + 6, phase)
    right = x + 24
    if team:
        dx = x + 26
        last = None
        for i in range(team):
            rudolph = i == team - 1
            y = 13 - i * 2 + ((phase + i) % 2)
            paste(img, reindeer(phase + i, rudolph, phase % 2 == 0), dx, y)
            last = (dx, y)
            dx += 17
        d = ImageDraw.Draw(img)
        d.line([(x + 22, sleigh_y + 7), (last[0] + 12, last[1] + 7)], fill=PAL["y"])
        right = dx
    place_words(img, words, right, (GOLD, WHITE, GREEN))
    if width >= 192:  # the moon, after the words: their margin would bite it
        d = ImageDraw.Draw(img)
        d.ellipse([width - 18, 2, width - 5, 15], fill=(255, 240, 170))
        d.ellipse([width - 22, 0, width - 9, 13], fill=(0, 0, 0))
    stars(img, width // 6, 1, phase)
    return img


def scene_snowman(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "SNOWY DAYS", "TILL CHRISTMAS")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 30, width - 1, 31], fill=GROUND)
    snowman(img, 5, phase)
    right = place_words(img, words, 27, ((0, 200, 255), WHITE, (0, 200, 255)))
    for sx in spare(img, right, 26):          # a second one waves back
        snowman(img, sx + 4, phase + 1)
    snow(img, width // 4, 2, phase, floor=29)
    return img


#: The star on top of every tree: seven wide, steady gold (the owner picked it,
#: 2026-11-08, over the old five-pixel plus that read as a cross flashing
#: white and gold). Drawn with its bottom two rows over the tree's tip.
STAR = ["...Y...", "..YYY..", "YYYYYYY", ".YYYYY.", "..YYY..", ".YY.YY.", "YY...YY"]


def tree_star(d: ImageDraw.ImageDraw, cx: int, top: int) -> None:
    d.point([(cx - 3 + x, top + y) for y, row in enumerate(STAR)
             for x, ch in enumerate(row) if ch == "Y"], fill=PAL["Y"])


def _tree(img: Image.Image, x: int, phase: int) -> int:
    """A tree with blinking ornaments and a star on top; returns its right edge."""
    d = ImageDraw.Draw(img)
    cx = x + 11
    for top, half, bottom in ((4, 5, 11), (8, 8, 18), (13, 11, 27)):
        d.polygon([(cx, top), (cx - half, bottom), (cx + half, bottom)], fill=PAL["G"])
    d.rectangle([cx - 2, 28, cx + 2, 31], fill=PAL["B"])
    tree_star(d, cx, -1)              # its top point just off the card; the tip at row 4
    spots = [(cx - 1, 8), (cx + 2, 12), (cx - 4, 15), (cx + 4, 17), (cx - 6, 22),
             (cx + 1, 21), (cx + 7, 24), (cx - 2, 25)]
    for i, (sx, sy) in enumerate(spots):
        c = BULBS[(i + phase) % len(BULBS)]
        d.rectangle([sx, sy, sx + 1, sy + 1], fill=c)
    return x + 23


def _present(img: Image.Image, x: int, w: int, h: int, box, ribbon, lift: int) -> None:
    d = ImageDraw.Draw(img)
    top = H - h - lift
    d.rectangle([x, top, x + w - 1, H - 1 - lift], fill=box)
    cx = x + w // 2
    d.rectangle([cx - 1, top, cx, H - 1 - lift], fill=ribbon)
    d.rectangle([x, top + h // 2, x + w - 1, top + h // 2 + 1], fill=ribbon)
    d.point([(cx - 3, top - 2), (cx - 2, top - 1), (cx + 2, top - 2), (cx + 1, top - 1),
             (cx - 2, top - 3), (cx + 1, top - 3)], fill=ribbon)


PRESENTS = ((12, 10, PAL["R"], PAL["Y"]), (9, 14, PAL["C"], WHITE),
            (14, 7, PAL["G"], PAL["R"]), (8, 9, PAL["P"], PAL["Y"]))


def scene_presents(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TILL PRESENTS!")
    x = _tree(img, 2, phase) + 1
    count = 4 if width >= 192 else (2 if width >= 96 else 0)
    for i, (w, h, box, rib) in enumerate(PRESENTS[:count]):
        _present(img, x, w, h, box, rib, 2 if phase % count == i else 0)
        x += w + 1
    right = place_words(img, words, x, (RED, WHITE, GREEN))
    for tx in spare(img, right, 23):
        _tree(img, tx, phase + 1)
    stars(img, width // 10, 3, phase)
    return img


def scene_gingerbread(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TILL CHRISTMAS")
    count = 3 if width >= 192 else 1
    x = 4
    for i in range(count):
        up = (phase + i) % 2
        paste(img, gingerbread(phase + i), x, 10 - 2 * up)
        x += 16
    right = place_words(img, words, x - 2, (PAL["L"], WHITE, PAL["L"]))
    for j, gx in enumerate(spare(img, right, 12, count=3)):
        up = (phase + j + 1) % 2
        paste(img, gingerbread(phase + j + 1), gx, 10 - 2 * up)
    stars(img, width // 6, 4, phase)
    return img


def scene_lights(days: int, phase: int, width: int) -> Image.Image:
    """Lights along the top and bottom, the number flashing colours digit by
    digit, and the words stretched to the right edge, every letter flashing."""
    img = Image.new("RGB", (width, H))
    light_string(img, phase)
    light_string(img, phase, bottom=True)
    d = _draw(img)
    if days <= 0:
        line, big = "MERRY CHRISTMAS!", ""
    else:
        big = str(days)
        line = ("DAY" if days == 1 else "DAYS") + " TILL CHRISTMAS"
    x = 4
    for j, ch in enumerate(big):
        d.text((x, 8), ch, font=font(16), fill=BULBS[(phase * 2 + j * 3) % len(BULBS)])
        x += text_width(ch, 16)
    if big:
        x += 6
    if x + text_width(line, 8) > width:
        line = line.split(" TILL")[0] if big else "XMAS!"
    if x + text_width(line, 8) > width:
        line = ""
    if not line:
        return img
    # Stretch the line to end 3px from the edge: the spare room goes between
    # the letters, so the words fill the card.
    chars = list(line)
    gaps = max(1, len(chars) - 1)
    spare_px = min(max(0, width - 3 - x - text_width(line, 8)), 6 * gaps)
    i = phase
    for n, ch in enumerate(chars):
        cx = x + sum(text_width(c, 8) for c in chars[:n]) + spare_px * n // gaps
        if ch != " ":
            d.text((cx, 12), ch, font=font(8), fill=BULBS[i % len(BULBS)])
            i += 1
    return img


BOOT = (110, 110, 120)   # grey, not black: black is an unlit LED and the boots vanished


def _santa_legs(d: ImageDraw.ImageDraw, x: int, phase: int) -> None:
    """Santa stuck in a chimney whose top is x..x+11 at row 15: his coat at the
    rim and both legs in the air, kicking in turn -- one up while the other
    drops 4 rows."""
    d.rectangle([x + 1, 11, x + 10, 14], fill=PAL["R"])         # his coat
    d.rectangle([x + 1, 14, x + 10, 14], fill=WHITE)            # fur trim
    for j, lx in enumerate((x + 2, x + 7)):
        top = 0 if (phase + j) % 2 == 0 else 4
        d.rectangle([lx, top + 3, lx + 2, 11], fill=PAL["R"])    # trousers
        d.rectangle([lx, top + 2, lx + 2, top + 2], fill=WHITE)  # cuff
        d.rectangle([lx, top, lx + 2, top + 1], fill=BOOT)       # boot
        toe = lx - 1 if j == 0 else lx + 3                       # toes point out
        d.point((toe, top + 1), fill=BOOT)


def scene_chimney(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TILL SANTA COMES!")
    d = ImageDraw.Draw(img)
    hw = 44 if width >= 128 else 30                 # the house, small so Santa reads
    cx = 27 if hw == 44 else 14                     # the chimney's left edge
    brick, mortar = (170, 60, 40), (110, 40, 30)
    d.rectangle([cx, 16, cx + 11, 27], fill=brick)
    for yy in (19, 22, 25):
        d.line([(cx, yy), (cx + 11, yy)], fill=mortar)
    apex = hw // 2
    d.polygon([(0, 31), (0, 27), (apex, 19), (hw, 27), (hw, 31)], fill=(120, 30, 30))
    d.line([(0, 27), (apex, 19), (hw, 27)], fill=WHITE)
    glow = (255, 200, 80) if phase % 4 else (255, 170, 60)
    wx = 7 if hw == 44 else 5
    d.rectangle([wx, 27, wx + 6, 31], fill=glow)
    d.line([(wx + 3, 27), (wx + 3, 31)], fill=(120, 30, 30))
    d.line([(wx, 29), (wx + 6, 29)], fill=(120, 30, 30))
    d = ImageDraw.Draw(img)
    d.rectangle([cx - 1, 15, cx + 12, 16], fill=WHITE)          # snow on the rim
    _santa_legs(d, cx, phase)
    right = place_words(img, words, max(hw, cx + 13) + 2, (RED, WHITE, GOLD))
    for mx in spare(img, right, 12):
        d = ImageDraw.Draw(img)
        d.ellipse([mx, 4, mx + 11, 15], fill=(255, 240, 170))
        d.ellipse([mx - 4, 2, mx + 7, 13], fill=(0, 0, 0))
    snow(img, width // 6, 5, phase)
    return img


def scene_elves(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "ELVES ARE BUSY!")
    count = 3 if width >= 192 else 1
    x = 3
    gifts = ((PAL["R"], PAL["Y"]), (PAL["C"], WHITE))
    for i in range(count):
        hop = (phase + i) % 2
        paste(img, elf(phase + i), x, 10 - 2 * hop)
        x += 12
        if i < count - 1:
            # a present tossed between two elves: up on one step, down the next
            box, rib = gifts[i % 2]
            up = 8 if (phase + i) % 2 else 2
            _present(img, x, 8, 7, box, rib, up)
            x += 10
    right = place_words(img, words, x, (PAL["G"], WHITE, PAL["R"]))
    spot = spare(img, right, 12)
    if spot:
        ex = spot[0]
        hop = (phase + 1) % 2
        paste(img, elf(phase + 1), ex, 10 - 2 * hop)
        _throw(img, x - 2, ex - 3, phase)
    snow(img, width // 8, 6, phase)
    return img


THROW_STEPS = 8   # steps for one throw across the card; then the next present


def _throw(img: Image.Image, left: int, right: int, phase: int) -> None:
    """A present thrown in a high arc from the left elves to the elf on the right,
    over the words. Always left to right: each throw is a new present, in the
    next colour (the owner, 2026-11-08: "throw the package from the left to the
    right elf")."""
    k = phase % THROW_STEPS
    t = k / (THROW_STEPS - 1)
    box, rib = THROWN[(phase // THROW_STEPS) % len(THROWN)]
    x = int(round(left + (right - left) * t))
    lift = int(round(4 + 22 * math.sin(math.pi * t)))   # the present's bottom, rows up
    _present(img, x - 3, 7, 6, box, rib, min(lift, H - 9))


THROWN = ((PAL["P"], PAL["Y"]), (PAL["R"], WHITE), (PAL["C"], PAL["Y"]), (PAL["Y"], PAL["R"]))


# ── the workshop: elves building a present, one step at a time ────────────
BUILD_STEPS = 8   # bottom, sides, box, lid, ribbon down, ribbon across, bow, done
WOOD, WOOD_DARK = (150, 90, 40), (100, 60, 25)
HAMMER_HEAD = (150, 150, 160)
BUILT = ((PAL["R"], PAL["Y"]), (PAL["C"], WHITE), (PAL["G"], PAL["R"]), (PAL["P"], PAL["Y"]))


def _build(d: ImageDraw.ImageDraw, x: int, phase: int, w: int = 12) -> None:
    """The present on the bench, x..x+w-1, its bottom on row 24, as far along as
    this step of the build."""
    k = phase % BUILD_STEPS
    box, rib = BUILT[(phase // BUILD_STEPS) % len(BUILT)]
    full = 9
    h = (2, 5, full, full, full, full, full, full)[k]
    top = 25 - h
    d.rectangle([x, top, x + w - 1, 24], fill=box)
    if k >= 3:                                   # the lid
        lid = tuple(min(255, c + 70) for c in box)
        d.rectangle([x - 1, top, x + w, top + 1], fill=lid)
    cx = x + w // 2
    if k >= 4:                                   # ribbon down
        d.rectangle([cx - 1, top, cx, 24], fill=rib)
    if k >= 5:                                   # ribbon across
        d.rectangle([x, top + 4, x + w - 1, top + 5], fill=rib)
    if k >= 6:                                   # the bow
        d.point([(cx - 3, top - 2), (cx - 2, top - 1), (cx + 2, top - 2), (cx + 1, top - 1),
                 (cx - 2, top - 3), (cx + 1, top - 3), (cx - 1, top - 1), (cx, top - 1)], fill=rib)
    if k == 7:                                   # done: it sparkles
        d.point([(x - 3, top - 2), (x + w + 2, top - 1), (x - 2, top + 4),
                 (x + w + 3, top + 5), (cx, top - 6)], fill=WHITE)


def _hammer(d: ImageDraw.ImageDraw, phase: int, box_x: int, box_top: int) -> None:
    """The left elf's hammer: raised over his shoulder on one step, and on the
    next swung level into the side of the box, sparks flying where it lands."""
    steel, steel_dark = (185, 185, 195), (120, 120, 130)
    if phase % 2:
        # raised: hands up at row 22, the handle tilted back, the head on top
        d.line([(11, 21), (14, 15)], fill=WOOD)
        d.line([(12, 21), (15, 15)], fill=WOOD_DARK)
        d.rectangle([12, 12, 18, 14], fill=steel)
        d.rectangle([12, 14, 18, 14], fill=steel_dark)
    else:
        # striking: hands down at row 24, the handle level, the head on the box
        y = min(max(box_top + 1, 18), 21)     # above the bench (row 25), even for a low box
        d.line([(12, y + 1), (box_x - 5, y + 1)], fill=WOOD)
        d.rectangle([box_x - 4, y - 2, box_x - 2, y + 3], fill=steel)
        d.rectangle([box_x - 4, y - 2, box_x - 4, y + 3], fill=steel_dark)
        d.point([(box_x - 1, y - 4), (box_x + 1, y - 3), (box_x - 2, y - 5),
                 (box_x, y + 5), (box_x + 2, y - 1)], fill=PAL["Y"])


def scene_workshop(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS LEFT", "TO MAKE TOYS!")
    d = ImageDraw.Draw(img)
    k = phase % BUILD_STEPS
    # Below 96 columns only the hammering elf fits, at a short bench with a
    # narrower box; from 96 the wrapping elf joins him.
    narrow = width < 96
    bench_right, box_x, box_w = (28, 20, 8) if narrow else (46, 24, 12)
    d.rectangle([13, 25, bench_right, 26], fill=WOOD)
    d.rectangle([14, 27, 15, 31], fill=WOOD_DARK)
    d.rectangle([bench_right - 2, 27, bench_right - 1, 31], fill=WOOD_DARK)
    _build(d, box_x, phase, box_w)
    # the hammering elf on the left: busy while the box goes together
    hammering = k < 4
    paste(img, elf(1 if (hammering and phase % 2) or k == 7 else 0), 1, 11 - (2 if k == 7 else 0))
    if hammering:
        h = (2, 5, 9, 9)[k]
        _hammer(d, phase, box_x, 25 - h)
    # the wrapping elf on the right: hands up while the ribbon and bow go on,
    # and both hop when it is done
    wrapping = 4 <= k <= 6
    hop = 2 if k == 7 else 0
    if narrow:
        # the number sits 2px after the bench (place_words adds 6): 64 columns
        # hold the elf, the bench and "47"
        right = place_words(img, words, bench_right - 3, (PAL["G"], WHITE, GOLD))
    else:
        paste(img, elf(1 if wrapping or k == 7 else 0), 47, 11 - hop)
        if wrapping:
            # the ribbon runs from the wrapping elf's raised hand to the box
            _, rib = BUILT[(phase // BUILD_STEPS) % len(BUILT)]
            d.line([(47, 22), (box_x + box_w, 18 + (phase % 2) * 2)], fill=rib)
        right = place_words(img, words, 58, (PAL["G"], WHITE, GOLD))
    # finished presents piling up on the right, when there is room
    pile = spare(img, right, 18)
    if pile:
        px = pile[0]
        _present(img, px, 8, 7, PAL["R"], PAL["Y"], 0)
        _present(img, px + 9, 8, 9, PAL["C"], WHITE, 0)
        _present(img, px + 4, 7, 6, PAL["G"], PAL["R"], 9)
    stars(img, width // 10, 7, phase)
    return img


# ── loading the sleigh: elves hand presents up into it, one at a time ─────
#: Each present takes two steps (in the first elf's hands, then the second's),
#: then two steps with the sleigh full: the elves hop and the tower sparkles.
LOAD_STEPS = 2 * len(TOWER) + 2
LOAD_RIM = 22      # the parked sleigh's rim row: its runners on row 29, the ground below


def _box(d: ImageDraw.ImageDraw, x: int, bottom: int, w: int, h: int, box, rib) -> None:
    top = bottom - h + 1
    d.rectangle([x, top, x + w - 1, bottom], fill=box)
    cx = x + w // 2
    d.line([(cx, top), (cx, bottom)], fill=rib)
    d.line([(x, top + h // 2), (x + w - 1, top + h // 2)], fill=rib)


def _carry(img: Image.Image, ex: int, gift, high: bool) -> None:
    """An elf standing at ex with a present balanced on the tip of his hat,
    up against the sky; `high`, he hops it up to load it. With no present, he
    just stands, hands down.

    The owner, 2026-11-08, on the wall: first "Fix these elves arms they're
    really long" (an overhead lift on arms eleven rows long), then of the
    present held at the chest instead, "It's hard to make out the presents in
    the middle" -- a box on a green coat blurs into it. Of three mock-ups they
    picked B: on his hat, where it has black all round and needs no arms."""
    d = ImageDraw.Draw(img)
    if gift is None:
        paste(img, elf(0), ex, 10)
        return
    w, h, box, rib = gift
    lift = 2 if high else 0
    paste(img, elf(1), ex, 10 - lift)
    _box(d, ex + 8 - w // 2, 9 - lift, w, h, box, rib)    # sitting on his hat's tip


def scene_loading(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TO LOAD UP!")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 30, width - 1, 31], fill=GROUND)
    n = len(TOWER)
    k = phase % LOAD_STEPS
    done = k >= 2 * n
    loaded = n if done else k // 2
    gift = None if done else TOWER[k // 2]
    wide, narrow = width >= 192, width < 96
    if narrow:
        sx = 2                 # the sleigh alone; its tower still grows
    else:
        # the stack they load from, beside the left elf: the presents still to
        # go, the next one on top. It goes down as the sleigh's tower goes up
        # (the owner, 2026-11-08: "a stack of presents on the left ... and it
        # goes down").
        y = 29
        for w, h, box, rib in reversed(TOWER[k // 2 + 1:] if not done else ()):
            _box(d, 1 + (7 - w) // 2, y, w, h, box, rib)
            y -= h
        # black between the pile, the elves and the sleigh: touching, they ran
        # together into one shape on the wall
        near = 26 if wide else 11                       # the elf by the sleigh
        sx = near + 14
        if done:
            hop = k == 2 * n
            for ex in ((11, near) if wide else (near,)):
                paste(img, elf(1 if hop else 0), ex, 8 if hop else 10)
        elif wide:
            # the elf at the pile puts each present on his hat; the elf by the
            # sleigh takes it on his and hops it up, and next step it is aboard
            first = k % 2 == 0
            _carry(img, 11, gift if first else None, False)
            _carry(img, near, None if first else gift, True)
        else:
            _carry(img, near, gift, k % 2 == 1)
    paste(img, sleigh(phase), sx, LOAD_RIM - SLEIGH_RIM)
    present_tower(img, sx, LOAD_RIM - 1, 0, count=loaded, lean=False)
    if done:   # all aboard: the tower sparkles
        spots = ((sx - 2, 3), (sx + 8, 6), (sx - 3, 12), (sx + 9, 1)) if k % 2 == 0 else                 ((sx - 2, 7), (sx + 8, 2), (sx - 3, 1), (sx + 9, 10))
        d.point(list(spots), fill=WHITE)
    right = sx + 24
    if wide:
        # two reindeer waiting in harness, Rudolph in front, pawing the snow
        rx = sx + 26
        for i in range(2):
            paste(img, reindeer(phase + i, i == 1, phase % 2 == 0), rx, 19)
            rx += 17
        d.line([(sx + 22, LOAD_RIM), (rx - 17 + 12, 26)], fill=PAL["y"])
        right = rx
    right = place_words(img, words, right, (PAL["R"], WHITE, GREEN))
    pile = spare(img, right, 17)
    if pile:               # more presents waiting their turn
        px = pile[0]
        _box(d, px, 29, 8, 7, PAL["R"], PAL["Y"])
        _box(d, px + 9, 29, 8, 7, PAL["G"], WHITE)
        _box(d, px + 5, 22, 7, 5, PAL["Y"], PAL["R"])
    snow(img, width // 6, 9, phase, floor=29)
    return img


# ── trimming the tree: Santa hangs the low ornaments, the elf on a step
# ladder the high ones and the star ────────────────────────────────────────
# Nobody has long arms (the owner, 2026-11-08, on the mock-up: "I do not
# like the long arms of Santa and the elf"): Santa walks along the front of
# the tree to each ornament, right to left so he never hides one he has hung,
# and the tree is short enough for the elf on the ladder to reach the top.
SANTA_STAND = [
    "....W......",
    "...RR......",
    "..RRRR.....",
    ".RRRRRR....",
    ".WWWWWWW...",
    ".SSSSkSS...",
    ".SSSSSSS...",
    "WWWWWWWWW..",
    ".WWWWWWW...",
    "RRWWWWWRR..",
    "RRRRRRRRR..",
    "RRRRRRRRR..",
    "bbbbYbbbb..",
    "RRRRRRRRR..",
    "RRRRRRRRR..",
    ".WWWWWWW...",
    ".RRR.RRR...",
    ".RRR.RRR...",
    ".KKK.KKK...",
]
STAND_Y = 29 - len(SANTA_STAND) + 1      # boots on row 29, the ground below
TRIM_TIERS = ((8, 4, 13), (11, 7, 19), (15, 10, 25))   # top, half width, bottom; top first
#: Where each ornament hangs, from the tree's middle; 2x2 each.
TRIM_SPOTS = ((0, 10), (1, 14), (-3, 16), (3, 18), (-6, 22), (0, 21), (5, 23), (-2, 24))
#: Who hangs what, in order: Santa right to left along the bottom, then the
#: elf the two at the top. (spot, "out" or "up" for Santa's arm, "elf")
TRIM_ORDER = ((6, "out"), (3, "up"), (5, "out"), (7, "out"), (2, "up"), (4, "out"),
              (1, "elf"), (0, "elf"))
TRIM_STEPS = len(TRIM_ORDER) + 3          # the ornaments, the star, two steps lit up


def _standing_santa(img: Image.Image, x: int, arm: str, hop: int = 0, reach: int = 0) -> None:
    """Santa on his feet; his right arm "down", "out" to row `reach`, "up" a
    little, or "wave" -- never longer than a few pixels."""
    y = STAND_Y - hop
    paste(img, sprite(SANTA_STAND, {"K": BOOT}), x, y)
    d = ImageDraw.Draw(img)
    sh = (x + 8, y + 10)
    hand = {"down": (x + 9, y + 15), "out": (x + 10, reach or y + 10), "up": (x + 9, y + 6),
            "wave": (x + 10, y + 5)}[arm]
    d.line([sh, hand], fill=PAL["R"])
    d.point([hand], fill=PAL["S"])


def _trim_tree(d: ImageDraw.ImageDraw, cx: int, hung, star: bool, lit: Optional[int]) -> None:
    d.rectangle([cx - 2, 26, cx + 2, 29], fill=PAL["B"])
    for top, half, bottom in reversed(TRIM_TIERS):
        d.polygon([(cx, top), (cx - half, bottom), (cx + half, bottom)], fill=PAL["G"])
    for i in hung:
        sx, sy = TRIM_SPOTS[i]
        c = BULBS[(i + (lit or 0)) % len(BULBS)]
        d.rectangle([cx + sx, sy, cx + sx + 1, sy + 1], fill=c)
    if star:
        tree_star(d, cx, 3)           # rows 3-9, over the tip at row 8


def scene_tree(days: int, phase: int, width: int) -> Image.Image:
    img = Image.new("RGB", (width, H))
    words = Words(days, "DAYS", "TILL CHRISTMAS")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 30, width - 1, 31], fill=GROUND)
    k = phase % TRIM_STEPS
    n = len(TRIM_ORDER)
    hung = [i for i, _ in TRIM_ORDER[:min(k + 1, n)]]
    star = k >= n
    lit = k if k > n else None
    if width < 96:
        # the tree alone: ornaments, then the star, appear by themselves
        cx = 12
        _trim_tree(d, cx, hung, star, lit)
        right = cx + 11
    else:
        cx = 22
        _trim_tree(d, cx, hung, star, lit)
        # the elf on a ladder just right of the tree, his hand at its top
        ex = cx + 5
        lx = ex + 2
        d.line([(lx, 20), (lx, 29)], fill=WOOD)
        d.line([(lx + 4, 20), (lx + 4, 29)], fill=WOOD)
        for y in (20, 23, 26, 29):
            d.line([(lx + 1, y), (lx + 3, y)], fill=WOOD)
        last = cx + TRIM_SPOTS[TRIM_ORDER[5][0]][0] - 11     # where Santa ends up
        reach = None                                         # the elf's hand
        if k < n and TRIM_ORDER[k][1] != "elf":
            spot, arm = TRIM_ORDER[k]
            sx = cx + TRIM_SPOTS[spot][0] - (11 if arm == "out" else 10)
            _standing_santa(img, sx, arm, reach=TRIM_SPOTS[spot][1])
            paste(img, elf(0), ex, 0)                       # waiting, hands down
        elif k < n:                                         # the elf hangs the top two
            _standing_santa(img, last, "down")
            paste(img, elf(1), ex, 0)
            sx_, sy_ = TRIM_SPOTS[TRIM_ORDER[k][0]]
            reach = (cx + sx_ + 2, sy_)
        elif k == n:                                        # and puts the star on top
            _standing_santa(img, last, "down")
            paste(img, elf(1), ex, 0)
            reach = (cx + 4, 6)
        else:                                               # lit up: Santa waves, the elf cheers
            _standing_santa(img, last, "wave", 2 if k % 2 else 0)
            paste(img, elf(k % 2), ex, 0)
        if reach:
            d.line([(ex, 11), reach], fill=PAL["G"])
            d.point([reach], fill=PAL["S"])
        right = ex + 11
    right = place_words(img, words, right, (GREEN, WHITE, PAL["R"]))
    for tx in spare(img, right, 23, count=2):
        _tree(img, tx, phase + 1)
    snow(img, width // 7, 13, phase, floor=29)
    return img


# ── the clock: the time in candy-cane stripes ─────────────────────────────
#: The time the clock card shows when no time is passed in (tests, previews):
#: 4:32:15 PM, a second later every step, so a frame is still a pure function
#: of its arguments. The plugin always passes the real time.
DEMO_TIME = (16, 32, 15)
def candy_text(img: Image.Image, xy, s: str, size: int, phase: int) -> None:
    """Text filled with red and white diagonal stripes that roll along a step
    at a time."""
    mask = Image.new("L", img.size)
    md = ImageDraw.Draw(mask)
    md.fontmode = "1"
    md.text(xy, s, font=font(size), fill=255)
    box = mask.getbbox()
    if not box:
        return
    stripes = Image.new("RGB", img.size)
    px = stripes.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            px[x, y] = PAL["R"] if ((x + y + phase * 2) // 3) % 2 else WHITE
    img.paste(stripes, (0, 0), mask)


def scene_clock(days: int, phase: int, width: int, now=None, hour24: bool = False) -> Image.Image:
    """The time, ticking every second, in candy-cane stripes that roll along,
    centred over the date and the days to go (the owner, 2026-11-08: the clock
    centred over the days to go, and no candy canes)."""
    img = Image.new("RGB", (width, H))
    d = _draw(img)
    if now is None:
        from datetime import datetime, timedelta
        now = datetime(2026, 11, 8, *DEMO_TIME) + timedelta(seconds=phase)
    hour = now.hour if hour24 else (now.hour % 12) or 12
    hm, ss = ("%02d:%02d" if hour24 else "%d:%02d") % (hour, now.minute), ":%02d" % now.second
    ap = "" if hour24 else ("AM" if now.hour < 12 else "PM")
    togo = "MERRY CHRISTMAS!" if days <= 0 else ("1 DAY TO GO" if days == 1 else "%d DAYS TO GO" % days)
    short = "XMAS!" if days <= 0 else ("1 DAY" if days == 1 else "%d DAYS" % days)
    date = now.strftime("%a").upper() + " " + now.strftime("%m/%d/%y")

    def line(parts):
        """The bottom line, centred: (text, colour) pieces 8px apart."""
        total = sum(text_width(t, 8) for t, _ in parts) + 8 * (len(parts) - 1)
        x = (width - total) // 2
        for t, c in parts:
            d.text((x, 23), t, font=font(8), fill=c)
            x += text_width(t, 8) + 8

    if width >= 192:
        tw = text_width(hm + ss, 16) + (4 + text_width(ap, 8) if ap else 0)
        x = (width - tw) // 2
        candy_text(img, (x, 4), hm + ss, 16, phase)
        if ap:
            d.text((x + text_width(hm + ss, 16) + 4, 4), ap, font=font(8), fill=GOLD)
        line([(date, GREEN), (togo, PAL["R"])])
    elif width >= 96:
        side = max(text_width(ap, 8), text_width(ss, 8))
        x = (width - (text_width(hm, 16) + 2 + side)) // 2
        candy_text(img, (x, 4), hm, 16, phase)
        x += text_width(hm, 16) + 2
        if ap:
            d.text((x, 4), ap, font=font(8), fill=GOLD)
        candy_text(img, (x, 12), ss, 8, phase)
        md = now.strftime("%m/%d")
        line([(md, GREEN), (short, PAL["R"])] if text_width(md + short, 8) + 8 <= width
             else [(md, GREEN)])
    else:
        # 64 columns: the whole time on one line in the small font
        t = hm + ss
        candy_text(img, ((width - text_width(t, 8)) // 2, 6), t, 8, phase)
        parts = ([(ap, GOLD)] if ap else []) + [(now.strftime("%m/%d"), GREEN)]
        total = sum(text_width(p, 8) for p, _ in parts) + 8 * (len(parts) - 1)
        x = max(0, (width - total) // 2)
        for p, c in parts:
            d.text((x, 17), p, font=font(8), fill=c)
            x += text_width(p, 8) + 8
    snow(img, width // 12, 23, phase)
    return img


# ── the advent calendar ────────────────────────────────────────────────────
#: 3x5 digits for the door numbers: the 8px font is too wide for a 9px door.
DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111",
          "3": "111001111001111", "4": "101101111001001", "5": "111100111001111",
          "6": "111100111101111", "7": "111001001001001", "8": "111101111101111",
          "9": "111101111001111"}


def tiny_number(d: ImageDraw.ImageDraw, x: int, y: int, s: str, fill) -> None:
    for ch in s:
        d.point([(x + i % 3, y + i // 3) for i, b in enumerate(DIGITS[ch]) if b == "1"], fill=fill)
        x += 4


def tiny_width(s: str) -> int:
    return len(s) * 4 - 1


#: Behind each door, 1 to 24: no wider than 7, no taller than 9.
ADVENT = [
    STAR,                                                                    # 1 star
    ["..RWR..", ".W...W.", ".R...R.", ".....W.", ".....R.", ".....W.", ".....R.", ".....W.",
     ".....R."],                                                             # 2 candy cane
    ["...Y...", "..YYY..", ".YYYYY.", ".YYYYY.", ".YYYYY.", "YYYYYYY", "YYYYYYY", "...y..."],  # 3 bell
    [".WWWW..", ".RRRR..", ".RRRR..", ".RRRR..", ".RRRR..", ".RRRRR.", "RRRRRRR", "RRRRRR.",
     ".RRR..."],                                                             # 4 stocking
    [".CCC...", "CCCCC..", "CCCCC.C", "CCCCCCC", "CCCCCC.", "CCCCC..", "WWWWW..", "WWWWW.."],  # 5 mitten
    ["...y...", "..YYY..", ".RRRRR.", "RRRRRRR", "RWRWRWR", "RRRRRRR", ".RRRRR.", "..RRR.."],  # 6 bauble
    [".G...G.", "GGG.GGG", "GGGGGGG", ".GGRGG.", "..RRR..", "...R..."],     # 7 holly
    ["..LLL..", ".LkLkL.", "..LLL..", "LLLWLLL", "..LLL..", "..LWL..", ".LL.LL.", ".L...L."],  # 8 gingerbread
    ["...W...", ".W.W.W.", "..WWW..", "WWWWWWW", "..WWW..", ".W.W.W.", "...W..."],  # 9 snowflake
    [".R...R.", "..R.R..", "GGGRGGG", "GGGRGGG", "RRRRRRR", "GGGRGGG", "GGGRGGG", "GGGRGGG"],  # 10 present
    [".....W.", "....RR.", "...RRR.", "..RRRR.", ".RRRRR.", "WWWWWWW", "WWWWWWW"],  # 11 Santa's hat
    ["...Y...", "..YOY..", "...O...", "..RRR..", "..RRR..", "..RRR..", "..RRR..", ".YYYYY."],  # 12 candle
    [".W.W...", "..W.W..", ".......", "WWWWW..", "WBBBWW.", "WBBBW.W", "WBBBWW.", "WWWWW.."],  # 13 cocoa
    ["..LLL..", ".LLbLL.", "LLLLLbL", "LbLLLLL", "LLLLbLL", ".LbLLL.", "..LLL.."],  # 14 cookie
    ["..GGG..", ".GRGGG.", "GG...GG", "GG...RG", "GR...GG", ".GGGRG.", "..RRR..", ".R...R."],  # 15 wreath
    ["..www..", ".wwwww.", "..WWW..", "..WWW..", ".WWWWW.", "WWWWWWW", "WWWWWWW", ".WWWWW."],  # 16 snowman
    [".W...W.", "..W.W..", "YYYYYYY", "RYRYRYR", "RRYRYRR", "RYRYRYR", "YYYYYYY"],  # 17 drum
    ["T.....T", ".T...T.", "..bbb..", "..bbb..", ".bbbbb.", "..bbb..", "..bNb.."],  # 18 reindeer
    ["......Y", ".....G.", "....GG.", "...GGG.", "..GGGG.", ".GGGGG.", "WWWWWWW", "WWWWWWW"],  # 19 elf's hat
    ["LL...LL", "LLLLLLL", ".LkLkL.", ".LLbLL.", "..LLL..", ".LLLLL.", "LLLLLLL", ".LL.LL."],  # 20 teddy
    ["R......", "RR...R.", "RRRRRR.", ".RRRRR.", "Y...Y..", "YYYYYYY"],     # 21 sleigh
    ["..YYY..", "...S...", "WW.W.WW", ".WWWWW.", "..WWW..", ".WWWWW.", "WWWWWWW"],  # 22 angel
    ["...Y...", "..YYY..", "...W...", "...R...", "...W...", "...R...", "...W...", "...R...",
     ".WWWWW."],                                                             # 23 the North Pole
    ["...Y...", "...G...", "..GGG..", ".GGRGG.", "..GGG..", ".GGGYG.", "GGGGGGG", "...B...",
     "...B..."],                                                             # 24 a tree
]
ADVENT_DOOR = ((170, 0, 0), (0, 110, 0))
ADVENT_STEPS = 6          # shut, half open, open, then its picture shows for three steps


def advent_day(days: int) -> int:
    """December's date on the calendar: 1-24 is today's door, 25 every door
    open (Christmas Day), 0 before December (every door shut)."""
    if days <= 0:
        return 25
    return 25 - days if days <= 24 else 0


def scene_advent(days: int, phase: int, width: int) -> Image.Image:
    """An advent calendar: numbered doors in a red and green checkerboard.
    The days gone show their pictures; today's door has a blinking gold frame
    and swings open. 24 doors on a wide card, the 8 or 4 round today's on a
    narrower one."""
    img = Image.new("RGB", (width, H))
    d = ImageDraw.Draw(img)
    day = advent_day(days)
    k = phase % ADVENT_STEPS
    cols = 12 if width >= 192 else (4 if width >= 96 else 2)
    per = 2 * cols
    today = min(max(day, 1), 24)
    first = (today - 1) // per * per + 1
    for j in range(per):
        n = first + j
        x, y = 2 + (j % cols) * 10, 2 + (j // cols) * 15
        col = ADVENT_DOOR[(n + (n - 1) // 12) % 2]
        if day >= 25 or n < day or (n == day and k >= 1):
            d.rectangle([x, y, x, y + 12], fill=tuple(v // 3 for v in col))   # the door, swung back
            pic = sprite(ADVENT[n - 1])
            paste(img, pic, x + 1 + (8 - pic.width) // 2, y + (13 - pic.height) // 2)
            if n == day and k == 1:                                          # half way
                d.rectangle([x, y, x + 3, y + 12], fill=col)
                d.line([(x + 4, y), (x + 4, y + 12)], fill=tuple(v // 2 for v in col))
        else:
            d.rectangle([x, y, x + 8, y + 12], fill=col)
            tiny_number(d, x + (9 - tiny_width(str(n))) // 2, y + 4, str(n), GOLD)
        if n == today and day < 25 and phase % 2 == 0:
            d.rectangle([x - 1, y - 1, x + 9, y + 13], outline=GOLD)
    bottom = "DOOR %d" % day if day else "DOORS DEC 1"
    right = place_words(img, Words(days, "DAYS TO GO", bottom), 2 + cols * 10, (GOLD, WHITE, GREEN))
    for tx in spare(img, right, 23):
        _tree(img, tx, phase)
    snow(img, width // 10, 7, phase)
    return img


# ── the nice list ──────────────────────────────────────────────────────────
PARCHMENT, SCROLL_ROLL = (70, 50, 20), PAL["T"]
TICK = ["......G", ".....GG", "G...GG.", "GG.GG..", ".GGG...", "..G...."]
TICK_GREEN = (0, 230, 0)
#: Who is on the list when nobody has been named in the settings.
NICE_DEFAULT = ("EVERYONE",)


def nice_names(names) -> List[str]:
    out = [str(n).strip().upper() for n in (names or ()) if str(n).strip()]
    return out or list(NICE_DEFAULT)


def nice_steps(count: int) -> int:
    """Steps for a scroll of `count` names (1 or 2): blank, then each name
    written and ticked, then each tick flashing (checking it twice), a hold."""
    return 3 * count + 2


def nice_roll_steps(count: int) -> int:
    """Steps for three or more names rolling up the scroll: blank, each name
    coming in on the bottom line, the last one alone on the top line."""
    return count + 2


def scene_nicelist(days: int, phase: int, width: int, names=()) -> Image.Image:
    """Santa holds up his Nice List. One or two names: written in one at a
    time and ticked, then he checks it twice: each tick flashes again. Three
    or more roll up the scroll a line a second: each comes in on the bottom
    line and is ticked on the top one, so even twelve go round in 14 s, inside
    one pass of the card across the wall (owner, 2026-11-09: taking turns two
    at a time ran longer than a pass). On a 64-wide card there is no room for
    ticks: a ticked name turns green instead."""
    img = Image.new("RGB", (width, H))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 30, width - 1, 31], fill=GROUND)
    names = nice_names(names)
    n = len(names)
    if n > 2:
        k = phase % nice_roll_steps(n)
        lines = [(name, 21 - 8 * (k - j - 1), k - j - 1 == 1, False)
                 for j, name in enumerate(names) if 0 <= k - j - 1 <= 1]
    else:
        k = phase % nice_steps(n)
        lines = [(name, 13 + i * 8, k >= 2 * i + 2, k == 2 * n + 1 + i)
                 for i, name in enumerate(names) if k >= 2 * i + 1]
    santa = width >= 192
    ticks = width >= 96
    head = "NICE LIST" if width >= 96 else "NICE"
    widest = max(text_width(n, 8) for n in names) + (9 if ticks else 0)
    x0 = 15 if santa else 1
    x1 = min(x0 + max(text_width(head, 8), widest) + 12, width - 2)
    if santa:
        _standing_santa(img, 2, "out", reach=STAND_Y + 11)
    d.rectangle([x0 + 2, 2, x1 - 2, 29], fill=PARCHMENT)
    for rx in (x0, x1 - 2):
        d.rectangle([rx, 0, rx + 2, 31], fill=SCROLL_ROLL)
        d.line([(rx + 1, 0), (rx + 1, 31)], fill=PAL["B"])
    t = _draw(img)
    t.text(((x0 + x1 - text_width(head, 8)) // 2 + 1, 4), head, font=font(8), fill=GOLD)
    room = x1 - x0 - 10 - (9 if ticks else 0)
    for name, y, ticked, twice in lines:          # twice: checking it twice, this one flashes
        while len(name) > 1 and text_width(name, 8) > room:
            name = name[:-1]
        colour = WHITE if ticks or not ticked or twice else TICK_GREEN
        t.text((x0 + 6, y), name, font=font(8), fill=colour)
        if ticks and ticked:
            paste(img, sprite(TICK, {"G": WHITE if twice else TICK_GREEN}),
                  x0 + 6 + text_width(name, 8) + 2, y)
    right = x1
    if width >= 96:
        right = place_words(img, Words(days, "DAYS", "TILL CHRISTMAS"), x1, (GOLD, WHITE, GREEN))
    for tx in spare(img, right, 23, count=2):
        _tree(img, tx, phase)
    snow(img, width // 8, 5, phase, floor=29)
    return img


# ── the Santa tracker ──────────────────────────────────────────────────────
#: The world, 128 x 26: longitude 180W to 180E, latitude 72N to 44S, from the
#: Natural Earth 110m land outlines (public domain, naturalearthdata.com).
WORLD = [
    "#.....##################################.....###########..............#######.....##############################################",
    "###..##############################.######...######.....###.........############################################################",
    ".....##########################.....####......###.................#####.######################################################..",
    ".......##.......##################..#######..................###...###.###########################################.....###......",
    "..................##########################.................######################################################.....#.......",
    "...................#######################.##..................####################################################.............",
    "...................####################......................#############..#.###.##############################..#.............",
    "....................##################.......................###...#.#.###########.###########################...##.............",
    ".....................################........................#######........###############################..#####..............",
    ".......................############.........................################################################....................",
    "........................######.....#......................#################################################.....................",
    "..........................####..#...#.....................###################.#######....######.########........................",
    "............................######........................####################.####.......###.....#####...##....................",
    ".................................##..###..................########################.........##......####....##...................",
    "...................................#########...............#######################..........#......#.....#..#...................",
    "....................................##########.....................##############.................###..###......................",
    "...................................###############.................############....................###.#####...###..............",
    "...................................#################................##########.......................###.........####...........",
    "....................................###############.................##########....................................#.#...........",
    ".....................................##############.................###########.##..........................#####.##............",
    ".......................................###########..................#########..###........................###########...........",
    ".......................................##########....................########..##.......................##############..........",
    ".......................................########......................#######............................###############.........",
    "......................................########........................####...............................#############..........",
    "......................................######.....................................................................#####........#.",
    ".....................................#####..........................................................................#........##.",
]
WORLD_N, WORLD_S = 72, -44
#: Where it is midnight on Christmas Eve, and when: (hours after 00:00 UTC on
#: December 24, place, latitude, longitude). Santa flies west with midnight.
ROUTE = ((10, "KIRIBATI", 1.9, 179.0), (12, "NEW ZEALAND", -41, 174), (13, "SOLOMON IS.", -9, 160),
         (14, "AUSTRALIA", -33, 151), (15, "JAPAN", 36, 139), (16, "CHINA", 35, 115),
         (17, "THAILAND", 14, 100), (18, "BANGLADESH", 24, 90), (18.5, "INDIA", 22, 78),
         (19, "PAKISTAN", 30, 70), (20, "DUBAI", 25, 55), (21, "RUSSIA", 55.7, 37.6),
         (22, "EGYPT", 30, 31), (23, "FRANCE", 47, 2), (24, "ENGLAND", 52, -1),
         (25, "THE AZORES", 38, -28), (27, "BRAZIL", -15, -47), (28, "PUERTO RICO", 18, -66),
         (29, "NEW YORK", 40.7, -74), (30, "TEXAS", 31, -97), (31, "COLORADO", 39, -105),
         (32, "CALIFORNIA", 37, -120), (33, "ALASKA", 61, -150), (34, "HAWAII", 20, -157),
         (35, "NORTH POLE", 85, -160))
TAKEOFF_H, HOME_H = ROUTE[0][0], ROUTE[-1][0]
SLEIGH_TINY = ["..W....", "..RR...", ".RRRS..", "YRRRRRY", ".Y...Y."]
#: The same sleigh turned round, for the leg of the loop that goes back east.
SLEIGH_TINY_EAST = [row[::-1] for row in SLEIGH_TINY]
#: Santa moves with midnight, about a pixel every quarter hour on this map, so
#: on his true spot alone he looked parked (the owner, 2026-12-24: "Santa is not
#: moving on map"). He flies this loop over where he is instead, a step a second:
#: west along the top, back east along the bottom (anticlockwise on the card).
TRACKER_LOOP = ((4, 0), (3, -2), (0, -3), (-3, -2), (-4, 0), (-3, 2), (0, 3), (3, 2))
TRACKER_LOOP_HALF = ((2, 0), (1, -1), (0, -1), (-1, -1), (-2, 0), (-1, 1), (0, 1), (1, 1))
#: Where the sleigh's pixels sit round its centre (sx, sy): pasted at
#: (sx - 3, sy - 3), 7 wide and 5 tall; Rudolph's nose 5 px ahead of the centre,
#: in its row, and two sparkles of trail 5 and 7 px behind.
SLEIGH_DX, SLEIGH_DY = 3, 3
NOSE_AHEAD, TRAIL_BEHIND = 5, (5, 7)
OCEAN = (0, 0, 45)
#: For previews and tests, which pass no time: 7:30 PM on Christmas Eve in
#: New York, Santa over England.
TRACKER_DEMO_H = 24.5
#: The longest home_name the tracker shows: as long as the card's own longest
#: line, HE IS HERE NOW!, so the name fits wherever the card's words do (from
#: column 134 on a 256 card, from 2 on a 128). Up to 1.2.0 it was 12, too
#: short for a 14-letter town.
HOME_NAME_MAX = 15


def _west(lon: float) -> float:
    """How far west of the date line, 0-360: the way Santa goes."""
    return (180 - lon) % 360


def tracker_state(h: float) -> Dict:
    """Where Santa is, `h` hours after 00:00 UTC on December 24."""
    if h < TAKEOFF_H:
        return {"mode": "pre", "h": h}
    for a, b in zip(ROUTE, ROUTE[1:]):
        if a[0] <= h < b[0]:
            f = (h - a[0]) / (b[0] - a[0])
            wa, wb = _west(a[3]), _west(b[3])
            if wb < wa:
                wb += 360
            w = wa + (wb - wa) * f
            return {"mode": "fly", "h": h, "place": a[1], "lat": a[2] + (b[2] - a[2]) * f,
                    "lon": 180 - w % 360, "west": w % 360}
    return {"mode": "home", "h": h}


def _countdown(hours: float) -> str:
    """4:30:00, or 15H 00M from ten hours out (so it fits beside the map)."""
    t = max(0, round(hours * 3600))
    if t >= 36000:
        return "%dH %02dM" % (t // 3600, t // 60 % 60)
    return "%d:%02d:%02d" % (t // 3600, t // 60 % 60, t % 60)


def _visited(st: Dict, lon: float) -> bool:
    return st["mode"] == "home" or (st["mode"] == "fly" and _west(lon) < st["west"])


def _land(x: int, y: int, visited: bool, phase: int):
    """Land: dark green till Santa has been, then green with gold lights twinkling."""
    if not visited:
        return (0, 75, 0)
    h = ((x * 92837111) ^ (y * 689287499)) & 0xFFFF
    return GOLD if (h + phase * 7919) % 11 == 0 else (0, 140, 0)


def _faces_west(loop, k: int) -> bool:
    """Whether step k of a loop goes west, to the next step: the way the
    sleigh faces. A step straight up or down keeps west on the top half."""
    d = loop[(k + 1) % len(loop)][0] - loop[k][0]
    return d < 0 if d else loop[k][1] <= 0


def _loop_reach(loop):
    """How far the sleigh, its nose and its trail reach from the loop's centre
    over the whole loop: (left, right, up, down), in pixels."""
    w, h = len(SLEIGH_TINY[0]), len(SLEIGH_TINY)
    left = right = up = down = 0
    for k, (dx, dy) in enumerate(loop):
        ahead = -1 if _faces_west(loop, k) else 1
        xs = [dx - SLEIGH_DX, dx - SLEIGH_DX + w - 1, dx + ahead * NOSE_AHEAD]
        xs += [dx - ahead * t for t in TRAIL_BEHIND]
        left, right = max(left, -min(xs)), max(right, max(xs))
        up, down = max(up, SLEIGH_DY - dy), max(down, dy - SLEIGH_DY + h - 1)
    return left, right, up, down


def _world_map(img: Image.Image, x0: int, y0: int, st: Dict, phase: int, home, half: bool,
               step: Optional[int] = None, right: Optional[int] = None) -> None:
    """The map at x0, y0: 128 x 26, or 64 x 13 if `half`; home a blinking white
    dot; Santa's sleigh with Rudolph's nose lit ahead of it.

    Santa moves with midnight, about a pixel every quarter hour on this map, so
    drawn on his true spot alone he looked parked. He flies a loop over where
    he is instead (TRACKER_LOOP, or TRACKER_LOOP_HALF on the small map), one
    step per `step` -- a second on the wall; `phase` when None -- facing the way
    he goes, west along the top and turned round east along the bottom, two
    sparkles behind him. The loop's centre is his true spot, moved in only as
    far as keeps the whole loop on the card and no further right than column
    `right` (the last column he may touch; the card's edge when None). The lit
    land follows his true spot."""
    mw, mh = (64, 13) if half else (128, 26)
    px = img.load()
    for y in range(mh):
        for x in range(mw):
            if half:
                land = sum(WORLD[2 * y + j][2 * x + i] == "#" for j in (0, 1) for i in (0, 1)) >= 2
            else:
                land = WORLD[y][x] == "#"
            if 0 <= x0 + x < img.width:
                lon = -180 + (x + 0.5) * 360 / mw
                px[x0 + x, y0 + y] = _land(x, y, _visited(st, lon), phase) if land else OCEAN

    def at(lat, lon):
        lat = max(WORLD_S + 3, min(WORLD_N - 2, lat))
        return (x0 + int((lon + 180) * mw / 360),
                y0 + int((WORLD_N - lat) * mh / (WORLD_N - WORLD_S)))
    d = ImageDraw.Draw(img)
    if home.get("lat") is not None and home.get("lon") is not None and phase % 2 == 0:
        hx, hy = at(float(home["lat"]), float(home["lon"]))
        d.rectangle([hx, hy, hx + 1, hy + 1], fill=WHITE)
    cx, cy = at(st["lat"], st["lon"]) if st["mode"] == "fly" else (x0 + mw // 2, y0 + 1)
    loop = TRACKER_LOOP_HALF if half else TRACKER_LOOP
    reach_l, reach_r, reach_u, reach_d = _loop_reach(loop)
    last = img.width - 1 if right is None else min(right, img.width - 1)
    cx = max(reach_l, min(last - reach_r, cx))
    cy = max(reach_u, min(img.height - 1 - reach_d, cy))
    k = (phase if step is None else step) % len(loop)
    sx, sy = cx + loop[k][0], cy + loop[k][1]
    ahead = -1 if _faces_west(loop, k) else 1
    near, far = (GOLD, WHITE) if k % 2 == 0 else (WHITE, GOLD)
    for dist, colour in zip(TRAIL_BEHIND, (near, far)):
        d.point([(sx - ahead * dist, sy)], fill=colour)
    paste(img, sprite(SLEIGH_TINY if ahead < 0 else SLEIGH_TINY_EAST), sx - SLEIGH_DX, sy - SLEIGH_DY)
    d.point([(sx + ahead * NOSE_AHEAD, sy)], fill=RUDOLPH)


def tracker_words(days: int, now=None, home=None):
    """Where Santa is and the card's three lines, each [(text, colour), ...].
    `now` is the wall's local time (aware); None gives the demo moment."""
    from datetime import datetime, timezone
    home = home or {}
    name = str(home.get("name") or "").strip().upper()
    eve_days = max(0, days - 1)
    if now is None:
        h, home_h = TRACKER_DEMO_H, 29.0
    else:
        if now.tzinfo is None:
            now = now.astimezone()
        eve = datetime(now.year, 12, 24, tzinfo=timezone.utc)
        h = (now - eve).total_seconds() / 3600
        home_h = (datetime(now.year, 12, 25, tzinfo=now.tzinfo) - eve).total_seconds() / 3600
        if days > 1 or (h >= HOME_H and days > 0):   # not Christmas Eve or Day: take-off ahead
            h = min(h, TAKEOFF_H - 24)
    st = tracker_state(h)
    if st["mode"] == "pre":
        left = TAKEOFF_H - h
        when = _countdown(left) if left < 24 else ("1 DAY" if eve_days == 1 else "%d DAYS" % eve_days)
        lines = ([("TAKE-OFF IN", WHITE)], [(when, GOLD)], [("FROM N. POLE", GREEN)])
    elif st["mode"] == "home":
        lines = ([("SANTA IS HOME", WHITE)], [("MERRY", GOLD)], [("CHRISTMAS!", GREEN)])
    else:
        place = name if name and home_h <= h < home_h + 1 else st["place"]
        left = home_h - h
        third = ([("HERE IN ", WHITE), (_countdown(left), GREEN)] if left > 0
                 else [("HE IS HERE NOW!", GREEN)] if left > -1 else [("HE CAME HERE!", GREEN)])
        lines = ([("SANTA IS OVER", WHITE)], [(place, GOLD)], third)
    return st, lines


def scene_tracker(days: int, phase: int, width: int, now=None, hour24: bool = False,
                  home=None, step=None) -> Image.Image:
    """Santa's journey on Christmas Eve, worked out from the clock alone (no
    feed to go dead on the night): he flies west with midnight, from Kiribati
    at 10:00 UTC on the 24th round the world and home by 11:00 UTC on the 25th.
    The places he has been light up with gold, home blinks white, and it says
    where he is and how long till he's here. Before then: the days to take-off.
    The map and the words side by side on a wide card; the words alone at 128
    columns; the map alone at 64. `home` is {"name", "lat", "lon"}, all optional:
    the name stands in for the place in the hour it is midnight at home.
    On the map Santa flies a little loop over where he is, one step per `step`.
    In Vegas the plugin passes its phase, so he takes one step each time the
    ticker redraws him, at any vegas_animation_hz. Without `step` he steps by
    the clock, a step a second at any frame rate, on the same half second as
    the countdown's digits; with no `now` either, a step per `phase`, which
    keeps previews and tests the same every run."""
    img = Image.new("RGB", (width, H))
    home = home or {}
    st, lines = tracker_words(days, now, home)
    t = _draw(img)
    if step is None:
        step = phase if now is None else round(now.timestamp())

    def say(x, y, parts):
        for s, c in parts:
            t.text((x, y), s, font=font(8), fill=c)
            x += text_width(s, 8)
    if width >= 192:
        words_x = 134
        # One dark column between Santa's loop and the words: a sparkle against
        # the first letter reads as part of it on the panel.
        _world_map(img, 2, 3, st, phase, home, half=False, step=step, right=words_x - 2)
        for y, ln in zip((3, 13, 23), lines):
            say(words_x, y, ln)
    elif width >= 96:
        for y, ln in zip((3, 13, 23), lines):
            say(2, y, ln)
    else:
        _world_map(img, (width - 64) // 2, 9, st, phase, home, half=True, step=step)
    stars(img, width // 10, 3, phase)
    return img


# The order they take turns in. No two elf cards come back to back, including
# round the wrap from chimney to sleigh (the owner, 2026-11-08).
SCENES: Dict[str, Callable[[int, int, int], Image.Image]] = {
    "sleigh": scene_sleigh,
    "elves": scene_elves,
    "snowman": scene_snowman,
    "loading": scene_loading,
    "presents": scene_presents,
    "advent": scene_advent,
    "gingerbread": scene_gingerbread,
    "clock": scene_clock,
    "workshop": scene_workshop,
    "nicelist": scene_nicelist,
    "lights": scene_lights,
    "tree": scene_tree,
    "tracker": scene_tracker,
    "chimney": scene_chimney,
}
#: Scenes too alike to show one after the other.
ELF_SCENES = frozenset({"elves", "loading", "workshop", "tree"})


#: Each scene's sky, carried into the spare rows of a taller panel.
SKY = {"sleigh": "stars", "elves": "snow", "snowman": "snow", "presents": "stars",
       "gingerbread": "stars", "workshop": "stars", "lights": "stars", "chimney": "snow",
       "loading": "snow", "tree": "snow", "clock": "snow", "advent": "snow",
       "nicelist": "snow", "tracker": "stars"}
#: Scenes standing on snowy ground, which carries on below the card on a taller panel.
GROUNDED = frozenset({"snowman", "loading", "tree", "nicelist"})


def _band_sky(img: Image.Image, top: int, rows: int, kind: str, phase: int, dot: int,
              seed: int) -> None:
    """Snow or stars in rows top..top+rows-1 of a taller panel, in `dot`-sized
    squares to match a scaled card. Snow falls with the phase, stars twinkle,
    at about the density the card itself has."""
    if rows <= 0:
        return
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    cols, cells = max(1, img.width // dot), max(1, rows // dot)
    count = max(1, cols * cells // (40 if kind == "snow" else 60))
    for i in range(count):
        cx, cy = rnd.randrange(cols), rnd.randrange(cells)
        if kind == "snow":
            cy = (cy + phase) % cells
            colour = (220, 230, 255)
        else:
            v = (60, 120, 200)[(i + phase) % 3]
            colour = (v, v, v)
        x, y = cx * dot, top + cy * dot
        d.rectangle([x, y, x + dot - 1, y + dot - 1], fill=colour)


#: Scenes that show the time: render() passes them `now` and `hour24`.
TIMED = frozenset({"clock", "tracker"})
#: Scenes that take the names from the settings: render() passes `names`.
NAMED = frozenset({"nicelist"})
#: Scenes that mark home: render() passes `home` ({"name", "lat", "lon"}).
HOMED = frozenset({"tracker"})
#: Scenes that take an animation step of their own: render() passes `step`
#: (the plugin's Vegas phase; None elsewhere, and the scene keeps time itself).
STEPPED = frozenset({"tracker"})


def render(name: str, days: int, phase: int, width: int, height: int = H,
           now=None, hour24: bool = False, names=(), home=None, step=None) -> Image.Image:
    """One frame of a scene, width x height. Taller panels get it scaled up whole,
    but never so far that fewer than 64 columns are left to draw in (a 64x64 panel
    shows the 64-wide card, centred, rather than a cramped 32-wide one doubled).
    Any rows left above and below the card get the scene's sky -- snow or stars --
    so the panel is not a picture in a black frame (the owner, 2026-11-08: "it
    doesn't look like it's at the top and bottom")."""
    scale = max(1, min(height // H, width // 64))
    w = max(1, width // scale)
    kw: Dict = {}
    if name in TIMED:
        kw.update(now=now, hour24=hour24)
    if name in NAMED:
        kw["names"] = names
    if name in HOMED:
        kw["home"] = home
    if name in STEPPED:
        kw["step"] = step
    img = SCENES[name](days, phase, w, **kw)
    if scale > 1:
        img = img.resize((img.width * scale, H * scale), Image.NEAREST)
    if img.size != (width, height):
        canvas = Image.new("RGB", (width, height))
        top = max(0, (height - img.height) // 2)
        canvas.paste(img, (0, top))
        kind = SKY.get(name, "stars")
        _band_sky(canvas, 0, top, kind, phase, scale, seed=11)
        below = top + img.height
        if name in GROUNDED and below < height:
            # the ground carries on down to the bottom of the panel
            ImageDraw.Draw(canvas).rectangle([0, below, width - 1, height - 1], fill=GROUND)
        else:
            _band_sky(canvas, below, height - below, kind, phase, scale, seed=12)
        img = canvas
    return img
