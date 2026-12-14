"""Shared pieces for the player adapters.

Every adapter's now() returns a dict:
    state        playing | paused | stopped | closed
    source       spotify | ytmusic | soundcloud | system
    source_name  label shown in the status line
    title, artist, album
    duration, position   seconds (float) or None when unknown
    volume       0-100 or None
    url          link or URI of the track, when known
"""
from __future__ import annotations

import subprocess

IVORY = (0xF0, 0xEE, 0xE6)

SOURCES = {
    "spotify": {"name": "Spotify", "cup": (0x1E, 0xD7, 0x60), "text": (0x1E, 0xD7, 0x60)},
    "ytmusic": {"name": "YouTube Music", "cup": (0xFF, 0x00, 0x33), "text": (0xFF, 0x5A, 0x52)},
    "soundcloud": {"name": "SoundCloud", "cup": (0xFF, 0x55, 0x00), "text": (0xFF, 0x7A, 0x33)},
    "system": {"name": "System", "cup": IVORY, "text": IVORY},
}


def source_info(source: str) -> dict:
    return SOURCES.get(source) or SOURCES["system"]


class PlayerError(Exception):
    """An expected failure with a message fit to show the user."""


def osascript(script: str, timeout: float = 4.0, app: str = "the player") -> str:
    """Run AppleScript and return its output, or raise PlayerError."""
    try:
        proc = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        raise PlayerError("osascript is missing: clawd-fm needs macOS.")
    except subprocess.TimeoutExpired:
        raise PlayerError("%s did not answer in time." % app)
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        if "-1743" in err or "Not authorized" in err or "not allowed" in err:
            raise PlayerError(
                "macOS has not allowed this terminal to control %s. Allow it in "
                "System Settings > Privacy & Security > Automation, then try again." % app
            )
        if "-600" in err or "isn’t running" in err or "isn't running" in err:
            raise PlayerError("%s is not running." % app)
        last = err.splitlines()[-1] if err else "unknown error"
        raise PlayerError("%s could not do that (%s)." % (app, last))
    return proc.stdout.rstrip("\n")


def clean(text) -> str:
    """Track names come from outside: drop control characters before printing them."""
    if text is None:
        return ""
    return "".join(ch for ch in str(text) if ch.isprintable()).strip()


def system_volume() -> "int | None":
    try:
        out = osascript("output volume of (get volume settings)", app="macOS")
        return int(out)
    except (PlayerError, ValueError):
        return None


def set_system_volume(level: int) -> None:
    osascript("set volume output volume %d" % max(0, min(100, int(level))), app="macOS")
