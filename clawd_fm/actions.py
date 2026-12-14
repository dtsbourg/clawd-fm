"""What clawd-fm can do, as functions that return one line of plain text.

The CLI, the slash command and the MCP server all call these, so they say the
same thing whichever way they are reached. Expected failures raise PlayerError.
"""
from __future__ import annotations

import time

from . import state
from .players import PlayerError, pick, source_info

CACHE_SECONDS = 3.0
ERROR_CACHE_SECONDS = 15.0


def fmt_time(seconds) -> str:
    seconds = int(max(0, seconds or 0))
    if seconds >= 3600:
        return "%d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)
    return "%d:%02d" % (seconds // 60, seconds % 60)


def parse_time(text) -> float:
    """'90', '1:30' or '1:02:03' -> seconds."""
    text = str(text).strip()
    try:
        if ":" in text:
            total = 0.0
            for part in text.split(":"):
                total = total * 60 + float(part)
            return total
        return float(text)
    except ValueError:
        raise PlayerError('"%s" is not a time. Use seconds or m:ss.' % text)


# ---------------------------------------------------------------- now playing

def current(cfg: dict, max_age: float = CACHE_SECONDS, clock=time.time) -> dict:
    """Now playing, from a short cache so a once-a-second status line stays cheap.

    Between fetches the position is advanced by the clock. Never raises: a
    failure comes back as {"state": "error", "message": ...}.
    """
    rt = state.load_runtime()
    cached, at = rt.get("now"), rt.get("fetched_at") or 0
    t = clock()
    if isinstance(cached, dict) and cached.get("state") == "error" and max_age > 0:
        max_age = max(max_age, ERROR_CACHE_SECONDS)  # a hung permission prompt: do not re-ask every tick
    if not (isinstance(cached, dict) and 0 <= t - at <= max_age):
        try:
            cached = pick(cfg).now()
        except PlayerError as e:
            cached = {"state": "error", "message": str(e), "source": "system"}
        except Exception as e:  # an adapter bug must not blank the status line
            cached = {"state": "error", "message": "player error (%s)" % type(e).__name__, "source": "system"}
        at = clock()
        rt = state.load_runtime()
        rt["now"], rt["fetched_at"] = cached, at
        state.save_runtime(rt)
    now = dict(cached)
    if now.get("state") == "playing" and now.get("position") is not None:
        now["position"] += max(0.0, clock() - at)
        if now.get("duration"):
            now["position"] = min(now["position"], now["duration"])
    return now


def invalidate() -> None:
    rt = state.load_runtime()
    if "now" in rt:
        rt.pop("now", None)
        rt.pop("fetched_at", None)
        state.save_runtime(rt)


def fresh(cfg: dict) -> dict:
    invalidate()
    now = current(cfg, max_age=0)
    if now.get("state") == "error":
        raise PlayerError(now["message"])
    return now


def describe(now: dict) -> str:
    if now.get("state") in ("closed", "stopped", None):
        return "Nothing is playing."
    bits = [now.get("title") or "Unknown track"]
    if now.get("artist"):
        bits.append(now["artist"])
    if now.get("position") is not None:
        if now.get("duration"):
            bits.append("%s of %s" % (fmt_time(now["position"]), fmt_time(now["duration"])))
        else:
            bits.append(fmt_time(now["position"]))
    bits.append(now.get("source_name") or source_info(now.get("source"))["name"])
    if now.get("volume") is not None:
        bits.append("volume %d" % now["volume"])
    if now["state"] == "paused":
        bits.append("paused")
    return " · ".join(bits)


def _playing_line(now: dict) -> str:
    if now.get("state") not in ("playing", "paused") or not now.get("title"):
        return "Nothing is playing."
    line = "Playing %s" % now["title"]
    if now.get("artist"):
        line += " by %s" % now["artist"]
    return line + " on %s" % (now.get("source_name") or "the player")


def now_playing(cfg: dict) -> str:
    return describe(fresh(cfg))


# ------------------------------------------------------------------- controls

def play(cfg: dict, target: str = "") -> str:
    target = (target or "").strip()
    player = pick(cfg)
    if target:
        from .players.browser import web_source
        web = web_source(target)
        player.play(target)
        if web and not getattr(player, "id", "") == "fake":
            invalidate()
            return "Opened the %s link in your browser." % source_info(web)["name"]
    else:
        player.play()
    return _playing_line(fresh(cfg))


def pause(cfg: dict) -> str:
    pick(cfg).pause()
    now = fresh(cfg)
    if now.get("position") is not None:
        return "Paused at %s" % fmt_time(now["position"])
    return "Paused"


def resume(cfg: dict) -> str:
    return play(cfg)


def toggle(cfg: dict) -> str:
    pick(cfg).toggle()
    now = fresh(cfg)
    if now.get("state") == "playing":
        return _playing_line(now)
    return "Paused at %s" % fmt_time(now.get("position")) if now.get("position") is not None else "Paused"


def _wait_for_change(cfg: dict, before: dict) -> dict:
    now = fresh(cfg)
    for _ in range(6):  # players take a moment to report the new track
        if (now.get("title"), now.get("url")) != (before.get("title"), before.get("url")):
            break
        time.sleep(0.25)
        now = fresh(cfg)
    return now


def next_track(cfg: dict) -> str:
    before = current(cfg)
    pick(cfg).next()
    return _playing_line(_wait_for_change(cfg, before))


def previous_track(cfg: dict) -> str:
    before = current(cfg)
    pick(cfg).previous()
    return _playing_line(_wait_for_change(cfg, before))


def seek(cfg: dict, to) -> str:
    text = str(to).strip()
    if text[:1] in "+-" and text[1:]:
        base = fresh(cfg).get("position") or 0.0
        seconds = base + (parse_time(text[1:]) if text[0] == "+" else -parse_time(text[1:]))
    else:
        seconds = parse_time(text)
    seconds = max(0.0, seconds)
    pick(cfg).seek(seconds)
    invalidate()
    return "Jumped to %s" % fmt_time(seconds)


def set_volume(cfg: dict, level=None, delta=None) -> str:
    if level is None and delta is None:
        raise PlayerError("Give a volume from 0 to 100, or a change like +10.")
    if level is None:
        base = fresh(cfg).get("volume")
        if base is None:
            raise PlayerError("I cannot read the current volume to change it by an amount.")
        level = base + int(delta)
    level = max(0, min(100, int(level)))
    pick(cfg).set_volume(level)
    rt = state.load_runtime()
    if rt.pop("ducked", None) is not None:  # a volume the user sets by hand is the one to keep
        state.save_runtime(rt)
    invalidate()
    return "Volume %d" % level


def volume_arg(cfg: dict, text) -> str:
    text = str(text).strip()
    try:
        if text[:1] in "+-":
            return set_volume(cfg, delta=int(text))
        return set_volume(cfg, level=int(text))
    except ValueError:
        raise PlayerError('"%s" is not a volume. Use 0 to 100, or +10 / -10.' % text)


# -------------------------------------------------------------------- display

def set_display(cfg: dict, **parts) -> str:
    changed = False
    for name in state.PARTS:
        if parts.get(name) is not None:
            cfg[name] = bool(parts[name])
            changed = True
    if changed:
        state.save_config(cfg)
    return state.readout(cfg)


def show_hide(cfg: dict, visible: bool, names) -> str:
    names = [n.lower() for n in names] or ["all"]
    unknown = [n for n in names if n not in state.PARTS and n != "all"]
    if unknown:
        raise PlayerError('I can show or hide track, time, volume or all, not "%s".' % unknown[0])
    chosen = state.PARTS if "all" in names else names
    return set_display(cfg, **{n: visible for n in chosen})


def set_rows(cfg: dict, rows) -> str:
    try:
        rows = int(rows)
    except (TypeError, ValueError):
        rows = 0
    if rows not in (1, 2, 3):
        raise PlayerError("Rows can be 1, 2 or 3.")
    cfg["rows"] = rows
    if rows != 1:
        cfg["shared"] = False
    state.save_config(cfg)
    return "Status line: %d row%s" % (rows, "" if rows == 1 else "s")


def set_band(cfg: dict, mode) -> str:
    """on/off: draw the band above the prompt or not. min/max: one slim row, or all of it."""
    mode = str(mode or "").lower()
    if mode in ("on", "off"):
        cfg["band"] = mode == "on"
    elif mode in ("min", "mini", "minimize", "minimise"):
        cfg["mini"] = True
    elif mode in ("max", "expand", "full"):
        cfg["mini"] = False
    else:
        raise PlayerError("Band can be on, off, min or max.")
    state.save_config(cfg)
    if not cfg["band"]:
        return "Band above the prompt: off"
    return "Band above the prompt: %s" % ("minimised" if cfg["mini"] else "on")


def set_shared(cfg: dict, on: bool) -> str:
    cfg["shared"] = bool(on)
    if on:
        cfg["rows"] = 1
    state.save_config(cfg)
    return "Shared row %s" % ("on: one row, after your existing status line" if on else "off")


def set_source(cfg: dict, name: str = "") -> str:
    name = (name or "").strip().lower()
    note = ""
    if name in ("ytmusic", "soundcloud", "youtube", "browser"):
        note = " (YouTube Music and SoundCloud are both reached as whatever the Mac is playing)"
        name = "system"
    if name:
        if name not in ("auto", "spotify", "system"):
            raise PlayerError("Sources are auto, spotify or system.")
        cfg["source"] = name
        state.save_config(cfg)
        invalidate()
    now = current(cfg)
    playing = now.get("source_name") if now.get("state") in ("playing", "paused") else "nothing"
    return "Source: %s%s · now playing from: %s" % (cfg["source"], note, playing)


# ----------------------------------------------------------------------- duck

DUCK_FACTOR = 0.3


def duck(cfg: dict) -> str:
    """Lower the volume while Claude waits for an answer. Safe to call repeatedly."""
    if not cfg.get("duck"):
        return "Ducking is off."
    rt = state.load_runtime()
    if rt.get("ducked"):
        return "Already ducked."
    now = current(cfg, max_age=1.0)
    if now.get("state") != "playing" or now.get("volume") is None:
        return "Nothing to duck."
    original = int(now["volume"])
    lowered = max(5, int(round(original * DUCK_FACTOR))) if original > 5 else original
    pick(cfg).set_volume(lowered)
    rt = state.load_runtime()
    rt["ducked"] = {"volume": original, "at": time.time()}
    rt.pop("now", None)
    state.save_runtime(rt)
    return "Ducked to %d" % lowered


def unduck(cfg: dict) -> str:
    rt = state.load_runtime()
    ducked = rt.get("ducked")
    if not ducked:
        return "Not ducked."
    rt.pop("ducked", None)
    rt.pop("now", None)
    state.save_runtime(rt)  # clear first: a failed restore must not leave us stuck
    pick(cfg).set_volume(int(ducked["volume"]))
    return "Volume back to %d" % int(ducked["volume"])


def set_duck(cfg: dict, on: bool) -> str:
    cfg["duck"] = bool(on)
    state.save_config(cfg)
    if not on:
        try:
            unduck(cfg)
        except PlayerError:
            pass
    return "Ducking %s" % ("on" if on else "off")


def is_ducked() -> bool:
    return bool(state.load_runtime().get("ducked"))
