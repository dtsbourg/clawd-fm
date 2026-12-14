import os
import tempfile
import unittest

from clawd_fm import render, state
from clawd_fm.players import fake
from clawd_fm.sprite import Paint

INFO = "Opus · api · main · 38% context"
PLAIN = Paint("none")


def cfg(**over):
    c = dict(state.DEFAULTS)
    c.update(over)
    return c


def plain(lines):
    return [render.ANSI_RE.sub("", line) for line in lines]


class Layouts(unittest.TestCase):
    def test_three_rows(self):
        lines = plain(render.render(cfg(), fake.snapshot(0), info=INFO, columns=120, paint=PLAIN))
        self.assertEqual(len(lines), 3)
        self.assertIn("♪ Slow Build · Harbor Lights", lines[0])
        self.assertIn("1:42 " + "━" * 10 + "─" * 14 + " 4:12", lines[1])
        self.assertIn("vol " + "█" * 8 + "░" * 2 + " 80%", lines[1])
        self.assertTrue(lines[1].endswith("Spotify"))
        self.assertTrue(lines[2].endswith(INFO))

    def test_two_rows_use_the_short_bar(self):
        lines = plain(render.render(cfg(rows=2), fake.snapshot(0), info=INFO, columns=120, paint=PLAIN))
        self.assertEqual(len(lines), 2)
        self.assertIn("1:42 " + "━" * 5 + "─" * 7 + " 4:12", lines[1])
        self.assertIn("vol 80%", lines[1])

    def test_one_row(self):
        lines = plain(render.render(cfg(rows=1), fake.snapshot(0), info=INFO, columns=120, paint=PLAIN))
        self.assertEqual(len(lines), 1)
        self.assertIn("Slow Build · Harbor Lights", lines[0])
        self.assertIn("1:42 / 4:12", lines[0])
        self.assertNotIn("━", lines[0])  # no bar on one row

    def test_shared_row_puts_existing_content_first(self):
        lines = plain(render.render(cfg(shared=True), fake.snapshot(0), info=INFO, columns=120, paint=PLAIN))
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith(INFO + " │ "))
        self.assertIn("Slow Build", lines[0])

    def test_idle_keeps_the_row_count_and_drops_the_headphones(self):
        for rows in (3, 2):
            lines = render.render(cfg(rows=rows), {"state": "closed"}, info=INFO, columns=120, paint=Paint("truecolor"))
            self.assertEqual(len(lines), rows)
            self.assertNotIn("240;238;230", "".join(lines))  # no ivory band
            self.assertTrue(plain(lines)[-1].endswith(INFO))

    def test_error_message_is_shown_when_there_is_nothing_else(self):
        lines = plain(render.render(cfg(), {"state": "error", "message": "Spotify said no."}, columns=120, paint=PLAIN))
        self.assertIn("Spotify said no.", lines[-1])

    def test_error_message_is_not_hidden_by_the_info_row(self):
        now = {"state": "error", "message": "Spotify said no."}
        for over in ({}, {"rows": 2}, {"rows": 1}):
            lines = plain(render.render(cfg(**over), now, info=INFO, columns=120, paint=PLAIN))
            self.assertIn("Spotify said no.", "\n".join(lines), over)


class Toggles(unittest.TestCase):
    def test_each_part_can_be_hidden(self):
        now = fake.snapshot(0)
        text = lambda **o: "\n".join(plain(render.render(cfg(**o), now, info=INFO, columns=120, paint=PLAIN)))
        self.assertNotIn("Slow Build", text(track=False))
        self.assertNotIn("4:12", text(time=False))
        self.assertNotIn("vol", text(volume=False))

    def test_hide_all_leaves_the_bars(self):
        for rows in (3, 2, 1):
            lines = plain(render.render(cfg(rows=rows, track=False, time=False, volume=False), fake.snapshot(0),
                                        columns=120, paint=PLAIN))
            joined = "\n".join(lines)
            self.assertIn(render.EQ[0], joined)
            self.assertNotIn("Slow Build", joined)
            self.assertNotIn("vol", joined)

    def test_paused_flattens_the_bars_and_says_so(self):
        lines = plain(render.render(cfg(), fake.snapshot(0, "paused"), columns=120, sec=1, paint=PLAIN))
        self.assertIn(render.EQ_FLAT, lines[1])
        self.assertIn("paused", lines[1])


class Width(unittest.TestCase):
    LONG = dict(fake.snapshot(0), title="An Extremely Long Track Title That Goes On And On (Extended Remix)",
                artist="A Collective With A Very Long Name Indeed")
    CJK = dict(fake.snapshot(0), title="夏の終わりのハーモニー 長いタイトル", artist="サンプル")

    def test_no_line_comes_within_four_columns_of_the_edge(self):
        for now in (fake.snapshot(0), self.LONG, self.CJK, fake.snapshot(2, "paused")):
            for columns in (40, 50, 64, 80, 100, 140, 200):
                for over in ({}, {"rows": 2}, {"rows": 1}, {"shared": True}):
                    lines = render.render(cfg(**over), now, info=INFO * 3, columns=columns, sec=1, paint=Paint("truecolor"))
                    for line in lines:
                        with self.subTest(columns=columns, over=over, line=render.ANSI_RE.sub("", line)):
                            self.assertLessEqual(render.width(line), max(20, columns - 4))

    def test_long_titles_end_in_an_ellipsis(self):
        lines = plain(render.render(cfg(), self.LONG, columns=60, paint=PLAIN))
        self.assertIn("…", lines[0])

    def test_wide_characters_count_double(self):
        self.assertEqual(render.width("夏の"), 4)
        self.assertEqual(render.width("\x1b[1mab\x1b[0m"), 2)
        self.assertEqual(render.width(render.clip("夏の終わり", 6)), 5)

    def test_narrow_terminals_drop_detail_before_cutting(self):
        lines = plain(render.render(cfg(), fake.snapshot(0), columns=50, paint=PLAIN))
        self.assertIn("1:42", lines[1])
        self.assertNotIn("━" * 10 + "─" * 14, lines[1])


class Info(unittest.TestCase):
    def test_default_info_from_session_json(self):
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "api")
            os.makedirs(os.path.join(repo, ".git"))
            with open(os.path.join(repo, ".git", "HEAD"), "w") as f:
                f.write("ref: refs/heads/main\n")
            session = {"model": {"display_name": "Opus"}, "workspace": {"current_dir": repo},
                       "context_window": {"used_percentage": 37.6}}
            self.assertEqual(render.default_info(session), INFO)

    def test_missing_fields_are_skipped(self):
        self.assertEqual(render.default_info({}), "")
        self.assertEqual(render.default_info({"model": {"display_name": "Opus"}, "context_window": {"used_percentage": None}}), "Opus")

    def test_wrapped_command_gets_the_json_and_keeps_its_first_line(self):
        self.assertEqual(render.wrapped_info("cat; echo; echo second", '{"a":1}'), '{"a":1}')
        self.assertEqual(render.wrapped_info("exit 3", ""), "")

    def test_colour_mode(self):
        self.assertEqual(render.colour_mode(cfg(), {"COLORTERM": "truecolor"}), "truecolor")
        self.assertEqual(render.colour_mode(cfg(), {}), "256")
        self.assertEqual(render.colour_mode(cfg(), {"NO_COLOR": "1", "COLORTERM": "truecolor"}), "none")
        self.assertEqual(render.colour_mode(cfg(color="256"), {"COLORTERM": "truecolor"}), "256")


if __name__ == "__main__":
    unittest.main()
