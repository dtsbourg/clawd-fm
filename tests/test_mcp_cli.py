import json
import os
import subprocess
import sys
import tempfile
import unittest

from clawd_fm import mcp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin", "clawd-fm")


class Subprocess(unittest.TestCase):
    """Runs the real launcher, as Claude Code would, against the pretend player."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, CLAWD_FM_HOME=self._tmp.name, CLAWD_FM_FAKE="1", COLUMNS="120", NO_COLOR="1")

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args, stdin=""):
        proc = subprocess.run([sys.executable, BIN] + list(args), input=stdin, capture_output=True,
                              text=True, env=self.env, timeout=20)
        return proc


class Handshake(unittest.TestCase):
    def test_initialize_echoes_a_known_version(self):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-03-26", "capabilities": {}}})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(reply["result"]["serverInfo"]["name"], "clawd-fm")
        self.assertIn("tools", reply["result"]["capabilities"])

    def test_initialize_answers_an_unknown_version_with_one_it_speaks(self):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2999-01-01"}})
        self.assertEqual(reply["result"]["protocolVersion"], mcp.FALLBACK_VERSION)

    def test_notifications_get_no_reply(self):
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {}}))

    def test_ping_and_unknown_method(self):
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 7, "method": "ping"})["result"], {})
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 8, "method": "resources/list"})["error"]["code"], -32601)

    def test_tool_list(self):
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([t["name"] for t in tools],
                         ["now_playing", "play", "pause", "resume", "next", "previous", "seek",
                          "set_volume", "set_source", "set_display"])
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])


class McpOverStdio(Subprocess):
    def talk(self, *messages):
        stdin = "".join(json.dumps(m) + "\n" for m in messages)
        proc = self.run_cli("mcp", stdin=stdin)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]  # every stdout line must be JSON

    def test_a_whole_session(self):
        replies = self.talk(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "now_playing", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "set_volume", "arguments": {"level": 60}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "set_display", "arguments": {"time": False, "rows": 2}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "play", "arguments": {"target": "https://soundcloud.com/x/y"}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "seek", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "eject", "arguments": {}}},
        )
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5, 6, 7])  # nothing for the notification
        text = lambda r: r["result"]["content"][0]["text"]
        self.assertIn("Slow Build · Harbor Lights", text(replies[1]))
        self.assertFalse(replies[1]["result"]["isError"])
        self.assertEqual(text(replies[2]), "Volume 60")
        self.assertEqual(text(replies[3]), "Status line: 2 rows · track on · time off · volume on")
        self.assertEqual(text(replies[4]), "Playing Rebase (Dub Mix) by Tidewater on SoundCloud")
        self.assertTrue(replies[5]["result"]["isError"])
        self.assertEqual(replies[6]["error"]["code"], -32602)

    def test_garbage_in_gets_a_parse_error_not_a_crash(self):
        proc = self.run_cli("mcp", stdin="not json\n" + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n")
        lines = [json.loads(l) for l in proc.stdout.splitlines()]
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1]["result"], {})


class Cli(Subprocess):
    def test_commands_print_one_line_and_exit_zero(self):
        for args, expected in (
            ((), "Slow Build · Harbor Lights · 1:42 of 4:12 · Spotify · volume 80"),
            (("hide", "time", "volume"), "track on · time off · volume off"),
            (("show", "all"), "track on · time on · volume on"),
            (("vol", "-20"), "Volume 60"),
            (("rows", "2"), "Status line: 2 rows"),
            (("pause",), "Paused at 1:42"),
        ):
            proc = self.run_cli(*args)
            self.assertEqual((proc.returncode, proc.stdout.strip()), (0, expected), args)

    def test_mistakes_exit_zero_with_a_readable_message(self):
        for args in (("bogus",), ("rows", "9"), ("vol", "loud"), ("seek",), ("hide", "lyrics"), ("shared",)):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 0, args)   # a non-zero exit would abort the slash command
            self.assertTrue(proc.stdout.strip(), args)
            self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_hook_commands_are_silent(self):
        for args in (("duck",), ("duck",), ("unduck",), ("unduck",)):
            proc = self.run_cli(*args, stdin='{"hook_event_name":"Notification"}')
            self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))
        self.assertEqual(self.run_cli("vol").stdout.strip(), "Volume 80")

    def test_statusline_reads_session_json(self):
        session = json.dumps({"model": {"display_name": "Opus"}, "workspace": {"current_dir": "/tmp/api"},
                              "context_window": {"used_percentage": 38}})
        proc = self.run_cli("statusline", stdin=session)
        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("Slow Build", lines[0])
        self.assertIn("Opus · api · 38% context", lines[2])

    def test_statusline_survives_bad_input_and_follows_rows(self):
        self.run_cli("rows", "1")
        for stdin in ("", "not json", "[1,2]"):
            proc = self.run_cli("statusline", stdin=stdin)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(len(proc.stdout.splitlines()), 1)
            self.assertIn("Slow Build", proc.stdout)

    def test_wrap_keeps_an_existing_status_line_as_the_info_row(self):
        self.assertEqual(self.run_cli("wrap", "echo", "my old line").stdout.strip(), "Wrapping: echo my old line")
        self.assertTrue(self.run_cli("statusline", stdin="{}").stdout.splitlines()[2].endswith("  my old line"))
        self.assertIn("nothing", self.run_cli("wrap", "off").stdout)

    def test_demo_draws_every_layout(self):
        proc = self.run_cli("demo")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for title in ("Three rows", "Two rows", "One row", "shared", "nothing playing", "heads-up"):
            self.assertIn(title, proc.stdout)


class PluginFiles(unittest.TestCase):
    def load(self, *path):
        with open(os.path.join(ROOT, *path), "r", encoding="utf-8") as f:
            return json.load(f)

    def test_manifest_and_mcp_config(self):
        self.assertEqual(self.load(".claude-plugin", "plugin.json")["name"], "clawd-fm")
        server = self.load(".mcp.json")["mcpServers"]["clawd-fm"]
        self.assertEqual(server["command"], "${CLAUDE_PLUGIN_ROOT}/bin/clawd-fm")
        self.assertEqual(server["args"], ["mcp"])

    def test_hooks_call_the_launcher_by_plugin_path(self):
        hooks = self.load("hooks", "hooks.json")["hooks"]
        self.assertIn("duck", hooks["Notification"][0]["hooks"][0]["command"])
        for event in ("UserPromptSubmit", "PostToolUse", "Stop", "SessionEnd"):
            command = hooks[event][0]["hooks"][0]["command"]
            self.assertIn("${CLAUDE_PLUGIN_ROOT}/bin/clawd-fm", command)
            self.assertTrue(command.endswith(" unduck"))

    def test_launcher_is_executable(self):
        self.assertTrue(os.access(BIN, os.X_OK))


if __name__ == "__main__":
    unittest.main()
