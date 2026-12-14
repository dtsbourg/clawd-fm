"""Compose the status line: the beast on the left, the readout beside it."""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata

from . import sprite
from .actions import fmt_time
from .players import source_info
from .sprite import CLAY, IVORY, Paint

ANSI_RE = re.compile(r"\x1b\[[0-9;:?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
EQ = ("▂▅▇▃▅", "▅▃▄▇▂",
      "▃▇▂▅▆", "▆▂▅▃▇")
EQ_FLAT = "▁" * 5
GAP = "  "
SPRITE_COLUMNS = 8


def char_width(ch: str) -> int:
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def width(text: str) -> int:
    return sum(char_width(ch) for ch in ANSI_RE.sub("", text))


def clip(text: str, limit: int) -> str:
    """Plain text cut to `limit` columns, ending in an ellipsis when cut."""
    if limit <= 0:
        return ""
    if width(text) <= limit:
        return text
    out, used = [], 0
    for ch in text:
        w = char_width(ch)
        if used + w > limit - 1:
            break
        out.append(ch)
        used += w
    return "".join(out).rstrip() + "…"


def clip_ansi(text: str, limit: int, reset: str = sprite.RESET) -> str:
    """Like clip, for text that already carries escape codes (a wrapped status line)."""
    if limit <= 0:
        return ""
    if width(text) <= limit:
        return text
    out, used, i = [], 0, 0
    while i < len(text):
        m = ANSI_RE.match(text, i)
        if m:
            out.append(m.group(0))
            i = m.end()
            continue
        w = char_width(text[i])
        if used + w > limit - 1:
            break
        out.append(text[i])
        used += w
        i += 1
    return "".join(out) + "…" + reset


class Seg:
    """A run of text in one style. `fixed` runs are dropped whole rather than cut."""

    def __init__(self, text: str, style: str = "", fixed: bool = False, cols: "int | None" = None):
        self.text, self.style, self.fixed = text, style, fixed
        self.cols = width(text) if cols is None else cols


def join(segs, limit: int, paint: Paint) -> str:
    out, used = [], 0
    for seg in segs:
        room = limit - used
        if room <= 0:
            break
        if seg.cols <= room:
            text, cols = seg.text, seg.cols
        elif seg.fixed:
            break
        else:
            text = clip(seg.text, room)
            cols = width(text)
            if not text:
                break
        out.append(seg.style + text + (paint.reset if seg.style else ""))
        used += cols
        if cols < seg.cols:
            break
    return "".join(out)


def total(segs) -> int:
    return sum(s.cols for s in segs)


# ------------------------------------------------------------- the info row

def git_branch(directory: str) -> str:
    """Current branch by reading .git/HEAD: no subprocess, this runs every second."""
    try:
        path = os.path.abspath(directory)
        for _ in range(40):
            dot_git = os.path.join(path, ".git")
            if os.path.isfile(dot_git):  # worktree: "gitdir: <path>"
                with open(dot_git, "r", encoding="utf-8") as f:
                    line = f.readline().strip()
                if line.startswith("gitdir:"):
                    dot_git = os.path.normpath(os.path.join(path, line[7:].strip()))
            if os.path.isdir(dot_git):
                with open(os.path.join(dot_git, "HEAD"), "r", encoding="utf-8") as f:
                    head = f.readline().strip()
                if head.startswith("ref: refs/heads/"):
                    return head[len("ref: refs/heads/"):]
                return head[:7]
            parent = os.path.dirname(path)
            if parent == path:
                break
            path = parent
    except (OSError, UnicodeDecodeError):
        pass
    return ""


def default_info(session: dict) -> str:
    """model · folder · branch · context, from the JSON Claude Code pipes in."""
    bits = []
    model = (session.get("model") or {})
    if isinstance(model, dict) and model.get("display_name"):
        bits.append(str(model["display_name"]))
    workspace = session.get("workspace") or {}
    directory = (workspace.get("current_dir") if isinstance(workspace, dict) else None) or session.get("cwd") or ""
    if directory:
        bits.append(os.path.basename(directory.rstrip("/")) or "/")
        branch = git_branch(directory)
        if branch:
            bits.append(branch)
    context = session.get("context_window") or {}
    used = context.get("used_percentage") if isinstance(context, dict) else None
    if isinstance(used, (int, float)):
        bits.append("%d%% context" % round(used))
    return " · ".join("".join(ch for ch in b if ch.isprintable()) for b in bits)


def wrapped_info(command: str, raw_stdin: str) -> str:
    """First line of the user's existing status line command, fed the same JSON."""
    try:
        proc = subprocess.run(command, shell=True, input=raw_stdin, capture_output=True, text=True, timeout=2.0)
    except (subprocess.SubprocessError, OSError):
        return ""
    for line in proc.stdout.splitlines():
        if line.strip():
            return line.rstrip()
    return ""


# ------------------------------------------------------------------ the rows

def _palette(cup):
    return {"B": CLAY, "i": IVORY, "a": cup}


def _readout_variants(now, cfg, paint, accent, sec, long_bar: bool, with_source: bool):
    """The second row, richest first; the caller takes the first that fits."""
    playing = now["state"] == "playing"
    eq = Seg(EQ[sec % 4] if playing else EQ_FLAT, paint.fg(accent))
    pos, dur, vol = now.get("position"), now.get("duration"), now.get("volume")

    def time_segs(bar: int):
        if not cfg["time"] or pos is None:
            return []
        if not dur:
            return [Seg(GAP + fmt_time(pos), paint.dim)]
        if bar == 0:
            return [Seg(GAP + "%s / %s" % (fmt_time(pos), fmt_time(dur)), paint.dim)]
        on = max(0, min(bar, int(round(pos / dur * bar))))
        return [Seg(GAP + fmt_time(pos) + " ", paint.dim), Seg("━" * on, paint.fg(accent)),
                Seg("─" * (bar - on) + " " + fmt_time(dur), paint.dim)]

    def vol_segs(meter: bool):
        if not cfg["volume"] or vol is None:
            return []
        if not meter:
            return [Seg(GAP + "vol %d%%" % vol, paint.dim)]
        on = max(0, min(10, int(round(vol / 10.0))))
        return [Seg(GAP + "vol ", paint.dim), Seg("█" * on), Seg("░" * (10 - on) + " %d%%" % vol, paint.dim)]

    label = now.get("source_name") or source_info(now.get("source"))["name"]
    src = [Seg(GAP + label + ("" if playing else " · paused"), paint.fg(accent))] if with_source else []
    paused = [] if playing or with_source else [Seg(GAP + "paused", paint.fg(accent))]

    bars = (24, 12, 0) if long_bar else (12, 0)
    variants = []
    for bar in bars:
        for meter in ((True, False) if long_bar else (False,)):
            variants.append([eq] + time_segs(bar) + vol_segs(meter) + src + paused)
    variants.append([eq] + time_segs(0) + vol_segs(False) + paused)
    variants.append([eq] + time_segs(0) + paused)
    variants.append([eq])
    return variants


def _first_fit(variants, limit: int, paint: Paint) -> str:
    for segs in variants:
        if total(segs) <= limit:
            return join(segs, limit, paint)
    return join(variants[-1], limit, paint)


def _track(now, paint, accent, sec, limit: int, artist: bool = True) -> str:
    note = "♫" if now["state"] == "playing" and sec % 2 else "♪"
    segs = [Seg(note + " ", paint.fg(accent), fixed=True), Seg(now.get("title") or "Unknown track", paint.bold)]
    if artist and now.get("artist"):
        segs.append(Seg(" · " + now["artist"], paint.dim))
    return join(segs, limit, paint)


def render(cfg: dict, now: dict, info: str = "", columns: int = 120, sec: int = 0,
           paint: "Paint | None" = None, ducked: bool = False):
    """Lines to print. `now` is an actions.current() dict; `info` the existing status content."""
    paint = paint or Paint("truecolor")
    limit = max(20, columns - 4)  # Claude Code cuts lines that come within 4 columns of the edge
    active = now.get("state") in ("playing", "paused")
    source = source_info(now.get("source")) if active else source_info("system")
    cup, accent = source["cup"], source["text"]
    rows = 1 if cfg.get("shared") else cfg.get("rows", 3)
    idle_text = now.get("message") if now.get("state") == "error" else "nothing playing"

    if rows == 1:
        head, head_cols = sprite.small_head(cup, paint, eye=cfg.get("eye", "▪"), idle=not active,
                                            lifted=ducked and active)
        head_seg = Seg(head, fixed=True, cols=head_cols)
        if cfg.get("shared"):
            music = [Seg(" │ ", paint.dim, fixed=True), head_seg]
            if active:
                if cfg["track"]:
                    title = clip(now.get("title") or "Unknown track", 28)
                    note = "♫" if now["state"] == "playing" and sec % 2 else "♪"
                    music += [Seg(GAP + note + " ", paint.fg(accent), fixed=True), Seg(title, paint.bold, fixed=True)]
                music.append(Seg(GAP + (EQ[sec % 4] if now["state"] == "playing" else EQ_FLAT), paint.fg(accent), fixed=True))
            room = limit - total(music)
            if info and room >= 12:
                return [clip_ansi(info, room, paint.reset) + join(music, limit, paint)]
            return [join(music[1:], limit, paint)]
        if not active:
            tail = info if info and now.get("state") != "error" else paint.dim + idle_text + paint.reset
            return [head + GAP + clip_ansi(tail, limit - head_cols - 2, paint.reset)]
        room = limit - head_cols
        choices = _one_row_readouts(now, cfg, paint, accent, sec)
        if not cfg["track"]:
            return [head + _first_fit(choices, room, paint)]
        best = choices[-1]
        for choice in choices:
            if total(choice) + 14 <= room - 2:  # leave the title at least 12 columns
                best = choice
                break
        track_room = max(0, room - 2 - total(best))
        return [head + GAP + _track(now, paint, accent, sec, track_room) + join(best, room, paint)]

    lifted = ducked and active
    step = active and now["state"] == "playing" and sec % 2 == 1
    art = sprite.draw(sprite.pixel_rows(rows, step=step, lifted=lifted, idle=not active), _palette(cup), paint)
    room = limit - SPRITE_COLUMNS - len(GAP)
    texts = []
    if active:
        if cfg["track"]:
            texts.append(_track(now, paint, accent, sec, room))
        texts.append(_first_fit(_readout_variants(now, cfg, paint, accent, sec, long_bar=rows == 3, with_source=True),
                                room, paint))
        if info:
            texts.append(clip_ansi(info, room, paint.reset))
        texts = texts[:rows]
    else:
        note = paint.dim + clip(idle_text, room) + paint.reset
        texts = [""] * (rows - 1) + [clip_ansi(info, room, paint.reset) if info else note]
        if info and now.get("state") == "error":
            texts[-2] = note  # a problem the user can fix must not hide behind the info row
    texts += [""] * (rows - len(texts))
    return [(a + GAP + t) if t else a for a, t in zip(art, texts)]


def _one_row_readouts(now, cfg, paint, accent, sec):
    """Readouts for the single row: bars, 'elapsed / total', 'vol N%'. Richest first."""
    playing = now["state"] == "playing"
    eq = Seg(GAP + (EQ[sec % 4] if playing else EQ_FLAT), paint.fg(accent), fixed=True)
    pos, dur, vol = now.get("position"), now.get("duration"), now.get("volume")
    time_seg = []
    if cfg["time"] and pos is not None:
        text = "%s / %s" % (fmt_time(pos), fmt_time(dur)) if dur else fmt_time(pos)
        time_seg = [Seg(GAP + text, paint.dim, fixed=True)]
    vol_seg = [Seg(GAP + "vol %d%%" % vol, paint.dim, fixed=True)] if cfg["volume"] and vol is not None else []
    paused = [] if playing else [Seg(GAP + "paused", paint.fg(accent), fixed=True)]
    return [[eq] + time_seg + vol_seg + paused, [eq] + time_seg + paused, [eq] + paused, [eq]]


def colour_mode(cfg: dict, env=None) -> str:
    env = os.environ if env is None else env
    if cfg.get("color", "auto") != "auto":
        return cfg["color"]
    if env.get("NO_COLOR"):
        return "none"
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return "truecolor"
    return "256"
