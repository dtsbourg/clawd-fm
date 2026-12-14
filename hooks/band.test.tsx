import { expect, mock, test } from 'claude-code/testing'

import { beastSvg } from './band'
import { idle, minimised, pausedSmall, playing } from './band.fixture'
import type { On } from 'claude-code'

import type { Band } from '../types'

const BAND = {
  plugin: 'clawd-fm',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 12,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 12 },
    view: {},
  },
} as const

const SURFACES = ['terminal', 'desktop', 'vscode', 'mobile'] as const

// Stands for the Python command: answers `band` with the picture given and
// records every other call, so a test can say what a button ran.
const player = (on: On, picture: () => Band) => {
  const ran: string[][] = []
  on('process.run', (_, e) => {
    const args = e.argv.slice(1)
    // `band --columns N` is the mod asking for the picture, not a button
    if (args[0] !== 'band' || (args[1] ?? '--columns') !== '--columns') {
      ran.push([...args])
    }

    return {
      value: {
        exitCode: 0,
        stdout: JSON.stringify(picture()),
        stderr: '',
        isStdoutTruncated: false,
        isStderrTruncated: false,
      },
    }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))

  return ran
}

test('the band shows the track and the beast on every surface', async ($, on) => {
  mock.clock(on)
  player(on, () => playing)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })

    expect((await ui.find({ type: 'Text', text: /Slow Build/ }))?.text).toContain(
      'Slow Build · Harbor Lights',
    )
    expect(await ui.find({ type: 'Text', text: /4:12/ })).toBeDefined()
    if (surface === 'terminal') {
      // the same block characters as the status line
      expect(await ui.find({ type: 'Text', text: /█▟██▙█/ })).toBeDefined()
    } else {
      expect(await ui.find({ type: 'Svg' })).toBeDefined()
    }
    await ui.unmount()
  }
})

test('the buttons run the command and the band follows', async ($, on) => {
  const clock = mock.clock(on)
  let picture = playing
  const ran = player(on, () => picture)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop'] as const) {
    ran.length = 0
    picture = playing
    await clock.advance(1000)
    const ui = await $.ui.mount({ ...BAND, surface })

    await ui.press({ key: 'toggle' })
    await ui.press({ key: 'next' })
    await ui.press({ key: 'time' })
    expect(ran).toEqual([['toggle'], ['next'], ['hide', 'time']])

    // the player now reports a hidden clock: the same button shows it again
    picture = { ...playing, show: { ...playing.show, time: false } }
    await clock.advance(1000)
    await ui.press({ key: 'time' })
    expect(ran.at(-1)).toEqual(['show', 'time'])
    await ui.unmount()
  }
})

test('one row and paused: a play button, no room for the toggles on a terminal', async ($, on) => {
  mock.clock(on)
  player(on, () => pausedSmall)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect((await ui.find({ key: 'toggle' }))?.type).toBe('Button')
  expect(await ui.find({ type: 'Text', text: /Green Tests at Midnight/ })).toBeDefined()
  expect(await ui.find({ key: 'track' })).toBeUndefined()
  await ui.unmount()

  // the desktop's one row is one line too: picture, words, two buttons
  const desktop = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect((await desktop.find({ type: 'Svg' }))?.type).toBe('Svg')
  expect((await desktop.find({ key: 'toggle' }))?.type).toBe('Button')
  expect(await desktop.find({ key: 'time' })).toBeUndefined()
  await desktop.unmount()
})

test('minimise and expand: one slim row with the track and the way back', async ($, on) => {
  const clock = mock.clock(on)
  let picture = playing
  const ran = player(on, () => picture)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop'] as const) {
    ran.length = 0
    picture = playing
    await clock.advance(1000)
    const ui = await $.ui.mount({ ...BAND, surface })

    await ui.press({ key: 'minimize' })
    expect(ran).toEqual([['band', 'min']])

    // the command now answers with the slim row
    picture = minimised
    await clock.advance(1000)
    expect(await ui.find({ type: 'Text', text: /Slow Build/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /4:12/ })).toBeUndefined()
    expect(await ui.find({ key: 'toggle' })).toBeUndefined()
    expect(await ui.find({ key: 'minimize' })).toBeUndefined()
    await ui.press({ key: 'expand' })
    expect(ran.at(-1)).toEqual(['band', 'max'])
    await ui.unmount()
  }
})

test('desktop: symbol transport, play/pause the main action, settings wait for the pointer', async ($, on) => {
  mock.clock(on)
  player(on, () => playing)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  // The buttons a surface draws only while the pointer is over the band.
  type Seen = {
    type?: string
    props?: Record<string, unknown>
    hover?: Record<string, unknown>
    children?: unknown[]
  }
  const keys = (node: unknown): string[] => {
    if (typeof node !== 'object' || node === null) {
      return []
    }
    const seen = node as Seen

    return [
      ...(seen.type === 'Button' ? [String(seen.props?.key)] : []),
      ...(seen.children ?? []).flatMap(keys),
    ]
  }
  const waiting = (node: unknown): string[] => {
    if (typeof node !== 'object' || node === null) {
      return []
    }
    const seen = node as Seen
    if (seen.type === 'Box' && seen.props?.display === 'none') {
      return seen.hover?.display === 'flex' ? keys(seen) : ['never shown']
    }

    return (seen.children ?? []).flatMap(waiting)
  }

  const desktop = await $.ui.mount({ ...BAND, surface: 'desktop' })
  const toggle = await desktop.find({ key: 'toggle' })
  // the symbol is drawn, the word still names the control
  expect(toggle?.text).toBe('\u23F8\uFE0E')
  expect(toggle?.props).toMatchObject({ label: 'Pause', variant: 'primary' })
  const next = await desktop.find({ key: 'next' })
  expect(next?.text).toBe('\u23ED\uFE0E')
  expect(next?.props).toMatchObject({ label: 'Next' })
  expect(waiting(await desktop.find({ type: 'Box', key: 'band' }))).toEqual([
    'track',
    'time',
    'volume',
    'minimize',
  ])
  await desktop.unmount()

  // a phone has no pointer, and a terminal rarely one: nothing waits there
  for (const surface of ['mobile', 'terminal'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect(waiting(await ui.find({ type: 'Box' }))).toEqual([])
    expect(await ui.find({ key: 'minimize' })).toBeDefined()
    await ui.unmount()
  }
})

test('desktop, minimised: the way back never waits for the pointer', async ($, on) => {
  mock.clock(on)
  player(on, () => minimised)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect((await ui.find({ key: 'expand' }))?.props).toMatchObject({ label: 'Expand' })
  expect(JSON.stringify(await ui.find({ type: 'Box' }))).not.toContain('"display":"none"')
  await ui.unmount()
})

test('nothing playing: the beast stays, with only the way to minimise it', async ($, on) => {
  mock.clock(on)
  player(on, () => idle)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect(await ui.find({ type: 'Text', text: /nothing playing/ })).toBeDefined()
    expect(await ui.find({ key: 'toggle' })).toBeUndefined()
    expect((await ui.find({ type: 'Button' }))?.key).toBe('minimize')
    await ui.unmount()
  }
})

test('a survey keeps the band', async ($, on) => {
  mock.clock(on)
  player(on, () => playing)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  const ui = await $.ui.mount({
    ...BAND,
    surface: 'desktop',
    props: { ...BAND.props, hasSurvey: true },
  })
  expect(await ui.find({ type: 'Svg' })).toBeUndefined()
  await ui.unmount()
})

test('the picture: band and head still, eyes dark, cups in the source colour', () => {
  const svg = beastSvg(playing.pixels, playing.palette)

  expect(svg).toContain('viewBox="0 0 16 6" preserveAspectRatio="none"')
  // the headband: one ivory bar on the top row, between the cups
  expect(svg).toContain('<rect x="2" y="0" width="12" height="1" fill="#F0EEE6"/>')
  // cups two pixels wide and two tall, never the full height of the head
  expect(svg.match(/fill="#1ED760"/g)?.length).toBe(4)
  expect(svg).toContain('<rect x="4" y="2" width="1" height="1" fill="#141413"/>')
  expect(svg).not.toContain('<script')
})
