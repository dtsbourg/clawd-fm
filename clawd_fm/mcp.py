"""A small MCP server: newline-delimited JSON-RPC 2.0 on stdin/stdout.

Hand-written so the plugin needs nothing installed. Only protocol messages go
to stdout; anything else would corrupt the stream.
"""
from __future__ import annotations

import json
import sys

from . import __version__, actions, state
from .players import PlayerError

KNOWN_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
FALLBACK_VERSION = "2025-06-18"


def _tool(name, description, properties=None, required=()):
    schema = {"type": "object", "properties": properties or {}}
    if required:
        schema["required"] = list(required)
    return {"name": name, "description": description, "inputSchema": schema}


TOOLS = [
    _tool("now_playing", "What is playing right now: track, artist, position, source and volume."),
    _tool("play",
          "Start playback. With no target, resumes. A target is a Spotify link or URI "
          "(spotify:track:..., https://open.spotify.com/...), or a YouTube Music or SoundCloud link, "
          "which opens in the browser. Free-text search only works for Spotify and only if the user "
          "has set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET; otherwise find a link first.",
          {"target": {"type": "string", "description": "Link, Spotify URI, or search words."}}),
    _tool("pause", "Pause playback."),
    _tool("resume", "Carry on where playback left off."),
    _tool("next", "Skip to the next track."),
    _tool("previous", "Go back to the previous track."),
    _tool("seek", "Jump within the current track.",
          {"to": {"type": "string", "description": "Seconds or m:ss, or a relative jump like +15 or -15."}},
          required=("to",)),
    _tool("set_volume", "Set the volume to a level (0-100) or nudge it by a delta. Give one of the two.",
          {"level": {"type": "integer", "minimum": 0, "maximum": 100},
           "delta": {"type": "integer", "description": "Change, e.g. -10 for a bit quieter."}}),
    _tool("set_source",
          "Choose which player commands address: auto (default), spotify (the desktop app), or system "
          "(whatever the Mac is playing, which is how YouTube Music and SoundCloud in a browser are reached).",
          {"name": {"type": "string", "enum": ["auto", "spotify", "system"]}}, required=("name",)),
    _tool("set_display",
          "Show or hide parts of the status line readout. Omitted parts stay as they are. "
          "rows sets its height (3 whole beast, 2 head and arms, 1 small head). "
          "band is for the band above the prompt: off hides it, min makes it one slim row.",
          {"track": {"type": "boolean"}, "time": {"type": "boolean"}, "volume": {"type": "boolean"},
           "rows": {"type": "integer", "enum": [1, 2, 3]},
           "band": {"type": "string", "enum": ["on", "off", "min", "max"]}}),
]


def call_tool(name: str, args: dict) -> str:
    cfg = state.load_config()
    if name == "now_playing":
        return actions.now_playing(cfg)
    if name == "play":
        return actions.play(cfg, str(args.get("target") or ""))
    if name == "pause":
        return actions.pause(cfg)
    if name == "resume":
        return actions.resume(cfg)
    if name == "next":
        return actions.next_track(cfg)
    if name == "previous":
        return actions.previous_track(cfg)
    if name == "seek":
        if args.get("to") in (None, ""):
            raise PlayerError("seek needs 'to': seconds, m:ss, or +15 / -15.")
        return actions.seek(cfg, args["to"])
    if name == "set_volume":
        return actions.set_volume(cfg, level=args.get("level"), delta=args.get("delta"))
    if name == "set_source":
        return actions.set_source(cfg, str(args.get("name") or ""))
    if name == "set_display":
        lines = []
        if args.get("rows") is not None:
            lines.append(actions.set_rows(cfg, args["rows"]))
        if args.get("band") is not None:
            lines.append(actions.set_band(cfg, args["band"]))
        lines.append(actions.set_display(cfg, track=args.get("track"), time=args.get("time"),
                                         volume=args.get("volume")))
        return " · ".join(lines)
    raise KeyError(name)


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle(msg):
    """One incoming message -> the reply, or None when no reply is due."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
    method, msg_id = msg.get("method"), msg.get("id")
    if method is None:
        return None  # a response to something we never asked: ignore
    if "id" not in msg:
        return None  # notifications (notifications/initialized, cancelled...) get no reply
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return _result(msg_id, {
            "protocolVersion": wanted if wanted in KNOWN_VERSIONS else FALLBACK_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "clawd-fm", "version": __version__},
        })
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if name not in {t["name"] for t in TOOLS}:
            return _error(msg_id, -32602, "Unknown tool: %s" % name)
        try:
            text, failed = call_tool(name, args), False
        except PlayerError as e:
            text, failed = str(e), True
        except Exception as e:
            text, failed = "clawd-fm hit a problem (%s)." % type(e).__name__, True
        return _result(msg_id, {"content": [{"type": "text", "text": text}], "isError": failed})
    return _error(msg_id, -32601, "Method not found: %s" % method)


def serve(stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = _error(None, -32700, "Parse error")
        else:
            reply = handle(msg)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
