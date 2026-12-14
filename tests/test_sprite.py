import itertools
import unittest

from clawd_fm import sprite
from clawd_fm.sprite import CLAY, IVORY, Paint

GREEN = (0x1E, 0xD7, 0x60)
PALETTE = {"B": CLAY, "i": IVORY, "a": GREEN}


def glyphs(rows):
    return ["".join(g for g, _, _ in line) for line in sprite.cells(rows, PALETTE)]


class EveryVariantFitsTwoColours(unittest.TestCase):
    def test_no_cell_needs_a_third_colour(self):
        for text_rows, step, lifted, idle in itertools.product((3, 2), (False, True), (False, True), (False, True)):
            rows = sprite.pixel_rows(text_rows, step=step, lifted=lifted, idle=idle)
            with self.subTest(text_rows=text_rows, step=step, lifted=lifted, idle=idle):
                self.assertEqual(len(rows), text_rows * 2)
                self.assertTrue(all(len(r) == 16 for r in rows))
                sprite.cells(rows, PALETTE)  # raises ValueError on a three-colour cell

    def test_a_three_colour_cell_is_refused(self):
        with self.assertRaises(ValueError):
            sprite.cells([".a", "Bi"], PALETTE)


class Glyphs(unittest.TestCase):
    def test_quadrant_table(self):
        one = {"X": CLAY}
        self.assertEqual(glyphs_for(["X.", ".."], one), "▘")   # upper left
        self.assertEqual(glyphs_for([".X", ".."], one), "▝")   # upper right
        self.assertEqual(glyphs_for(["..", "X."], one), "▖")   # lower left
        self.assertEqual(glyphs_for(["..", ".X"], one), "▗")   # lower right
        self.assertEqual(glyphs_for(["XX", ".."], one), "▀")
        self.assertEqual(glyphs_for(["..", "XX"], one), "▄")
        self.assertEqual(glyphs_for(["XX", "XX"], one), "█")
        self.assertEqual(glyphs_for([".X", "XX"], one), "▟")
        self.assertEqual(glyphs_for(["X.", "XX"], one), "▙")

    def test_the_beast(self):
        self.assertEqual(glyphs(sprite.pixel_rows(3)), [
            "▄▀▀▀▀▀▀▄",   # cups below, band above the head
            "▀█▟██▙█▀",   # cups, eyes as quarter-cell holes
            " ▜▜▀▀▛▛ ",              # four legs
        ])

    def test_band_and_head_never_move(self):
        still, stepping = sprite.pixel_rows(3), sprite.pixel_rows(3, step=True)
        self.assertEqual(still[:5], stepping[:5])
        self.assertNotEqual(still[5], stepping[5])
        self.assertEqual(sprite.pixel_rows(2), sprite.pixel_rows(2, step=True))  # two rows: static

    def test_idle_has_no_headphones(self):
        self.assertFalse(any(ch in "ia" for row in sprite.pixel_rows(3, idle=True) for ch in row))

    def test_two_rows_is_the_top_of_three(self):
        self.assertEqual(sprite.pixel_rows(2), sprite.pixel_rows(3)[:4])

    def test_lifted_cup_is_one_pixel_row_higher(self):
        rows = sprite.pixel_rows(3, lifted=True)
        self.assertEqual(rows[0][:2], "aa")
        self.assertEqual(rows[2][:2], "..")
        self.assertEqual(rows[0][2:14], "i" * 12)  # the band itself has not moved


class Drawing(unittest.TestCase):
    def test_rows_are_eight_columns_and_start_with_a_non_space(self):
        for mode in ("truecolor", "256", "none"):
            lines = sprite.draw(sprite.pixel_rows(3), PALETTE, Paint(mode))
            self.assertEqual(len(lines), 3)
            for line in lines:
                plain = strip(line)
                self.assertEqual(len(plain), 8)
                self.assertFalse(plain[0].isspace(), "a leading space could be trimmed by the host")

    def test_colour_codes(self):
        self.assertEqual(Paint("truecolor").fg(CLAY), "\x1b[38;2;217;119;87m")
        self.assertTrue(Paint("256").bg(CLAY).startswith("\x1b[48;5;"))
        self.assertEqual(Paint("none").fg(CLAY), "")

    def test_small_head_has_no_band_and_short_cups(self):
        head, cols = sprite.small_head(GREEN, Paint("truecolor"))
        self.assertEqual(cols, 5)
        self.assertEqual(strip(head), "◖▪ ▪◗")
        idle, idle_cols = sprite.small_head(GREEN, Paint("truecolor"), idle=True)
        self.assertEqual((strip(idle), idle_cols), ("▪ ▪", 3))


def glyphs_for(rows, palette):
    return "".join(g for g, _, _ in sprite.cells(rows, palette)[0])


def strip(text):
    import re
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


if __name__ == "__main__":
    unittest.main()
