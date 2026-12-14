// The beast in the band above the prompt, for surfaces that show no status
// line (the desktop app's Code tab) and for the terminal alike.
//
// Nothing about players or layout lives here: once a second this asks the
// Python command for the picture (`clawd-fm band`, the status line's own
// renderer printed as data) and draws what comes back. A terminal gets the
// same coloured block characters as the status line; a surface that can draw
// a picture gets the pixel grid as a small SVG.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Band, Run } from '../types'

const band = atom({ plugin: 'clawd-fm', key: 'band' } as const, null, {
  shape: 'band-1',
})

// The beast is drawn for terminal cells, where one pixel is half a cell wide
// and half a cell tall: about twice as tall as it is wide. A surface that draws
// pictures keeps that shape, or the beast comes out as a flat slab.
const PIXEL = { width: 4.5, height: 10 }
const SMALL_PIXEL = { width: 3, height: 6.5 } // when the band is one row tall

// Transport symbols, each with the selector that asks for the text form, so
// none comes out as a colour emoji.
const PAUSE = '\u23F8\uFE0E'
const PLAY = '\u25B6\uFE0E'
const NEXT = '\u23ED\uFE0E'

const style = (run: Run) => ({
  ...(run.fg ? { color: run.fg } : {}),
  ...(run.bg ? { backgroundColor: run.bg } : {}),
  ...(run.dim ? { dimColor: true } : {}),
  ...(run.bold ? { weight: 'semibold' as const } : {}),
})

/** The pixel grid as an SVG: one rect per run of equal pixels in a row. */
export const beastSvg = (pixels: string[], palette: Record<string, string>) => {
  const rects: string[] = []
  pixels.forEach((row, y) => {
    let x = 0
    while (x < row.length) {
      const letter = row[x] ?? '.'
      let end = x + 1
      while (end < row.length && row[end] === letter) {
        end += 1
      }
      const fill = palette[letter]
      if (fill) {
        rects.push(
          `<rect x="${x}" y="${y}" width="${end - x}" height="1" fill="${fill}"/>`,
        )
      }
      x = end
    }
  })
  const width = pixels[0]?.length ?? 16

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${pixels.length}" preserveAspectRatio="none" shape-rendering="crispEdges">${rects.join('')}</svg>`
}

// What the timer and the handlers share. These start over at a reload, which
// costs one refresh; the picture itself is kept in $.state.
let columns = 100
let isBusy = false
let ticks = 0
let last = ''

const cli = ($: EngineInterface) => `${$.plugin.root}/bin/clawd-fm`

async function refresh($: EngineInterface) {
  if (isBusy) {
    return
  }
  isBusy = true
  try {
    const { stdout } = await $.process.run(
      [cli($), 'band', '--columns', String(columns)],
      { timeoutMs: 8000 },
    )
    const text = stdout.trim()
    if (text && text !== last) {
      const next = JSON.parse(text) as Band
      last = text
      await update($, band, () => next)
    }
  } catch {
    // keep the last picture: a slow or missing player must not blank the band
  } finally {
    isBusy = false
  }
}

async function run($: EngineInterface, ...args: string[]) {
  try {
    await $.process.run([cli($), ...args], { timeoutMs: 8000 })
  } catch {
    // the next refresh shows what is true
  }
  await refresh($)
}

async function flip($: EngineInterface, part: 'track' | 'time' | 'volume') {
  const now = await read($, band)
  await run($, now?.show[part] === false ? 'show' : 'hide', part)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await refresh($)
    $.clock.every(1000, () => {
      ticks += 1
      void (async () => {
        const now = await read($, band)
        // While music plays the clock and the bars move every second; otherwise
        // a look every five seconds is enough to notice it starting.
        if (now === null || now.playing || ticks % 5 === 0) {
          await refresh($)
        }
      })()
    })

    return started
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const now = await read($, band)
    if (e.props.hasSurvey || now === null || now.rows.length === 0) {
      return next(e)
    }

    const isTall = now.size === 3
    const lastRow = now.rows.length - 1

    if (e.surface === 'terminal') {
      const { Box, Text, Button } = $.ui.resolve(e)
      // Two-row and one-row bands have no spare row: keep room for the buttons.
      columns = Math.max(
        40,
        e.props.bodyColumns - (now.mini ? 14 : isTall ? 0 : 30),
      )
      const buttons = now.mini ? (
        <Box flexDirection="row" marginLeft={2}>
          <Button key="expand" label="expand" onPress={() => run($, 'band', 'max')} />
        </Box>
      ) : (
        <Box flexDirection="row" marginLeft={2} columnGap={1}>
          {now.active && (
            <Button
              key="toggle"
              label={now.playing ? 'pause' : 'play'}
              onPress={() => run($, 'toggle')}
            />
          )}
          {now.active && (
            <Button key="next" label="next" onPress={() => run($, 'next')} />
          )}
          {now.active && isTall && (
            <Button
              key="track"
              label="track"
              dimColor={!now.show.track}
              onPress={() => flip($, 'track')}
            />
          )}
          {now.active && isTall && (
            <Button
              key="time"
              label="time"
              dimColor={!now.show.time}
              onPress={() => flip($, 'time')}
            />
          )}
          {now.active && isTall && (
            <Button
              key="volume"
              label="vol"
              dimColor={!now.show.volume}
              onPress={() => flip($, 'volume')}
            />
          )}
          <Button key="minimize" label="min" onPress={() => run($, 'band', 'min')} />
        </Box>
      )

      return (
        <Box flexDirection="column">
          {now.rows.map((row, i) => (
            <Box flexDirection="row">
              <Text wrap="clip">
                {row.art.map(part => (
                  <Text {...style(part)}>{part.t}</Text>
                ))}
              </Text>
              {row.text.length > 0 && (
                <Box marginLeft={2} flexShrink={1}>
                  <Text wrap="truncate-end">
                    {row.text.map(part => (
                      <Text {...style(part)}>{part.t}</Text>
                    ))}
                  </Text>
                </Box>
              )}
              {i === lastRow && buttons}
            </Box>
          ))}
        </Box>
      )
    }

    const { Box, Text, Button, Svg } = $.ui.resolve(e)
    columns = Math.max(40, Math.min(e.props.bodyColumns, 110))
    const pixel = now.size === 1 ? SMALL_PIXEL : PIXEL
    const lines = now.rows.filter(row => row.text.length > 0)
    const beast = (
      <Svg
        source={beastSvg(now.pixels, now.palette)}
        alt={now.alt}
        width={Math.round((now.pixels[0]?.length ?? 16) * pixel.width)}
        height={Math.round(now.pixels.length * pixel.height)}
      />
    )
    const words = lines.map(row => (
      // The title reads better in the app's own face; the bars and the clock
      // need one-width characters to line up.
      <Text wrap="truncate-end" mono={!/^[♪♫]/.test(row.text[0]?.t ?? '')}>
        {row.text.map(part => (
          <Text {...style(part)}>{part.t}</Text>
        ))}
      </Text>
    ))
    // One symbol each; the label still names the control. Play/pause is the
    // main action, drawn as the app marks one.
    const transport = now.active && [
      <Button
        key="toggle"
        label={now.playing ? 'Pause' : 'Play'}
        variant="primary"
        onPress={() => run($, 'toggle')}
      >
        {now.playing ? PAUSE : PLAY}
      </Button>,
      <Button key="next" label="Next" onPress={() => run($, 'next')}>
        {NEXT}
      </Button>,
    ]
    // The desktop app has a pointer: the settings stay out of sight until it
    // is over the band. They sit on rows that are there anyway, so showing
    // them changes no height. Elsewhere there may be no pointer: always shown.
    const quiet =
      e.surface === 'desktop'
        ? ({ display: 'none', hover: { display: 'flex' } } as const)
        : {}

    if (now.mini) {
      // Minimised: the small head, the track, and the way back. Nothing else.
      return (
        <Box flexDirection="row" alignItems="center" columnGap={2}>
          {beast}
          <Box flexDirection="column" flexGrow={1} flexShrink={1}>
            {words}
          </Box>
          <Button key="expand" label="Expand" onPress={() => run($, 'band', 'max')} />
        </Box>
      )
    }

    // The way to the slim row sits at the right end, apart from the player's
    // own buttons.
    const minimize = (
      <Button
        key="minimize"
        label="Minimize"
        dimColor
        onPress={() => run($, 'band', 'min')}
      />
    )

    if (now.size === 1) {
      // One row: everything on one line, and only the two transport buttons.
      return (
        <Box key="band" flexDirection="row" alignItems="center" columnGap={2}>
          {beast}
          <Box flexDirection="column" flexGrow={1} flexShrink={1}>
            {words}
          </Box>
          {transport}
          <Box {...quiet}>{minimize}</Box>
        </Box>
      )
    }

    return (
      <Box key="band" flexDirection="row" alignItems="center" columnGap={2}>
        {beast}
        {/* Spacing steps, not cells: a cell is a whole line tall on the desktop.
            The bars of the readout reach the bottom of their line, so the
            buttons need air above them. */}
        <Box flexDirection="column" flexGrow={1} flexShrink={1} rowGap="xs">
          {words}
          {now.active && (
            <Box flexDirection="row" columnGap={1} marginTop="xs">
              {transport}
              <Box flexDirection="row" columnGap={1} {...quiet}>
                <Button
                  key="track"
                  label="Track"
                  dimColor={!now.show.track}
                  onPress={() => flip($, 'track')}
                />
                <Button
                  key="time"
                  label="Time"
                  dimColor={!now.show.time}
                  onPress={() => flip($, 'time')}
                />
                <Button
                  key="volume"
                  label="Volume"
                  dimColor={!now.show.volume}
                  onPress={() => flip($, 'volume')}
                />
              </Box>
            </Box>
          )}
        </Box>
        <Box alignSelf="flex-start" {...quiet}>
          {minimize}
        </Box>
      </Box>
    )
  })
}
