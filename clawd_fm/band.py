"""The same picture as the status line, as data, for the band above the prompt.

`clawd-fm band` prints one JSON object. The mod in hooks/band.tsx draws it: the
text runs as they are (a terminal), or the pixel grid as a small vector picture
(the desktop app). Layout and wording stay in render.py, so the band and the
status line cannot drift apart.
"""
from __future__ import annotations

import re

from . import actions, render, sprite
from .players import source_info
from .sprite import CLAY, DARK, IVORY, Paint

SGR_RE = re.compile(r"\x1b\[([0-9;]*)m")
EYE_ROW = 2  # the pixel row the eyes are on, in every variant of the beast


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(rgb)


def runs(line: str):
    """A line of truecolor ANSI -> [{t, fg?, bg?, dim?, bold?}], adjacent equals merged."""
    out, style, pos = [], {}, 0

    def emit(text):
        if not text:
            return
        if out and {k: v for k, v in out[-1].items() if k != "t"} == style:
            out[-1]["t"] += text
        else:
            out.append(dict(style, t=text))

    for m in SGR_RE.finditer(line):
        emit(line[pos:m.start()])
        pos = m.end()
        codes = [int(c) for c in m.group(1).split(";") if c] or [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0:
                style = {}
            elif c == 1:
                style = dict(style, bold=True)
            elif c == 2:
                style = dict(style, dim=True)
            elif c in (38, 48) and codes[i + 1:i + 2] == [2] and len(codes) >= i + 5:
                style = dict(style, **{"fg" if c == 38 else "bg": _hex(codes[i + 2:i + 5])})
                i += 4
            i += 1
    emit(line[pos:])
    return out


def split(line_runs, columns: int):
    """Cut runs after `columns` screen columns: (the art, the text beside it)."""
    art, text, used = [], [], 0
    for run in line_runs:
        if used >= columns:
            text.append(run)
            continue
        head = ""
        for n, ch in enumerate(run["t"]):
            if used >= columns:
                text.append(dict(run, t=run["t"][n:]))
                break
            head += ch
            used += render.char_width(ch)
        if head:
            art.append(dict(run, t=head))
    while text and not text[0]["t"].strip() and "bg" not in text[0]:
        text.pop(0)  # the gap between the beast and the words is the layout's job
    if text and "bg" not in text[0]:
        text[0] = dict(text[0], t=text[0]["t"].lstrip())
    return art, text


def data(cfg: dict, now: dict, columns: int = 100, sec: int = 0, ducked: bool = False) -> dict:
    cfg = dict(cfg, shared=False)  # a band is its own row: there is nothing to share it with
    mini = bool(cfg.get("mini", False))
    show = {"track": bool(cfg["track"]), "time": bool(cfg["time"]), "volume": bool(cfg["volume"])}
    if not cfg.get("band", True):  # switched off: the mod draws nothing for an empty picture
        return {"active": False, "playing": False, "ducked": False, "rows": [], "pixels": [], "palette": {},
                "alt": "", "show": show, "size": cfg.get("rows", 3), "mini": mini}
    if mini:  # minimised: the small head and the track, whatever the full band is set to
        cfg = dict(cfg, rows=1, time=False, volume=False)
    rows = cfg.get("rows", 3)
    active = now.get("state") in ("playing", "paused")
    playing = now.get("state") == "playing"
    source = source_info(now.get("source")) if active else source_info("system")
    lifted = ducked and active
    paint = Paint("truecolor")
    lines = render.render(cfg, now, info="", columns=columns, sec=sec, paint=paint, ducked=ducked)
    if rows == 1:
        art_columns = sprite.small_head(source["cup"], paint, eye=cfg.get("eye", "▪"),
                                        idle=not active, lifted=lifted)[1]
    else:
        art_columns = render.SPRITE_COLUMNS
    out_rows = []
    for line in lines:
        art, text = split(runs(line), art_columns)
        out_rows.append({"art": art, "text": text})

    # The pixel grid, for a surface that can draw a picture. One row of text is too
    # short for the whole beast, so it gets the head-and-arms crop at a smaller scale.
    pixels = sprite.pixel_rows(3 if rows == 3 else 2, step=playing and sec % 2 == 1 and rows == 3,
                               lifted=lifted, idle=not active)
    pixels = [
        row if y != EYE_ROW else "".join("e" if ch == "." and 2 <= x <= 13 else ch for x, ch in enumerate(row))
        for y, row in enumerate(pixels)
    ]
    return {
        "active": active,
        "playing": playing,
        "ducked": bool(lifted),
        "rows": out_rows,
        "pixels": pixels,
        "palette": {"B": _hex(CLAY), "i": _hex(IVORY), "a": _hex(source["cup"]), "e": _hex(DARK)},
        "alt": actions.describe(now) if active else (now.get("message") or "Nothing is playing."),
        "show": show,
        "size": rows,
        "mini": mini,
    }
