"""Which web player is a browser track from?

macOS reports "Chrome is playing Title", not which tab. To label the track as
YouTube Music or SoundCloud we list that browser's tab addresses through
AppleScript (no JavaScript is injected) and match on host and title.
"""
from __future__ import annotations

import subprocess
import urllib.parse

from .base import PlayerError, osascript

SEP = "\x1f"

HOSTS = {"music.youtube.com": "ytmusic", "soundcloud.com": "soundcloud"}

# bundle identifier -> (application name, AppleScript word for a tab's title)
BROWSERS = {
    "com.google.Chrome": ("Google Chrome", "title"),
    "com.brave.Browser": ("Brave Browser", "title"),
    "com.microsoft.edgemac": ("Microsoft Edge", "title"),
    "company.thebrowser.Browser": ("Arc", "title"),
    "com.apple.Safari": ("Safari", "name"),
}


def web_source(url: str) -> "str | None":
    """ytmusic or soundcloud for a link to one of them, else None."""
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    for known, source in HOSTS.items():
        if host == known or host.endswith("." + known):
            return source
    return None


def open_url(url: str) -> str:
    source = web_source(url)
    if not source:
        raise PlayerError("That is not a YouTube Music or SoundCloud link.")
    try:
        subprocess.run(["/usr/bin/open", url], check=True, timeout=5, capture_output=True)
    except (subprocess.SubprocessError, OSError):
        raise PlayerError("Could not open the link in your browser.")
    return source


def list_tabs(bundle_id: str):
    """(url, title) of every YouTube Music / SoundCloud tab in that browser."""
    if bundle_id not in BROWSERS:
        return []
    app, title_word = BROWSERS[bundle_id]
    script = (
        'set out to ""\n'
        'if application "%(app)s" is running then\n'
        '  tell application "%(app)s"\n'
        "    repeat with w in windows\n"
        "      repeat with t in tabs of w\n"
        "        set u to (URL of t) as string\n"
        '        if u contains "music.youtube.com" or u contains "soundcloud.com" then\n'
        "          set out to out & u & (ASCII character 31) & ((%(word)s of t) as string) & linefeed\n"
        "        end if\n"
        "      end repeat\n"
        "    end repeat\n"
        "  end tell\n"
        "end if\n"
        "return out" % {"app": app, "word": title_word}
    )
    out = osascript(script, timeout=4.0, app=app)
    tabs = []
    for line in out.splitlines():
        if SEP in line:
            url, title = line.split(SEP, 1)
            tabs.append((url, title))
    return tabs


def attribute(bundle_id: str, title: str, tabs=None) -> "str | None":
    """ytmusic, soundcloud, or None when the tabs do not settle it."""
    if tabs is None:
        try:
            tabs = list_tabs(bundle_id)
        except PlayerError:
            return None
    found = [(web_source(url), tab_title) for url, tab_title in tabs]
    found = [(s, t) for s, t in found if s]
    kinds = {s for s, _ in found}
    if len(kinds) == 1:
        return kinds.pop()
    if len(kinds) > 1 and title:
        wanted = title.lower()
        matches = {s for s, t in found if wanted in (t or "").lower()}
        if len(matches) == 1:
            return matches.pop()
    return None
