"""The Spotify desktop app, through AppleScript. No API key, no Premium check.

Reads never launch the app: the script first asks whether it is running.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.parse
import urllib.request

from .base import PlayerError, clean, osascript

SEP = "\x1f"
URI_RE = re.compile(r"^spotify:(track|album|playlist|artist|episode|show):[A-Za-z0-9]+$")
URL_RE = re.compile(
    r"^https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist|artist|episode|show)/([A-Za-z0-9]+)"
)

NOW_SCRIPT = """
if application "Spotify" is running then
  tell application "Spotify"
    set sep to (ASCII character 31)
    set playerState to (player state as string)
    set vol to (sound volume as string)
    try
      set tr to current track
      return playerState & sep & vol & sep & (name of tr) & sep & (artist of tr) & sep & (album of tr) & sep & ((duration of tr) as string) & sep & ((player position) as string) & sep & (spotify url of tr)
    on error
      return "stopped" & sep & vol
    end try
  end tell
else
  return "closed"
end if
"""


def to_uri(target: str) -> "str | None":
    """A Spotify URI for a URI or an open.spotify.com link, else None."""
    target = (target or "").strip()
    if URI_RE.match(target):
        return target
    m = URL_RE.match(target)
    if m:
        return "spotify:%s:%s" % (m.group(1), m.group(2))
    return None


def _number(text: str) -> "float | None":
    try:
        return float(text.replace(",", "."))  # AppleScript prints decimals in the system locale
    except (ValueError, AttributeError):
        return None


def parse_now(out: str) -> dict:
    parts = out.split(SEP)
    base = {"source": "spotify", "source_name": "Spotify"}
    if parts[0] == "closed" or not parts[0]:
        return dict(base, state="closed")
    volume = _number(parts[1]) if len(parts) > 1 else None
    base["volume"] = int(round(volume)) if volume is not None else None
    if parts[0] == "stopped" or len(parts) < 8:
        return dict(base, state="stopped")
    duration = _number(parts[5])
    return dict(
        base,
        state="playing" if parts[0] == "playing" else "paused",
        title=clean(parts[2]),
        artist=clean(parts[3]),
        album=clean(parts[4]),
        duration=duration / 1000.0 if duration else None,
        position=_number(parts[6]),
        url=clean(parts[7]),
    )


def search(query: str) -> "str | None":
    """First track URI for a free-text query. Needs the user's own Spotify app keys."""
    cid = os.environ.get("SPOTIFY_CLIENT_ID")
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
    if not cid or not secret:
        raise PlayerError(
            "Searching by name needs SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET. "
            "Without them, give me a Spotify link or URI to play."
        )
    try:
        auth = base64.b64encode(("%s:%s" % (cid, secret)).encode()).decode()
        req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=b"grant_type=client_credentials",
            headers={"Authorization": "Basic " + auth},
        )
        with urllib.request.urlopen(req, timeout=6) as r:
            token = json.load(r)["access_token"]
        url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode(
            {"q": query, "type": "track", "limit": 1}
        )
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=6) as r:
            items = json.load(r)["tracks"]["items"]
    except PlayerError:
        raise
    except Exception as e:  # network, auth, shape: all the same to the user
        raise PlayerError("Spotify search failed (%s)." % type(e).__name__)
    return items[0]["uri"] if items else None


class SpotifyApp:
    id = "spotify"

    def _run(self, script: str, timeout: float = 4.0) -> str:
        return osascript(script, timeout=timeout, app="Spotify")

    def now(self) -> dict:
        return parse_now(self._run(NOW_SCRIPT))

    def _tell(self, command: str) -> None:
        """A control that must not launch Spotify as a side effect."""
        out = self._run(
            'if application "Spotify" is running then\n'
            '  tell application "Spotify" to %s\n'
            '  return "ok"\n'
            "else\n"
            '  return "closed"\n'
            "end if" % command
        )
        if out == "closed":
            raise PlayerError("Spotify is not running.")

    def play(self, target=None) -> None:
        # Playing is the one command allowed to open Spotify: the user asked for music.
        if not target:
            self._run('tell application "Spotify" to play', timeout=10)
            return
        uri = to_uri(target)
        if not uri:
            uri = search(target)
            if not uri:
                raise PlayerError('Spotify found nothing for "%s".' % target)
        self._run('tell application "Spotify" to play track "%s"' % uri, timeout=10)
        deadline = time.time() + 3.0
        while time.time() < deadline:  # give the app a moment to load the track
            time.sleep(0.3)
            if self.now().get("state") == "playing":
                break

    def pause(self) -> None:
        self._tell("pause")

    def toggle(self) -> None:
        self._tell("playpause")

    def next(self) -> None:
        self._tell("next track")

    def previous(self) -> None:
        self._tell("previous track")

    def seek(self, seconds: float) -> None:
        self._tell("set player position to %s" % ("%.1f" % max(0.0, seconds)))

    def set_volume(self, level: int) -> None:
        level = max(0, min(100, int(level)))
        # Spotify stores one less than it is told for most values (ask for 15, get 14),
        # so read it back and nudge once. Seen with the real app, not documented.
        out = self._run(
            'if application "Spotify" is running then\n'
            '  tell application "Spotify"\n'
            "    set sound volume to %d\n"
            "    if sound volume < %d then set sound volume to %d\n"
            "  end tell\n"
            '  return "ok"\n'
            "else\n"
            '  return "closed"\n'
            "end if" % (level, level, min(100, level + 1))
        )
        if out == "closed":
            raise PlayerError("Spotify is not running.")
