"""The beast, as pixels, and the quarter-block characters that draw it.

One terminal character holds 2x2 pixels and at most two colours (foreground
and background), so every sprite here is designed so that no 2x2 cell needs a
third. `cells()` raises if one does; the tests walk every variant.
"""
from __future__ import annotations

CLAY = (0xD9, 0x77, 0x57)
IVORY = (0xF0, 0xEE, 0xE6)
DARK = (0x14, 0x14, 0x13)

# i = headband, a = ear cup (source colour), B = body, . = terminal background
BEAST = (
    "..iiiiiiiiiiii..",
    "aaBBBBBBBBBBBBaa",
    "aaBB.BBBBBB.BBaa",
    "BBBBBBBBBBBBBBBB",
    "..BBBBBBBBBBBB..",
    "...B.B....B.B...",
)
STEP_FEET = "..B.B......B.B.."  # the only thing that moves: never the band or head
LIFTED_TOP = (                  # heads-up: the left cup sits one pixel row higher
    "aaiiiiiiiiiiii..",
    "aaBBBBBBBBBBBBaa",
    "..BB.BBBBBB.BBaa",
)

# index = UL*1 + UR*2 + LL*4 + LR*8
QUADRANTS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
BLANK = "⠀"  # braille blank: one column wide, and not whitespace, so it survives trimming

RESET = "\x1b[0m"


def pixel_rows(text_rows: int = 3, step: bool = False, lifted: bool = False, idle: bool = False):
    """Pixel rows for the 3-row beast or the 2-row head-and-arms crop."""
    rows = list(BEAST)
    if lifted and not idle:
        rows[0:3] = LIFTED_TOP
    if step and text_rows == 3:
        rows[5] = STEP_FEET
    if idle:
        rows = [r.replace("i", ".").replace("a", ".") for r in rows]
    return rows[: text_rows * 2]


def cells(rows, palette):
    """Turn pixel rows into text rows of (glyph, fg, bg). fg/bg are RGB or None."""
    if len(rows) % 2:
        raise ValueError("pixel rows must come in pairs")
    out = []
    for y in range(0, len(rows), 2):
        top, bottom = rows[y], rows[y + 1]
        line = []
        for x in range(0, len(top), 2):
            px = [palette.get(ch) for ch in (top[x], top[x + 1], bottom[x], bottom[x + 1])]
            colours = []
            for c in px:
                if c is not None and c not in colours:
                    colours.append(c)
            has_gap = any(c is None for c in px)
            if len(colours) + (1 if has_gap else 0) > 2:
                raise ValueError("cell at column %d, row %d needs more than two colours" % (x // 2, y // 2))
            if not colours:
                line.append((" ", None, None))
                continue
            fg = colours[0]
            bg = colours[1] if len(colours) == 2 else None
            mask = sum(bit for bit, c in zip((1, 2, 4, 8), px) if c == fg)
            line.append((QUADRANTS[mask], fg, bg))
        out.append(line)
    return out


def rgb_to_256(rgb) -> int:
    r, g, b = rgb
    if abs(r - g) < 10 and abs(g - b) < 10:
        if r < 8:
            return 16
        if r > 248:
            return 231
        return 232 + round((r - 8) / 247 * 24)
    def q(v):
        return 0 if v < 48 else 1 if v < 115 else (v - 35) // 40
    return 16 + 36 * q(r) + 6 * q(g) + q(b)


class Paint:
    """ANSI escape codes for one colour mode: truecolor, 256 or none."""

    def __init__(self, mode: str = "truecolor"):
        self.mode = mode

    def _colour(self, base: int, rgb) -> str:
        if self.mode == "none" or rgb is None:
            return ""
        if self.mode == "256":
            return "\x1b[%d;5;%dm" % (base, rgb_to_256(rgb))
        return "\x1b[%d;2;%d;%d;%dm" % (base, rgb[0], rgb[1], rgb[2])

    def fg(self, rgb) -> str:
        return self._colour(38, rgb)

    def bg(self, rgb) -> str:
        return self._colour(48, rgb)

    @property
    def dim(self) -> str:
        return "" if self.mode == "none" else "\x1b[2m"

    @property
    def bold(self) -> str:
        return "" if self.mode == "none" else "\x1b[1m"

    @property
    def reset(self) -> str:
        return "" if self.mode == "none" else RESET


def draw(rows, palette, paint: Paint):
    """Pixel rows -> one ANSI string per text row, each exactly len(rows[0])/2 columns."""
    lines = []
    for line in cells(rows, palette):
        parts = []
        leading = True
        for glyph, fg, bg in line:
            if fg is None:
                parts.append(BLANK if leading else " ")
                continue
            leading = False
            parts.append(paint.fg(fg) + paint.bg(bg) + glyph + paint.reset)
        lines.append("".join(parts))
    return lines


def small_head(cup, paint: Paint, eye: str = "▪", idle: bool = False, lifted: bool = False):
    """The one-row beast: a three-column head with a round cup on each side.

    No headband: band, face and eye in one cell would need three colours.
    Returns (ansi_string, width_in_columns).
    """
    face = (
        paint.bg(CLAY) + paint.fg(DARK) + eye + " " + eye + paint.reset
        if paint.mode != "none" else "[" + eye + " " + eye + "]"
    )
    face_width = 3 if paint.mode != "none" else 5
    if idle:
        return face, face_width
    left = paint.fg(cup) + "◖" + paint.reset + (" " if lifted else "")
    right = paint.fg(cup) + "◗" + paint.reset
    return left + face + right, face_width + 2 + (1 if lifted else 0)
