/** One run of text in one style, as `clawd-fm band` prints it. */
export type Run = { t: string; fg?: string; bg?: string; dim?: boolean; bold?: boolean }

/** One row of the band: the beast's cells, then the words beside them. */
export type BandRow = { art: Run[]; text: Run[] }

/** What `clawd-fm band` prints: the status line's picture, as data. */
export type Band = {
  active: boolean
  playing: boolean
  ducked: boolean
  rows: BandRow[]
  /** The beast as a grid of pixels, one letter per pixel; `.` is empty. */
  pixels: string[]
  /** The colour of each letter in `pixels`. */
  palette: Record<string, string>
  alt: string
  show: { track: boolean; time: boolean; volume: boolean }
  size: number
  /** Minimised: `rows` is then the one slim row, whatever the full band is set to. */
  mini: boolean
}

declare module 'claude-code' {
  interface PluginState {
    'clawd-fm': { band: Shaped<Band | null> }
  }
}
