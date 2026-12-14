"""A pretend player for tests and `clawd-fm demo`. Makes no sound, touches no app.

Selected with CLAWD_FM_FAKE=1. Its state is a file, so separate processes (the
CLI, the MCP server, the hooks) all see the same pretend player.
"""
from __future__ import annotations

import time

from .. import state
from .base import PlayerError, SOURCES

TRACKS = [
    {"source": "spotify", "title": "Slow Build", "artist": "Harbor Lights", "duration": 252.0},
    {"source": "ytmusic", "title": "Green Tests at Midnight", "artist": "Paper Lanterns", "duration": 201.0},
    {"source": "soundcloud", "title": "Rebase (Dub Mix)", "artist": "Tidewater", "duration": 408.0},
]

START = {"i": 0, "state": "playing", "position": 102.0, "volume": 80, "at": None}


def snapshot(i: int = 0, state_: str = "playing", position: float = 102.0, volume: int = 80) -> dict:
    """A now() dict without any file behind it, for the demo."""
    track = TRACKS[i % len(TRACKS)]
    return {
        "state": state_, "source": track["source"], "source_name": SOURCES[track["source"]]["name"],
        "title": track["title"], "artist": track["artist"], "album": "",
        "duration": track["duration"], "position": position, "volume": volume, "url": None,
    }


class FakePlayer:
    id = "fake"

    def _load(self) -> dict:
        s = dict(START)
        s.update(state._read("fake.json"))
        if s["at"] is None:
            s["at"] = time.time()
        return s

    def _save(self, s: dict) -> None:
        state._write("fake.json", s)

    def _advance(self, s: dict) -> dict:
        now = time.time()
        if s["state"] == "playing":
            s["position"] = (s["position"] + now - s["at"]) % TRACKS[s["i"]]["duration"]
        s["at"] = now
        return s

    def now(self) -> dict:
        s = self._advance(self._load())
        self._save(s)
        if s["state"] == "closed":
            return {"state": "closed", "source": "spotify", "source_name": "Spotify"}
        return snapshot(s["i"], s["state"], s["position"], s["volume"])

    def _change(self, **patch) -> None:
        s = self._advance(self._load())
        if s["state"] == "closed" and "state" not in patch:
            raise PlayerError("Spotify is not running.")
        s.update(patch)
        self._save(s)

    def play(self, target=None) -> None:
        if not target:
            self._change(state="playing")
            return
        text = target.lower()
        i = 2 if "soundcloud" in text else 1 if "youtube" in text else 0
        self._change(i=i, state="playing", position=0.0)

    def pause(self) -> None:
        self._change(state="paused")

    def toggle(self) -> None:
        s = self._load()
        self._change(state="paused" if s["state"] == "playing" else "playing")

    def next(self) -> None:
        self._change(i=(self._load()["i"] + 1) % len(TRACKS), position=0.0, state="playing")

    def previous(self) -> None:
        self._change(i=(self._load()["i"] - 1) % len(TRACKS), position=0.0, state="playing")

    def seek(self, seconds: float) -> None:
        self._change(position=max(0.0, float(seconds)))

    def set_volume(self, level: int) -> None:
        self._change(volume=max(0, min(100, int(level))))
