// Written by `clawd-fm band` against the pretend player: what the mod's tests draw.
// Regenerate rather than edit.
import type { Band } from '../types'

export const playing: Band = {
  "active": true,
  "playing": true,
  "ducked": false,
  "rows": [
    {
      "art": [
        {
          "fg": "#1ED760",
          "t": "▄"
        },
        {
          "fg": "#F0EEE6",
          "bg": "#D97757",
          "t": "▀▀▀▀▀▀"
        },
        {
          "fg": "#1ED760",
          "t": "▄"
        }
      ],
      "text": [
        {
          "fg": "#1ED760",
          "t": "♪ "
        },
        {
          "bold": true,
          "t": "Slow Build"
        },
        {
          "dim": true,
          "t": " · Harbor Lights"
        }
      ]
    },
    {
      "art": [
        {
          "fg": "#1ED760",
          "bg": "#D97757",
          "t": "▀"
        },
        {
          "fg": "#D97757",
          "t": "█▟██▙█"
        },
        {
          "fg": "#1ED760",
          "bg": "#D97757",
          "t": "▀"
        }
      ],
      "text": [
        {
          "fg": "#1ED760",
          "t": "▂▅▇▃▅"
        },
        {
          "dim": true,
          "t": "  1:42 "
        },
        {
          "fg": "#1ED760",
          "t": "━━━━━━━━━━"
        },
        {
          "dim": true,
          "t": "────────────── 4:12  vol "
        },
        {
          "t": "████████"
        },
        {
          "dim": true,
          "t": "░░ 80%"
        },
        {
          "fg": "#1ED760",
          "t": "  Spotify"
        }
      ]
    },
    {
      "art": [
        {
          "t": "⠀"
        },
        {
          "fg": "#D97757",
          "t": "▜▜▀▀▛▛"
        },
        {
          "t": " "
        }
      ],
      "text": []
    }
  ],
  "pixels": [
    "..iiiiiiiiiiii..",
    "aaBBBBBBBBBBBBaa",
    "aaBBeBBBBBBeBBaa",
    "BBBBBBBBBBBBBBBB",
    "..BBBBBBBBBBBB..",
    "...B.B....B.B..."
  ],
  "palette": {
    "B": "#D97757",
    "i": "#F0EEE6",
    "a": "#1ED760",
    "e": "#141413"
  },
  "alt": "Slow Build · Harbor Lights · 1:42 of 4:12 · Spotify · volume 80",
  "show": {
    "track": true,
    "time": true,
    "volume": true
  },
  "size": 3,
  "mini": false
}

export const pausedSmall: Band = {
  "active": true,
  "playing": false,
  "ducked": false,
  "rows": [
    {
      "art": [
        {
          "fg": "#FF0033",
          "t": "◖"
        },
        {
          "bg": "#D97757",
          "fg": "#141413",
          "t": "▪ ▪"
        },
        {
          "fg": "#FF0033",
          "t": "◗"
        }
      ],
      "text": [
        {
          "fg": "#FF5A52",
          "t": "♪ "
        },
        {
          "bold": true,
          "t": "Green Tests at Midnight"
        },
        {
          "dim": true,
          "t": " · Paper Lanterns"
        },
        {
          "fg": "#FF5A52",
          "t": "  ▁▁▁▁▁"
        },
        {
          "dim": true,
          "t": "  vol 80%"
        },
        {
          "fg": "#FF5A52",
          "t": "  paused"
        }
      ]
    }
  ],
  "pixels": [
    "..iiiiiiiiiiii..",
    "aaBBBBBBBBBBBBaa",
    "aaBBeBBBBBBeBBaa",
    "BBBBBBBBBBBBBBBB"
  ],
  "palette": {
    "B": "#D97757",
    "i": "#F0EEE6",
    "a": "#FF0033",
    "e": "#141413"
  },
  "alt": "Green Tests at Midnight · Paper Lanterns · 1:42 of 3:21 · YouTube Music · volume 80 · paused",
  "show": {
    "track": true,
    "time": false,
    "volume": true
  },
  "size": 1,
  "mini": false
}

export const idle: Band = {
  "active": false,
  "playing": false,
  "ducked": false,
  "rows": [
    {
      "art": [
        {
          "t": "⠀"
        },
        {
          "fg": "#D97757",
          "t": "▄▄▄▄▄▄"
        },
        {
          "t": " "
        }
      ],
      "text": []
    },
    {
      "art": [
        {
          "fg": "#D97757",
          "t": "▄█▟██▙█▄"
        }
      ],
      "text": []
    },
    {
      "art": [
        {
          "t": "⠀"
        },
        {
          "fg": "#D97757",
          "t": "▜▜▀▀▛▛"
        },
        {
          "t": " "
        }
      ],
      "text": [
        {
          "dim": true,
          "t": "nothing playing"
        }
      ]
    }
  ],
  "pixels": [
    "................",
    "..BBBBBBBBBBBB..",
    "..BBeBBBBBBeBB..",
    "BBBBBBBBBBBBBBBB",
    "..BBBBBBBBBBBB..",
    "...B.B....B.B..."
  ],
  "palette": {
    "B": "#D97757",
    "i": "#F0EEE6",
    "a": "#F0EEE6",
    "e": "#141413"
  },
  "alt": "Nothing is playing.",
  "show": {
    "track": true,
    "time": true,
    "volume": true
  },
  "size": 3,
  "mini": false
}

export const minimised: Band = {
  "active": true,
  "playing": true,
  "ducked": false,
  "rows": [
    {
      "art": [
        {
          "fg": "#1ED760",
          "t": "◖"
        },
        {
          "bg": "#D97757",
          "fg": "#141413",
          "t": "▪ ▪"
        },
        {
          "fg": "#1ED760",
          "t": "◗"
        }
      ],
      "text": [
        {
          "fg": "#1ED760",
          "t": "♪ "
        },
        {
          "bold": true,
          "t": "Slow Build"
        },
        {
          "dim": true,
          "t": " · Harbor Lights"
        },
        {
          "fg": "#1ED760",
          "t": "  ▂▅▇▃▅"
        }
      ]
    }
  ],
  "pixels": [
    "..iiiiiiiiiiii..",
    "aaBBBBBBBBBBBBaa",
    "aaBBeBBBBBBeBBaa",
    "BBBBBBBBBBBBBBBB"
  ],
  "palette": {
    "B": "#D97757",
    "i": "#F0EEE6",
    "a": "#1ED760",
    "e": "#141413"
  },
  "alt": "Slow Build · Harbor Lights · 1:42 of 4:12 · Spotify · volume 80",
  "show": {
    "track": true,
    "time": true,
    "volume": true
  },
  "size": 1,
  "mini": true
}
