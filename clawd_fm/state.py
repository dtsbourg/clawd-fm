"""Config and runtime state, kept as two small JSON files.

Everything lives in one fixed folder (~/.config/clawd-fm) on purpose: the status
line, the MCP server, the hooks and the slash command are four separate
processes started by Claude Code in different ways, and only some of them are
given CLAUDE_PLUGIN_DATA. A fixed folder is the only place all four agree on.
"""
from __future__ import annotations

import json
import os

DEFAULTS = {
    "track": True,      # show "♪ Title · Artist"
    "time": True,       # show elapsed, bar and duration
    "volume": True,     # show the volume meter
    "rows": 3,          # 3 = whole beast, 2 = head and arms, 1 = small head
    "shared": False,    # one row, after the existing status line content
    "source": "auto",   # auto | spotify | system
    "duck": True,       # lower the volume while Claude waits for an answer
    "wrap": "",         # shell command whose first output line is kept as a row
    "eye": "▪",    # eye glyph of the one-row head
    "color": "auto",    # auto | truecolor | 256 | none
    "band": True,       # draw the band above the prompt (the mod), where one is loaded
    "mini": False,      # that band minimised: small head, the track, one button
}

PARTS = ("track", "time", "volume")


def home() -> str:
    return os.environ.get("CLAWD_FM_HOME") or os.path.join(
        os.path.expanduser("~"), ".config", "clawd-fm"
    )


def _path(name: str) -> str:
    return os.path.join(home(), name)


def _read(name: str) -> dict:
    try:
        with open(_path(name), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, data: dict) -> None:
    os.makedirs(home(), exist_ok=True)
    tmp = "%s.%d.tmp" % (_path(name), os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, _path(name))


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    for key, value in _read("config.json").items():
        if key in DEFAULTS and isinstance(value, type(DEFAULTS[key])):
            cfg[key] = value
    if cfg["rows"] not in (1, 2, 3):
        cfg["rows"] = DEFAULTS["rows"]
    if cfg["source"] not in ("auto", "spotify", "system"):
        cfg["source"] = "auto"
    if cfg["color"] not in ("auto", "truecolor", "256", "none"):
        cfg["color"] = "auto"
    if not cfg["eye"] or len(cfg["eye"]) != 1:
        cfg["eye"] = DEFAULTS["eye"]
    return cfg


def save_config(cfg: dict) -> None:
    _write("config.json", {k: cfg[k] for k in DEFAULTS if k in cfg})


def load_runtime() -> dict:
    return _read("runtime.json")


def save_runtime(rt: dict) -> None:
    _write("runtime.json", rt)


def readout(cfg: dict) -> str:
    return " · ".join("%s %s" % (p, "on" if cfg[p] else "off") for p in PARTS)
