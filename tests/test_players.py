"""Adapter logic that can be checked without touching Spotify, a browser or the speakers."""
import os
import stat
import tempfile
import time
import unittest

from clawd_fm.players import AutoPlayer, PlayerError, browser, spotify_app, system

SEP = "\x1f"


class SpotifyParsing(unittest.TestCase):
    def test_playing(self):
        out = SEP.join(["playing", "80", "Slow Build", "Harbor Lights", "Tides", "252000", "102.5", "spotify:track:abc123"])
        now = spotify_app.parse_now(out)
        self.assertEqual((now["state"], now["title"], now["artist"], now["volume"]), ("playing", "Slow Build", "Harbor Lights", 80))
        self.assertEqual((now["duration"], now["position"], now["url"]), (252.0, 102.5, "spotify:track:abc123"))

    def test_decimal_comma_from_a_non_english_locale(self):
        out = SEP.join(["paused", "64", "T", "A", "L", "200000", "102,5", "spotify:track:x"])
        now = spotify_app.parse_now(out)
        self.assertEqual((now["state"], now["position"]), ("paused", 102.5))

    def test_closed_and_stopped(self):
        self.assertEqual(spotify_app.parse_now("closed")["state"], "closed")
        self.assertEqual(spotify_app.parse_now("stopped" + SEP + "70"), {"source": "spotify", "source_name": "Spotify", "volume": 70, "state": "stopped"})

    def test_control_characters_in_a_title_are_dropped(self):
        out = SEP.join(["playing", "80", "Evil\x1b[31m Title\x07", "A", "L", "1000", "0", "spotify:track:x"])
        self.assertEqual(spotify_app.parse_now(out)["title"], "Evil[31m Title")

    def test_links_and_uris(self):
        self.assertEqual(spotify_app.to_uri("spotify:track:4uLU6hMCjMI75M1A2tKUQC"), "spotify:track:4uLU6hMCjMI75M1A2tKUQC")
        self.assertEqual(spotify_app.to_uri("https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=abc"), "spotify:track:4uLU6hMCjMI75M1A2tKUQC")
        self.assertEqual(spotify_app.to_uri("https://open.spotify.com/intl-fr/playlist/37i9dQZF1DX"), "spotify:playlist:37i9dQZF1DX")
        self.assertIsNone(spotify_app.to_uri("deep focus"))
        self.assertIsNone(spotify_app.to_uri('spotify:track:abc" & (do shell script "x") & "'))  # no script injection

    def test_search_without_keys_asks_for_a_link(self):
        old = {k: os.environ.pop(k, None) for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")}
        try:
            with self.assertRaises(PlayerError) as ctx:
                spotify_app.search("deep focus")
            self.assertIn("link", str(ctx.exception))
        finally:
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v


class WebSources(unittest.TestCase):
    def test_links(self):
        self.assertEqual(browser.web_source("https://music.youtube.com/watch?v=abc"), "ytmusic")
        self.assertEqual(browser.web_source("https://soundcloud.com/artist/track"), "soundcloud")
        self.assertEqual(browser.web_source("https://m.soundcloud.com/artist/track"), "soundcloud")
        self.assertIsNone(browser.web_source("https://www.youtube.com/watch?v=abc"))
        self.assertIsNone(browser.web_source("https://evil.example/soundcloud.com"))
        self.assertIsNone(browser.web_source("file:///soundcloud.com"))
        self.assertIsNone(browser.web_source("deep focus"))

    def test_attribution_from_tabs(self):
        yt = ("https://music.youtube.com/watch?v=1", "Green Tests at Midnight - YouTube Music")
        sc = ("https://soundcloud.com/tidewater/rebase", "Rebase (Dub Mix) by Tidewater")
        self.assertEqual(browser.attribute("com.google.Chrome", "Anything", tabs=[yt]), "ytmusic")
        self.assertEqual(browser.attribute("com.google.Chrome", "Rebase (Dub Mix)", tabs=[yt, sc]), "soundcloud")
        self.assertIsNone(browser.attribute("com.google.Chrome", "Unrelated", tabs=[yt, sc]))
        self.assertIsNone(browser.attribute("com.google.Chrome", "Anything", tabs=[]))


class MediaControlParsing(unittest.TestCase):
    """Shapes as media-control 0.9.1 prints them (`get --now`)."""

    def test_real_shape(self):
        data = {"playbackRate": 1, "album": "", "elapsedTimeNow": 2488.9, "elapsedTime": 2118.8,
                "timestamp": "2026-12-14T20:02:08Z", "bundleIdentifier": "com.google.Chrome",
                "processIdentifier": 99862, "title": "A Long Live Set", "duration": 25606.199,
                "artist": "SOMEONE", "playing": True}
        now = system.parse_now(data, volume=40, attribute=lambda b, t: "soundcloud")
        self.assertEqual((now["state"], now["source"], now["title"], now["artist"]),
                         ("playing", "soundcloud", "A Long Live Set", "SOMEONE"))
        self.assertEqual((now["position"], now["duration"]), (2488.9, 25606.199))

    def test_browser_track(self):
        data = {"title": "Rebase (Dub Mix)", "artist": "Tidewater", "album": "", "bundleIdentifier": "com.google.Chrome",
                "playing": True, "duration": 408.0, "elapsedTime": 12.0, "timestamp": time.time() - 3}
        now = system.parse_now(data, volume=55, attribute=lambda b, t: "soundcloud")
        self.assertEqual((now["state"], now["source"], now["source_name"], now["volume"]), ("playing", "soundcloud", "SoundCloud", 55))
        self.assertAlmostEqual(now["position"], 15.0, delta=0.5)

    def test_unattributed_browser_and_other_apps(self):
        chrome = system.parse_now({"title": "T", "bundleIdentifier": "com.google.Chrome"}, attribute=lambda b, t: None)
        self.assertEqual((chrome["source"], chrome["source_name"]), ("system", "Google Chrome"))
        music = system.parse_now({"title": "T", "bundleIdentifier": "com.apple.Music", "playing": False})
        self.assertEqual((music["source"], music["source_name"], music["state"]), ("system", "Music", "paused"))
        spotify = system.parse_now({"title": "T", "bundleIdentifier": "com.spotify.client"})
        self.assertEqual(spotify["source"], "spotify")

    def test_nothing_playing_and_odd_shapes(self):
        for data in (None, {}, [], {"title": ""}, "null"):
            self.assertEqual(system.parse_now(data)["state"], "stopped")
        micros = system.parse_now({"title": "T", "duration": 200000000, "elapsedTime": 30000000, "playing": False})
        self.assertEqual((micros["duration"], micros["position"]), (200.0, 30.0))
        self.assertIsNone(system.parse_now({"title": "T", "duration": "?", "elapsedTime": None})["position"])


class MediaControlBinary(unittest.TestCase):
    """Runs the adapter against a stand-in `media-control` script on PATH."""

    SCRIPT = """#!/bin/sh
case "$1" in
  "") echo "usage: media-control <command>"; echo "  get  stream  toggle-play-pause  pause  next-track" ;;
  get) echo '{"title":"Green Tests at Midnight","artist":"Paper Lanterns","bundleIdentifier":"com.apple.Music","playing":true,"duration":201,"elapsedTime":40}' ;;
  *) echo "$1" >> "$MC_LOG" ;;
esac
"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self._tmp.name, "media-control")
        with open(path, "w") as f:
            f.write(self.SCRIPT)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self._old_path = os.environ["PATH"]
        os.environ["PATH"] = self._tmp.name + os.pathsep + self._old_path
        os.environ["MC_LOG"] = os.path.join(self._tmp.name, "log")
        self.player = system.SystemPlayer(attribute=None)

    def tearDown(self):
        os.environ["PATH"] = self._old_path
        os.environ.pop("MC_LOG", None)
        self._tmp.cleanup()

    def sent(self):
        try:
            with open(os.environ["MC_LOG"]) as f:
                return f.read().split()
        except OSError:
            return []

    def test_only_commands_in_the_help_text_are_sent(self):
        self.assertTrue(self.player.available())
        self.assertTrue(self.player.supports("next-track"))
        self.assertFalse(self.player.supports("seek"))
        self.assertFalse(self.player.supports("next"))  # a whole word, not a prefix
        self.player.next()
        self.player.pause()
        with self.assertRaises(PlayerError):
            self.player.seek(30)
        with self.assertRaises(PlayerError):
            self.player.previous()
        self.assertEqual(self.sent(), ["next-track", "pause"])


class NoMediaControl(unittest.TestCase):
    def test_missing_tool_explains_itself(self):
        old = os.environ["PATH"]
        os.environ["PATH"] = "/nonexistent"
        try:
            player = system.SystemPlayer(attribute=None)
        finally:
            os.environ["PATH"] = old
        self.assertFalse(player.available())
        with self.assertRaises(PlayerError) as ctx:
            player.toggle()
        self.assertIn("media-control", str(ctx.exception))


class Stub:
    def __init__(self, now=None, error=None, ok=True):
        self._now, self._error, self._ok, self.calls = now, error, ok, []

    def available(self):
        return self._ok

    def now(self):
        if self._error:
            raise self._error
        return self._now

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name,) + a)


def track(state, source):
    return {"state": state, "source": source, "title": "T", "source_name": source}


class AutoSelection(unittest.TestCase):
    def test_spotify_wins_while_it_plays(self):
        auto = AutoPlayer(Stub(track("playing", "spotify")), Stub(track("playing", "ytmusic")))
        self.assertEqual(auto.now()["source"], "spotify")

    def test_browser_wins_over_a_paused_spotify(self):
        auto = AutoPlayer(Stub(track("paused", "spotify")), Stub(track("playing", "soundcloud")))
        self.assertEqual(auto.now()["source"], "soundcloud")
        auto.pause()
        self.assertEqual(auto.system.calls, [("pause",)])
        self.assertEqual(auto.spotify.calls, [])

    def test_paused_spotify_beats_a_paused_browser(self):
        auto = AutoPlayer(Stub(track("paused", "spotify")), Stub(track("paused", "ytmusic")))
        self.assertEqual(auto.now()["source"], "spotify")

    def test_without_media_control_it_is_spotify_only(self):
        auto = AutoPlayer(Stub({"state": "closed", "source": "spotify"}), Stub(ok=False))
        self.assertEqual(auto.now()["state"], "closed")
        auto.next()
        self.assertEqual(auto.spotify.calls, [("next",)])

    def test_links_go_to_the_right_player(self):
        auto = AutoPlayer(Stub(track("playing", "spotify")), Stub(ok=False))
        auto.play("https://soundcloud.com/a/b")
        auto.play("spotify:track:abc")
        self.assertEqual(auto.system.calls, [("play", "https://soundcloud.com/a/b")])
        self.assertEqual(auto.spotify.calls, [("play", "spotify:track:abc")])

    def test_a_spotify_permission_error_surfaces_when_nothing_else_plays(self):
        auto = AutoPlayer(Stub(error=PlayerError("not allowed")), Stub(ok=False))
        with self.assertRaises(PlayerError):
            auto.now()


if __name__ == "__main__":
    unittest.main()
