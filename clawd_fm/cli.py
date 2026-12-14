"""The clawd-fm command line. `clawd-fm help` lists everything."""
from __future__ import annotations

import os
import sys
import time

from . import __version__, actions, state
from .players import PlayerError

USAGE = """clawd-fm %s: headphones for the Claude Code beast

  clawd-fm                     what is playing
  clawd-fm play [link|words]   play a Spotify link or URI, open a YouTube Music or
                               SoundCloud link, or resume when given nothing
  clawd-fm pause | resume | toggle | next | prev
  clawd-fm seek 1:30 | +15 | -15
  clawd-fm vol 60 | +10 | -10
  clawd-fm show|hide track|time|volume|all
  clawd-fm rows 3|2|1          how tall the status line is
  clawd-fm shared on|off       one row, after your existing status line
  clawd-fm source [auto|spotify|system]
  clawd-fm duck on|off         lower the volume while Claude waits for you
  clawd-fm wrap <command>|off  keep your existing status line command as the info row
  clawd-fm demo [--live N]     draw every layout with a pretend player

  clawd-fm statusline          for Claude Code's statusLine setting
  clawd-fm band on|off         show or hide the band above the prompt (desktop app, terminal)
  clawd-fm band min|max        minimise that band to one slim row, or bring it all back
  clawd-fm band                the same picture as JSON, for that band
  clawd-fm mcp                 MCP server on stdio
""" % __version__


def _on_off(args, what: str) -> bool:
    word = (args[0].lower() if args else "")
    if word in ("on", "yes", "true", "1"):
        return True
    if word in ("off", "no", "false", "0"):
        return False
    raise PlayerError("Say '%s on' or '%s off'." % (what, what))


def run(argv) -> str:
    """One command -> one line of text. Raises PlayerError for anything the user can fix."""
    cfg = state.load_config()
    cmd = argv[0].lower() if argv else "now"
    args = argv[1:]
    if cmd in ("now", "status", "np"):
        return actions.now_playing(cfg)
    if cmd == "play":
        return actions.play(cfg, " ".join(args))
    if cmd == "pause":
        return actions.pause(cfg)
    if cmd == "resume":
        return actions.resume(cfg)
    if cmd == "toggle":
        return actions.toggle(cfg)
    if cmd in ("next", "skip"):
        return actions.next_track(cfg)
    if cmd in ("prev", "previous", "back"):
        return actions.previous_track(cfg)
    if cmd == "seek":
        if not args:
            raise PlayerError("Seek to where? For example: seek 1:30, seek +15.")
        return actions.seek(cfg, args[0])
    if cmd in ("vol", "volume"):
        if not args:
            now = actions.fresh(cfg)
            return "Volume %s" % (now.get("volume") if now.get("volume") is not None else "unknown")
        return actions.volume_arg(cfg, "".join(args))
    if cmd in ("show", "hide"):
        return actions.show_hide(cfg, cmd == "show", args)
    if cmd == "rows":
        return actions.set_rows(cfg, args[0] if args else "")
    if cmd == "shared":
        return actions.set_shared(cfg, _on_off(args, "shared"))
    if cmd == "source":
        return actions.set_source(cfg, args[0] if args else "")
    if cmd == "wrap":
        if not args:
            return "Wrapping: %s" % (cfg["wrap"] or "nothing (the built-in model / folder / branch / context row)")
        cfg["wrap"] = "" if args[0].lower() in ("off", "none") and len(args) == 1 else " ".join(args)
        state.save_config(cfg)
        return "Wrapping: %s" % (cfg["wrap"] or "nothing (the built-in model / folder / branch / context row)")
    if cmd == "duck":
        if args:
            return actions.set_duck(cfg, _on_off(args, "duck"))
        return actions.duck(cfg)
    if cmd == "unduck":
        return actions.unduck(cfg)
    if cmd in ("help", "-h", "--help"):
        return USAGE.rstrip()
    if cmd in ("version", "--version"):
        return __version__
    raise PlayerError('I do not know "%s". Try: clawd-fm help' % cmd)


def statusline() -> int:
    """Print the status line. Must always print something and never raise."""
    try:
        import json
        from . import render
        raw = "" if sys.stdin.isatty() else sys.stdin.read()
        try:
            session = json.loads(raw) if raw.strip() else {}
        except ValueError:
            session = {}
        if not isinstance(session, dict):
            session = {}
        cfg = state.load_config()
        now = actions.current(cfg)
        info = render.wrapped_info(cfg["wrap"], raw) if cfg.get("wrap") else render.default_info(session)
        try:
            columns = int(os.environ.get("COLUMNS") or 0)
        except ValueError:
            columns = 0
        if columns <= 0:
            import shutil
            columns = shutil.get_terminal_size((120, 24)).columns
        paint = render.Paint(render.colour_mode(cfg))
        lines = render.render(cfg, now, info=info, columns=columns, sec=int(time.time()),
                              paint=paint, ducked=actions.is_ducked())
        sys.stdout.write("\n".join(lines) + "\n")
    except Exception as e:  # a broken status line would blank the whole row in Claude Code
        sys.stdout.write("clawd-fm: %s\n" % type(e).__name__)
    return 0


def band(args) -> int:
    """One JSON object for the band above the prompt. Like statusline: always prints."""
    import json
    if args and not args[0].startswith("-"):
        try:
            sys.stdout.write(actions.set_band(state.load_config(), args[0]) + "\n")
        except actions.PlayerError as e:
            sys.stdout.write("%s\n" % e)
        return 0
    try:
        from . import band as band_module
        columns = 100
        if "--columns" in args:
            try:
                columns = int(args[args.index("--columns") + 1])
            except (ValueError, IndexError):
                pass
        cfg = state.load_config()
        out = band_module.data(cfg, actions.current(cfg), columns=max(40, min(columns, 240)),
                               sec=int(time.time()), ducked=actions.is_ducked())
    except Exception as e:
        out = {"active": False, "playing": False, "ducked": False, "rows": [], "pixels": [], "palette": {},
               "alt": "clawd-fm: %s" % type(e).__name__, "show": {"track": True, "time": True, "volume": True},
               "size": 1, "mini": False}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


def demo(args) -> int:
    """Every layout, drawn from pretend data. Nothing is played and no app is touched."""
    from . import render
    from .players import fake
    live = 0
    if "--live" in args:
        i = args.index("--live")
        try:
            live = int(args[i + 1]) if len(args) > i + 1 else 20
        except ValueError:
            live = 20
    base = state.load_config()
    paint = render.Paint(render.colour_mode(base))
    info = "Opus · api · main · 38% context"
    try:
        columns = int(os.environ.get("COLUMNS") or 0) or __import__("shutil").get_terminal_size((120, 24)).columns
    except ValueError:
        columns = 120

    def cfg(**over):
        c = dict(state.DEFAULTS, eye=base["eye"])
        c.update(over)
        return c

    def scenes(sec: int, offset: float):
        p = 102.0 + offset
        return [
            ("Three rows · Spotify", cfg(), fake.snapshot(0, position=p), False),
            ("Three rows · YouTube Music", cfg(), fake.snapshot(1, position=40.0 + offset), False),
            ("Three rows · SoundCloud, clock hidden", cfg(time=False), fake.snapshot(2, position=p, volume=60), False),
            ("Three rows · paused", cfg(), fake.snapshot(0, "paused", 102.0), False),
            ("Three rows · heads-up: Claude is waiting, volume ducked", cfg(), fake.snapshot(0, position=p, volume=24), True),
            ("Three rows · nothing playing", cfg(), {"state": "closed", "source": "spotify"}, False),
            ("Two rows", cfg(rows=2), fake.snapshot(0, position=p), False),
            ("One row", cfg(rows=1), fake.snapshot(0, position=p), False),
            ("One row, shared with your existing status line", cfg(rows=1, shared=True), fake.snapshot(0, position=p), False),
            ("Everything hidden: just the bars", cfg(track=False, time=False, volume=False), fake.snapshot(0, position=p), False),
        ]

    def frame(sec: int, offset: float):
        out = []
        for title, c, now, ducked in scenes(sec, offset):
            out.append(paint.dim + title + paint.reset)
            out.extend(render.render(c, now, info=info, columns=columns, sec=sec, paint=paint, ducked=ducked))
            out.append("")
        return out

    if not live:
        sys.stdout.write("\n".join(frame(0, 0.0)) + "\n")
        return 0
    # Live: redraw in place on the alternate screen, cut to the window's height so
    # nothing scrolls, then leave one still frame behind on the way out.
    import shutil
    start = time.time()
    sys.stdout.write("\x1b[?1049h\x1b[?25l")
    try:
        while True:
            elapsed = time.time() - start
            if elapsed >= live:
                break
            height = max(4, shutil.get_terminal_size((120, 40)).lines - 1)
            lines = frame(int(elapsed), elapsed)[:height]
            sys.stdout.write("\x1b[H" + "\n".join(l + "\x1b[K" for l in lines) + "\x1b[J")
            sys.stdout.flush()
            time.sleep(1.0 - (time.time() - start) % 1.0)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[?25h\x1b[?1049l")
    sys.stdout.write("\n".join(frame(0, 0.0)) + "\n")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0].lower() if argv else ""
    if cmd == "statusline":
        return statusline()
    if cmd == "mcp":
        from . import mcp
        return mcp.serve()
    if cmd == "band":
        return band(argv[1:])
    if cmd == "demo":
        return demo(argv[1:])
    quiet = cmd in ("duck", "unduck") and len(argv) == 1  # hooks: never print, never fail
    try:
        text = run(argv)
    except PlayerError as e:
        text = str(e)
    except Exception as e:
        text = "clawd-fm hit a problem (%s)." % type(e).__name__
    if not quiet:
        sys.stdout.write(text + "\n")
    return 0  # always 0: a failing command would abort the slash command it was run from
