# Clawd FM

Headphones for the Claude Code beast. Clawd FM draws the little clay creature in
Claude Code's status line wearing pixel headphones, shows what is playing next to
it, and lets you (or Claude) control the music.

```
▄▀▀▀▀▀▀▄  ♪ Slow Build · Harbor Lights
▀█▟██▙█▀  ▂▅▇▃▅  1:42 ━━━━━━━━━━────────────── 4:12  vol ████████░░ 80%  Spotify
 ▜▜▀▀▛▛   Opus · api · main · 38% context
```

The ear cups take the colour of the source: green for Spotify, red for YouTube
Music, orange for SoundCloud, ivory for anything else.

In a terminal, as Claude Code's status line:

![The beast with orange headphones in a terminal, next to a SoundCloud track, a clock and a volume readout](docs/status-line.gif)

In the desktop app, as a band above the prompt (an illustration drawn from the
plugin's real output, not a screen recording):

![The band above the prompt: at rest, with its settings on hover, then minimised](docs/band.gif)

It is a Claude Code plugin with four parts:

- a **status line** command that draws the beast and the readout,
- an **MCP server** so Claude can see and change what is playing,
- a **slash command**, `/clawd-fm:fm`, for doing the same by hand.
- a **mod** that draws the same thing in a band above the prompt, for the
  desktop app, which shows no status line.

Python standard library only. It runs on the Python that ships with macOS
(3.9), with nothing to install. macOS only.

## Install

1. Install the plugin. At the prompt of a Claude Code session in a terminal:

   ```
   /plugin install clawd-fm --marketplace dtsbourg/clawd-fm
   ```

   Answer `y` to add the marketplace, then pick a scope (user is the usual
   one). Or from a shell:

   ```bash
   claude plugin install clawd-fm --marketplace dtsbourg/clawd-fm
   ```

   In the desktop app, where `/plugin` does not run: click **+** next to the
   prompt box, then **Plugins**, **Add marketplace** with `dtsbourg/clawd-fm`,
   then **Add plugin**.

   That gives you the band above the prompt, the MCP server, `/clawd-fm:fm`
   and the volume-ducking hooks, in the terminal and in the desktop app. If
   the band is all you want, you are done; steps 2 to 4 are optional.

2. Optional: the status line. A plugin cannot set this for you, so clone the
   repository and add the block to `~/.claude/settings.json` yourself, with
   the real path:

   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "/path/to/clawd-fm/bin/clawd-fm statusline",
       "refreshInterval": 1
     }
   }
   ```

   `refreshInterval: 1` redraws once a second, which is what moves the clock, the
   bars and the feet. Already have a status line? Keep it as the info row:

   ```bash
   clawd-fm wrap 'your existing status line command'
   ```

3. The first time Clawd FM talks to Spotify, and the first time it looks at
   your browser's tabs, macOS asks whether your terminal may control that app.
   Say yes, or change it later under System Settings → Privacy & Security →
   Automation.

4. Optional, for YouTube Music, SoundCloud and anything else that plays in a
   browser or another app:

   ```bash
   brew install media-control
   ```

   Without it, Clawd FM only sees the Spotify desktop app.

### In the desktop app: the band above the prompt

The desktop app's Code tab does not draw a status line. There, and in the
terminal too, the plugin's mod (`hooks/band.tsx`) draws the beast in the band
directly above the prompt, with the same readout and the same show/hide
settings, plus buttons: Pause/Play, Next, and one each for Track, Time and
Volume. The desktop app gets the beast as a small picture; a terminal gets the
same block characters as the status line.

The band comes with the plugin, so installing it as above is enough. To run it
from a clone while changing it, `claude --plugin-dir /path/to/clawd-fm` loads
it in a terminal; for sessions the desktop app starts, name the folder in the
`env` block of `~/.claude/settings.json`:

```json
{
  "env": { "CLAUDE_CODE_PLUGIN_DIRS": "/path/to/clawd-fm" }
}
```

That loads the whole plugin (band, MCP server, slash command, ducking) in
every new session. If you use both the status line and the band in a terminal
you will see the beast twice: `clawd-fm band off` hides the band, `band on`
brings it back.

In the desktop app play/pause and next are small symbol buttons, and the
Track, Time, Volume and Minimize buttons only appear while the pointer is over
the band.

The band has a **Minimize** button at its right end. Minimised, it is one slim
row: the small head, the track, and **Expand**. The choice is kept with the
other settings, and `clawd-fm band min` / `band max` do the same from a
prompt. A terminal also has the engine's own `[-]` beside the band, which
collapses it until you open it again.

To see every layout without touching any player:

```bash
bin/clawd-fm demo
```

`bin/clawd-fm demo --live 20` animates it for 20 seconds.

## Commands

Inside Claude Code these are `/clawd-fm:fm <command>`; in a shell,
`bin/clawd-fm <command>`.

| Command | What it does |
| --- | --- |
| *(nothing)* | What is playing |
| `play` | Resume |
| `play <link>` | Play a Spotify link or URI; open a YouTube Music or SoundCloud link in the browser |
| `pause`, `resume`, `toggle`, `next`, `prev` | The usual |
| `seek 1:30`, `seek +15`, `seek -15` | Jump within the track |
| `vol 60`, `vol +10`, `vol -10` | Volume |
| `show track\|time\|volume\|all`, `hide …` | Show or hide parts of the readout. Hiding everything leaves the bars |
| `rows 3\|2\|1` | Whole beast, head and arms, or a small head on one row |
| `shared on\|off` | One row: your existing status content first, then the head and the track |
| `source auto\|spotify\|system` | Which player commands address |
| `duck on\|off` | Lower the volume while Claude waits for you (on by default) |
| `wrap <command>\|off` | Use another status line command's first line as the info row |
| `band on\|off` | Show or hide the band above the prompt |
| `band min\|max` | Minimise the band to one slim row, or bring it all back |
| `demo` | Draw every layout from pretend data |

## What Claude can do

The MCP server offers ten tools: `now_playing`, `play`, `pause`, `resume`,
`next`, `previous`, `seek`, `set_volume`, `set_source` and `set_display`. Ask
for things like "skip this one", "turn it down a bit" or "hide the clock".

## Ducking

When Claude stops to ask for permission or sits idle waiting for you, the
volume drops to 30% of where it was and the beast lifts one ear cup. It comes
back the moment you answer or Claude carries on. If you change the volume
yourself while it is ducked, your level is kept. `duck off` turns this off.

## Where things are kept

Settings and a small cache live in `~/.config/clawd-fm` (`config.json`,
`runtime.json`). Set `CLAWD_FM_HOME` to move them. The status line, the slash
command, the hooks and the MCP server are four separate processes; this one
folder is how they agree.

Other switches: `NO_COLOR=1` for no colour; `"color": "truecolor" | "256" |
"none"` in `config.json` to force a mode; `"eye"` to change the eye character
of the one-row head.

## Limits

- **Spotify** is controlled through the desktop app with AppleScript, so it
  needs the app, not a Premium API key. `play` with no link resumes;
  `play <link>` is the only command that will start Spotify if it is closed.
- **Playing by name** ("play deep focus") needs a Spotify app of your own:
  set `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`. Without them, give it a
  link. There is no search for YouTube Music or SoundCloud at all.
- **YouTube Music and SoundCloud** have no usable public playback API. They are
  reached through `media-control`, which reports whatever the Mac is playing.
  Clawd FM looks at the open tabs of Chrome, Brave, Edge, Arc or Safari to tell
  which site it is; if it cannot tell, the cups are ivory and the label is the
  app's name. Volume for these is the Mac's output volume. Commands go to
  whichever app macOS counts as "now playing", and whether next, previous and
  seek do anything is up to that site. Checked with `media-control` 0.9.1.
- **No queue or playlist tools.**
- **The status line redraws once a second at most**, so the bars step rather
  than flow, and it cannot take keyboard input. That is Claude Code's limit.
- **The one-row head has no headband**: one row is two pixels tall, too few for
  a band above the eyes. Its cups are the characters `◖ ◗`, which some fonts
  draw with a small gap.
- **The band is new ground.** Mods are an early-access part of Claude Code and
  their API moves between releases. On a light theme the ivory headband is
  faint, because the picture cannot follow the app's theme. With nothing
  playing the band still shows the beast, without headphones.
- **The beast is drawn with quarter-block characters.** Terminals that draw
  those themselves (iTerm2, Ghostty, kitty, WezTerm, VS Code) show it cleanly;
  in others the font decides, and a line height above 1.0 puts thin stripes
  between rows.

## Tests

```bash
/usr/bin/python3 -m unittest discover -s tests
```

```bash
claude plugin test .
```

The second runs the mod's own tests (`hooks/band.test.tsx`) on the terminal,
desktop, editor and mobile surfaces. It checks what the mod asks each surface
to draw, not the pixels a surface ends up painting.

The tests use a pretend player and a throwaway settings folder. They never
start Spotify, open a browser or change the volume.

## License

MIT. See [LICENSE](LICENSE).
