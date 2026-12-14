import os
import tempfile
import unittest

from clawd_fm import actions, state
from clawd_fm.players import PlayerError
from clawd_fm.players.fake import FakePlayer


class FakeHome(unittest.TestCase):
    """Every test here runs against the pretend player in a throwaway folder."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = {k: os.environ.get(k) for k in ("CLAWD_FM_HOME", "CLAWD_FM_FAKE")}
        os.environ["CLAWD_FM_HOME"] = self._tmp.name
        os.environ["CLAWD_FM_FAKE"] = "1"
        self.cfg = state.load_config()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()


class Controls(FakeHome):
    def test_now_playing(self):
        self.assertEqual(actions.now_playing(self.cfg),
                         "Slow Build · Harbor Lights · 1:42 of 4:12 · Spotify · volume 80")

    def test_pause_and_resume(self):
        self.assertEqual(actions.pause(self.cfg), "Paused at 1:42")
        self.assertEqual(FakePlayer().now()["state"], "paused")
        self.assertEqual(actions.resume(self.cfg), "Playing Slow Build by Harbor Lights on Spotify")

    def test_next_and_previous(self):
        self.assertEqual(actions.next_track(self.cfg), "Playing Green Tests at Midnight by Paper Lanterns on YouTube Music")
        self.assertEqual(actions.previous_track(self.cfg), "Playing Slow Build by Harbor Lights on Spotify")

    def test_volume_absolute_relative_and_clamped(self):
        self.assertEqual(actions.volume_arg(self.cfg, "60"), "Volume 60")
        self.assertEqual(actions.volume_arg(self.cfg, "-10"), "Volume 50")
        self.assertEqual(actions.volume_arg(self.cfg, "+90"), "Volume 100")
        self.assertEqual(FakePlayer().now()["volume"], 100)
        with self.assertRaises(PlayerError):
            actions.volume_arg(self.cfg, "loud")

    def test_seek(self):
        self.assertEqual(actions.seek(self.cfg, "1:30"), "Jumped to 1:30")
        self.assertEqual(int(FakePlayer().now()["position"]), 90)
        self.assertEqual(actions.seek(self.cfg, "+15"), "Jumped to 1:45")
        self.assertEqual(actions.seek(self.cfg, "-500"), "Jumped to 0:00")
        with self.assertRaises(PlayerError):
            actions.seek(self.cfg, "soon")


class Display(FakeHome):
    def test_show_hide_persist(self):
        self.assertEqual(actions.show_hide(self.cfg, False, ["time"]), "track on · time off · volume on")
        self.assertFalse(state.load_config()["time"])
        self.assertEqual(actions.show_hide(self.cfg, False, ["all"]), "track off · time off · volume off")
        self.assertEqual(actions.show_hide(self.cfg, True, ["track", "volume"]), "track on · time off · volume on")
        with self.assertRaises(PlayerError):
            actions.show_hide(self.cfg, False, ["lyrics"])

    def test_rows_and_shared(self):
        self.assertEqual(actions.set_rows(self.cfg, "2"), "Status line: 2 rows")
        self.assertEqual(state.load_config()["rows"], 2)
        actions.set_shared(self.cfg, True)
        self.assertEqual((state.load_config()["rows"], state.load_config()["shared"]), (1, True))
        actions.set_rows(self.cfg, 3)
        self.assertFalse(state.load_config()["shared"])
        with self.assertRaises(PlayerError):
            actions.set_rows(self.cfg, "7")

    def test_bad_config_file_falls_back_to_defaults(self):
        with open(os.path.join(self._tmp.name, "config.json"), "w") as f:
            f.write('{"rows": 9, "track": "yes", "source": "tape"}')
        cfg = state.load_config()
        self.assertEqual((cfg["rows"], cfg["track"], cfg["source"]), (3, True, "auto"))


class Cache(FakeHome):
    def test_position_is_extrapolated_between_fetches(self):
        t = [1000.0]
        first = actions.current(self.cfg, clock=lambda: t[0])
        t[0] += 2.0
        second = actions.current(self.cfg, clock=lambda: t[0])
        self.assertAlmostEqual(second["position"] - first["position"], 2.0, places=3)
        self.assertEqual(state.load_runtime()["fetched_at"], 1000.0)  # no second fetch inside the window

    def test_cache_expires(self):
        t = [1000.0]
        actions.current(self.cfg, clock=lambda: t[0])
        t[0] += 10.0
        actions.current(self.cfg, clock=lambda: t[0])
        self.assertEqual(state.load_runtime()["fetched_at"], 1010.0)

    def test_a_command_invalidates_the_cache(self):
        actions.current(self.cfg)
        actions.pause(self.cfg)
        self.assertEqual(actions.current(self.cfg)["state"], "paused")


class Duck(FakeHome):
    def test_duck_lowers_and_unduck_restores(self):
        self.assertEqual(actions.duck(self.cfg), "Ducked to 24")
        self.assertEqual(FakePlayer().now()["volume"], 24)
        self.assertTrue(actions.is_ducked())
        self.assertEqual(actions.duck(self.cfg), "Already ducked.")  # a second prompt must not lower it again
        self.assertEqual(actions.unduck(self.cfg), "Volume back to 80")
        self.assertEqual(FakePlayer().now()["volume"], 80)
        self.assertFalse(actions.is_ducked())
        self.assertEqual(actions.unduck(self.cfg), "Not ducked.")

    def test_paused_music_is_left_alone(self):
        actions.pause(self.cfg)
        self.assertEqual(actions.duck(self.cfg), "Nothing to duck.")
        self.assertFalse(actions.is_ducked())

    def test_duck_off(self):
        self.assertEqual(actions.set_duck(self.cfg, False), "Ducking off")
        self.assertEqual(actions.duck(state.load_config()), "Ducking is off.")
        self.assertEqual(FakePlayer().now()["volume"], 80)

    def test_setting_the_volume_by_hand_cancels_the_restore(self):
        actions.duck(self.cfg)
        actions.volume_arg(self.cfg, "40")
        self.assertEqual(actions.unduck(self.cfg), "Not ducked.")
        self.assertEqual(FakePlayer().now()["volume"], 40)


if __name__ == "__main__":
    unittest.main()
