"""The band above the prompt: the status line's picture, as data for the mod."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from clawd_fm import band, render, state
from clawd_fm.players import fake
from clawd_fm.sprite import Paint

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin", "clawd-fm")
IDLE = {"state": "closed", "source": "spotify"}


def cfg(**over):
    c = dict(state.DEFAULTS)
    c.update(over)
    return c


def words(row):
    return "".join(r["t"] for r in row["text"])


class Runs(unittest.TestCase):
    def test_ansi_becomes_styled_runs(self):
        p = Paint("truecolor")
        line = p.fg((30, 215, 96)) + "ab" + p.reset + p.bold + "c" + p.reset + "d" + p.dim + "e" + p.reset
        self.assertEqual(band.runs(line), [{"fg": "#1ED760", "t": "ab"}, {"bold": True, "t": "c"},
                                           {"t": "d"}, {"dim": True, "t": "e"}])
        both = p.fg((240, 238, 230)) + p.bg((217, 119, 87)) + "▀" + p.reset
        self.assertEqual(band.runs(both), [{"fg": "#F0EEE6", "bg": "#D97757", "t": "▀"}])

    def test_split_cuts_on_columns_and_drops_the_gap(self):
        art, text = band.split([{"fg": "#D97757", "t": "12345678"}, {"t": "  "}, {"bold": True, "t": "Title"}], 8)
        self.assertEqual(art, [{"fg": "#D97757", "t": "12345678"}])
        self.assertEqual(text, [{"bold": True, "t": "Title"}])
        art, text = band.split([{"t": "12345678  words"}], 8)
        self.assertEqual((art, text), ([{"t": "12345678"}], [{"t": "words"}]))


class Picture(unittest.TestCase):
    def test_same_words_as_the_status_line(self):
        now = fake.snapshot(0)
        data = band.data(cfg(), now, columns=110)
        lines = [render.ANSI_RE.sub("", l) for l in render.render(cfg(), now, columns=110, paint=Paint("none"))]
        self.assertEqual(len(data["rows"]), 3)
        self.assertEqual(words(data["rows"][0]), lines[0][10:])
        self.assertEqual(words(data["rows"][1]), lines[1][10:])
        self.assertEqual(data["rows"][2]["text"], [])
        self.assertEqual("".join(r["t"] for r in data["rows"][1]["art"]), "▀█▟██▙█▀")
        self.assertTrue(data["active"] and data["playing"])
        self.assertEqual(data["alt"], "Slow Build · Harbor Lights · 1:42 of 4:12 · Spotify · volume 80")

    def test_toggles_and_rows_follow_the_config(self):
        hidden = band.data(cfg(time=False, track=False), fake.snapshot(0))
        self.assertEqual(hidden["show"], {"track": False, "time": False, "volume": True})
        self.assertNotIn("4:12", "".join(words(r) for r in hidden["rows"]))
        self.assertNotIn("Slow Build", "".join(words(r) for r in hidden["rows"]))
        for rows in (1, 2, 3):
            self.assertEqual((len(band.data(cfg(rows=rows), fake.snapshot(0))["rows"]), band.data(cfg(rows=rows), fake.snapshot(0))["size"]), (rows, rows))
        shared = band.data(cfg(shared=True, rows=1), fake.snapshot(0))
        self.assertNotIn("│", "".join(words(r) for r in shared["rows"]))  # nothing to share a band with

    def test_pixels_and_palette(self):
        data = band.data(cfg(), fake.snapshot(1))
        self.assertEqual(data["pixels"], ["..iiiiiiiiiiii..", "aaBBBBBBBBBBBBaa", "aaBBeBBBBBBeBBaa",
                                          "BBBBBBBBBBBBBBBB", "..BBBBBBBBBBBB..", "...B.B....B.B..."])
        self.assertEqual(data["palette"], {"B": "#D97757", "i": "#F0EEE6", "a": "#FF0033", "e": "#141413"})
        self.assertEqual(len(band.data(cfg(rows=2), fake.snapshot(0))["pixels"]), 4)
        self.assertEqual(len(band.data(cfg(rows=1), fake.snapshot(0))["pixels"]), 4)  # head and arms, drawn smaller

    def test_only_the_feet_move(self):
        still = band.data(cfg(), fake.snapshot(0), sec=0)["pixels"]
        step = band.data(cfg(), fake.snapshot(0), sec=1)["pixels"]
        self.assertEqual(still[:5], step[:5])      # the band, the cups and the head never move
        self.assertNotEqual(still[5], step[5])
        paused = [band.data(cfg(), fake.snapshot(0, "paused"), sec=s)["pixels"] for s in (0, 1)]
        self.assertEqual(paused[0], paused[1])

    def test_ducked_lifts_one_cup(self):
        data = band.data(cfg(), fake.snapshot(0), ducked=True)
        self.assertTrue(data["ducked"])
        self.assertEqual(data["pixels"][0], "aaiiiiiiiiiiii..")
        self.assertEqual(data["pixels"][2], "..BBeBBBBBBeBBaa")

    def test_idle_and_error(self):
        idle = band.data(cfg(), IDLE)
        self.assertFalse(idle["active"])
        self.assertFalse(any(ch in "ia" for row in idle["pixels"] for ch in row))
        self.assertEqual(words(idle["rows"][-1]), "nothing playing")
        error = band.data(cfg(), {"state": "error", "message": "Spotify said no."})
        self.assertEqual(error["alt"], "Spotify said no.")
        self.assertIn("Spotify said no.", words(error["rows"][-1]))

    def test_minimised_is_the_small_head_and_the_track(self):
        mini = band.data(cfg(mini=True), fake.snapshot(0))
        self.assertTrue(mini["mini"])
        self.assertEqual((len(mini["rows"]), mini["size"]), (1, 1))
        self.assertIn("Slow Build", words(mini["rows"][0]))
        self.assertNotIn("4:12", words(mini["rows"][0]))
        self.assertNotIn("vol", words(mini["rows"][0]))
        self.assertEqual(mini["show"], {"track": True, "time": True, "volume": True})  # what expanding brings back
        full = band.data(cfg(rows=1), fake.snapshot(0))
        self.assertEqual(mini["pixels"], full["pixels"])   # the same head as the one-row band: nothing new drawn
        self.assertEqual(mini["pixels"][0], "..iiiiiiiiiiii..")
        self.assertFalse(band.data(cfg(), fake.snapshot(0))["mini"])

    def test_switched_off_is_an_empty_picture(self):
        self.assertEqual(band.data(cfg(band=False), fake.snapshot(0))["rows"], [])


class Command(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, CLAWD_FM_HOME=self._tmp.name, CLAWD_FM_FAKE="1")

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, BIN] + list(args), capture_output=True, text=True, env=self.env, timeout=20)

    def test_band_prints_one_json_object(self):
        proc = self.run_cli("band", "--columns", "90")
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(len(proc.stdout.splitlines()), 1)
        self.assertIn("Slow Build", words(data["rows"][0]))
        for row in data["rows"]:
            self.assertLessEqual(render.width("".join(r["t"] for r in row["art"] + row["text"])), 90)

    def test_band_follows_hide_and_off(self):
        self.run_cli("hide", "time")
        self.assertFalse(json.loads(self.run_cli("band").stdout)["show"]["time"])
        self.assertEqual(self.run_cli("band", "off").stdout.strip(), "Band above the prompt: off")
        self.assertEqual(json.loads(self.run_cli("band").stdout)["rows"], [])
        self.run_cli("band", "on")
        self.assertEqual(len(json.loads(self.run_cli("band").stdout)["rows"]), 3)

    def test_band_min_and_max_are_kept(self):
        self.assertEqual(self.run_cli("band", "min").stdout.strip(), "Band above the prompt: minimised")
        data = json.loads(self.run_cli("band").stdout)
        self.assertEqual((data["mini"], len(data["rows"])), (True, 1))
        self.assertEqual(self.run_cli("band", "max").stdout.strip(), "Band above the prompt: on")
        data = json.loads(self.run_cli("band").stdout)
        self.assertEqual((data["mini"], len(data["rows"])), (False, 3))
        self.assertIn("on, off, min or max", self.run_cli("band", "sideways").stdout)

    def test_bad_arguments_still_print_json(self):
        self.assertIn("rows", json.loads(self.run_cli("band", "--columns", "wide").stdout))


class Fixture(unittest.TestCase):
    """hooks/band.fixture.ts is what the mod's own tests draw: keep it what the command prints."""

    def test_fixture_matches_the_command(self):
        with open(os.path.join(ROOT, "hooks", "band.fixture.ts"), encoding="utf-8") as f:
            source = f.read()
        found = dict(re.findall(r"export const (\w+): Band = (\{.*?\n\})\n", source, re.S))
        self.assertEqual(json.loads(found["playing"]), band.data(cfg(), fake.snapshot(0), columns=100))
        self.assertEqual(json.loads(found["pausedSmall"]),
                         band.data(cfg(rows=1, time=False), fake.snapshot(1, "paused"), columns=100))
        self.assertEqual(json.loads(found["idle"]), band.data(cfg(), IDLE, columns=100))
        self.assertEqual(json.loads(found["minimised"]), band.data(cfg(mini=True), fake.snapshot(0), columns=100))


if __name__ == "__main__":
    unittest.main()
