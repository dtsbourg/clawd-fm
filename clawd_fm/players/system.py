"""Whatever macOS says is playing, through the optional `media-control` CLI.

This is how YouTube Music and SoundCloud (browser tabs) are reached. Field and
command names were checked against media-control 0.9.1 (`get --now` gives title,
artist, album, bundleIdentifier, playing, duration, elapsedTime, elapsedTimeNow
and an ISO timestamp). They are still read defensively, and a command is only
sent if the installed tool's own help text lists it.
"""
from __future__ import annotations

import datetime
import json
import re
import shutil
import subprocess
import time

from .. import state
from . import browser
from .base import PlayerError, clean, set_system_volume, system_volume

ATTRIBUTE_RETRY_SECONDS = 60.0
APP_NAMES = {"com.apple.Music": "Music", "com.apple.podcasts": "Podcasts", "com.apple.TV": "TV"}


def _seconds(value) -> "float | None":
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v < 0:
        return None
    return v / 1e6 if v > 1e6 else v  # tolerate microseconds


def _age(timestamp) -> float:
    """Seconds since the tool's timestamp, or 0 if it is in a form we do not know."""
    if timestamp is None:
        return 0.0
    try:
        if isinstance(timestamp, (int, float)):
            t = float(timestamp)
            t = t / 1e6 if t > 1e11 else t
        else:
            t = datetime.datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError):
        return 0.0
    age = time.time() - t
    return age if 0 <= age < 6 * 3600 else 0.0


def parse_now(data, volume=None, attribute=None) -> dict:
    """media-control's JSON -> our now() dict. `attribute(bundle, title)` names a web source."""
    if not isinstance(data, dict) or not data.get("title"):
        return {"state": "stopped", "source": "system", "source_name": "System", "volume": volume}
    bundle = data.get("bundleIdentifier") or ""
    parent = data.get("parentApplicationBundleIdentifier") or ""
    title = clean(data.get("title"))
    source, name = "system", APP_NAMES.get(bundle, "System")
    if bundle == "com.spotify.client":
        source, name = "spotify", "Spotify"
    else:
        browser_id = bundle if bundle in browser.BROWSERS else parent if parent in browser.BROWSERS else None
        if browser_id:
            name = browser.BROWSERS[browser_id][0]
            found = attribute(browser_id, title) if attribute else None
            if found == "ytmusic":
                source, name = "ytmusic", "YouTube Music"
            elif found == "soundcloud":
                source, name = "soundcloud", "SoundCloud"
    playing = data.get("playing")
    if playing is None:
        rate = data.get("playbackRate")
        playing = bool(rate) if rate is not None else True
    duration = _seconds(data.get("duration"))
    position = _seconds(data.get("elapsedTimeNow"))
    if position is None:
        position = _seconds(data.get("elapsedTime"))
        if position is not None and playing:
            position += _age(data.get("timestamp"))
    if position is not None and duration:
        position = min(position, duration)
    return {
        "state": "playing" if playing else "paused",
        "source": source,
        "source_name": name,
        "title": title,
        "artist": clean(data.get("artist")),
        "album": clean(data.get("album")),
        "duration": duration or None,
        "position": position,
        "volume": volume,
        "url": None,
    }


def cached_attribute(bundle_id: str, title: str) -> "str | None":
    """browser.attribute, asked once per track: each ask is an AppleScript call."""
    key = bundle_id + "\x1f" + title
    attr = state.load_runtime().get("attr") or {}
    if attr.get("key") == key and time.time() < (attr.get("retry_at") or float("inf")):
        return attr.get("source")

    def remember(source, retry_at=None):
        rt = state.load_runtime()
        rt["attr"] = {"key": key, "source": source, "retry_at": retry_at}
        state.save_runtime(rt)

    # Written first: if macOS is still showing its permission prompt the ask hangs,
    # and the status line must not queue up a new ask every few seconds.
    remember(None, time.time() + ATTRIBUTE_RETRY_SECONDS)
    try:
        tabs = browser.list_tabs(bundle_id)
    except PlayerError:
        return None  # not allowed, or no answer: ask again in a minute
    found = browser.attribute(bundle_id, title, tabs=tabs)
    remember(found)
    return found


class SystemPlayer:
    id = "system"

    def __init__(self, attribute=cached_attribute):
        self.bin = shutil.which("media-control")
        self.attribute = attribute
        self._help = None

    def available(self) -> bool:
        return bool(self.bin)

    def _need(self) -> None:
        if not self.bin:
            raise PlayerError(
                "Reaching YouTube Music or SoundCloud needs the media-control tool "
                "(brew install media-control). Spotify works without it."
            )

    def _run(self, *args, timeout: float = 3.0) -> str:
        self._need()
        try:
            proc = subprocess.run([self.bin] + list(args), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise PlayerError("media-control did not answer in time.")
        except OSError:
            raise PlayerError("media-control could not be started.")
        return proc.stdout + ("\n" + proc.stderr if proc.stderr else "")

    def supports(self, command: str) -> bool:
        if self._help is None:
            try:
                self._help = self._run()
            except PlayerError:
                self._help = ""
        return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(command), self._help) is not None

    def _send(self, command: str, *args) -> None:
        if not self.supports(command):
            raise PlayerError("The installed media-control has no '%s' command." % command)
        self._run(command, *args)

    def now(self, attribute="default") -> dict:
        self._need()
        if attribute == "default":
            attribute = self.attribute
        args = ["get"] + [flag for flag in ("--now", "--no-artwork") if self.supports(flag)]
        try:
            proc = subprocess.run([self.bin] + args, capture_output=True, text=True, timeout=3.0)
            data = json.loads(proc.stdout) if proc.stdout.strip() else None
        except subprocess.TimeoutExpired:
            raise PlayerError("media-control did not answer in time.")
        except (OSError, ValueError):
            raise PlayerError("media-control gave an answer I could not read.")
        return parse_now(data, volume=system_volume(), attribute=attribute)

    def play(self, target=None) -> None:
        if target:
            browser.open_url(target)
            return
        if self.supports("play"):
            self._send("play")
        else:
            state = self.now(attribute=None)["state"]
            if state != "playing":
                self._send("toggle-play-pause")

    def pause(self) -> None:
        self._send("pause")

    def toggle(self) -> None:
        self._send("toggle-play-pause")

    def next(self) -> None:
        self._send("next-track")

    def previous(self) -> None:
        self._send("previous-track")

    def seek(self, seconds: float) -> None:
        self._send("seek", "%d" % max(0, int(seconds)))

    def set_volume(self, level: int) -> None:
        set_system_volume(level)  # browsers expose no per-tab volume: this is the Mac's output volume
