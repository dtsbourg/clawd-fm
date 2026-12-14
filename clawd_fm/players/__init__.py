"""Player adapters and the rule for choosing between them."""
from __future__ import annotations

import os

from .base import PlayerError, SOURCES, source_info  # noqa: F401


def pick(cfg: dict):
    """The player that commands should address, given the configured source."""
    if os.environ.get("CLAWD_FM_FAKE"):
        from .fake import FakePlayer
        return FakePlayer()
    from .spotify_app import SpotifyApp
    from .system import SystemPlayer
    if cfg.get("source") == "spotify":
        return SpotifyApp()
    if cfg.get("source") == "system":
        return SystemPlayer()
    return AutoPlayer(SpotifyApp(), SystemPlayer())


class AutoPlayer:
    """Spotify's app when it is the one playing, else whatever the Mac reports."""

    id = "auto"

    def __init__(self, spotify, system):
        self.spotify = spotify
        self.system = system

    def now(self) -> dict:
        sp = None
        sp_error = None
        try:
            sp = self.spotify.now()
        except PlayerError as e:
            sp_error = e
        if sp and sp["state"] == "playing":
            return sp
        if self.system.available():
            try:
                sy = self.system.now()
            except PlayerError:
                sy = None
            if sy and sy["state"] in ("playing", "paused") and sy.get("title"):
                if sy["source"] == "spotify" and sp and sp["state"] == "paused":
                    return sp
                if sy["state"] == "playing" or not (sp and sp["state"] == "paused"):
                    return sy
        if sp:
            return sp
        if sp_error:
            raise sp_error
        return {"state": "closed", "source": "spotify"}

    def _target(self):
        try:
            n = self.now()
        except PlayerError:
            return self.spotify
        if n.get("source") != "spotify" and n["state"] in ("playing", "paused") and self.system.available():
            return self.system
        return self.spotify

    def play(self, target=None):
        if target:
            from .browser import web_source
            if web_source(target):
                return self.system.play(target)
            return self.spotify.play(target)
        return self._target().play()

    def pause(self):
        return self._target().pause()

    def toggle(self):
        return self._target().toggle()

    def next(self):
        return self._target().next()

    def previous(self):
        return self._target().previous()

    def seek(self, seconds: float):
        return self._target().seek(seconds)

    def set_volume(self, level: int):
        return self._target().set_volume(level)
