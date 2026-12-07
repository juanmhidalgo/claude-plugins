import { describe, expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'
import type { On } from 'claude-code'

import { ciSegments, countChecks, doneMessage, isComplete, parseWatchPr, progressBar, valueText } from '../hooks/lib'

describe('parseWatchPr', () => {
  test('finds the PR of a gh feedback watch command', async () => {
    const positives: Array<[string, number]> = [
      ['gh feedback watch 42', 42],
      ['gh feedback watch 42 --copilot', 42],
      ['gh feedback watch --copilot 7', 7],
      ['gh  feedback  watch #19', 19],
      ['cd repo && gh feedback watch 5', 5],
    ]
    for (const [cmd, pr] of positives) expect([cmd, parseWatchPr(cmd)]).toEqual([cmd, pr])
  })

  test('ignores mentions, other subcommands and missing numbers', async () => {
    const negatives = [
      'echo "gh feedback watch 42"',
      'gh feedback fetch 42',
      'gh feedback watch',
      'gh feedback watch abc',
      'gh pr checks 42',
      'git commit -m "gh feedback watch 3"',
      'gh feedback watch 0',
    ]
    for (const cmd of negatives) expect([cmd, parseWatchPr(cmd)]).toEqual([cmd, null])
  })
})

describe('countChecks', () => {
  test('counts finished and failed buckets', async () => {
    const rows = [
      { bucket: 'pass', name: 'a' },
      { bucket: 'fail', name: 'b' },
      { bucket: 'pending', name: 'c' },
      { bucket: 'skipping', name: 'd' },
      { bucket: 'cancel', name: 'e' },
    ]
    expect(countChecks(JSON.stringify(rows))).toEqual({ total: 5, done: 4, failed: 2 })
  })

  test('null for anything that is not a non-empty list', async () => {
    for (const out of ['', 'no checks reported on the branch', '[]', '{}', 'null']) {
      expect([out, countChecks(out)]).toEqual([out, null])
    }
  })

  test('text helpers', async () => {
    expect(isComplete({ total: 3, done: 3, failed: 0 })).toBe(true)
    expect(isComplete({ total: 3, done: 2, failed: 0 })).toBe(false)
    expect(isComplete(null)).toBe(false)
    expect(valueText({ total: 7, done: 3, failed: 0 })).toBe('3/7')
    expect(valueText({ total: 7, done: 3, failed: 1 })).toBe('3/7 · 1 failed')
    expect(doneMessage(4, { total: 3, done: 3, failed: 0 })).toBe('PR #4: all 3 checks passed')
    expect(doneMessage(4, { total: 3, done: 3, failed: 2 })).toBe('PR #4: 2 of 3 checks failed')
  })

  test('the terminal line: a text bar, failures and completion in color', async () => {
    expect(progressBar(0, 4)).toBe('░░░░░░░░░░')
    expect(progressBar(3, 7)).toBe('████░░░░░░')
    expect(progressBar(7, 7)).toBe('██████████')
    expect(progressBar(0, 0)).toBe('░░░░░░░░░░')
    expect(ciSegments(42, { total: 7, done: 3, failed: 0 }, false)).toEqual([
      { text: 'PR #42 checks ' },
      { text: '████░░░░░░' },
      { text: ' 3/7' },
    ])
    expect(ciSegments(42, { total: 7, done: 3, failed: 1 }, false)).toEqual([
      { text: 'PR #42 checks ' },
      { text: '████░░░░░░', color: 'error' },
      { text: ' 3/7' },
      { text: ' · ' },
      { text: '1 failed', color: 'error' },
    ])
    expect(ciSegments(42, { total: 2, done: 2, failed: 0 }, true)[1]).toEqual({ text: '██████████', color: 'success' })
  })
})

// ---------------------------------------------------------------------------
// The band, against a stubbed engine
// ---------------------------------------------------------------------------

type Rows = Array<{ bucket: string; name: string }>
type World = {
  clock: ReturnType<typeof mock.clock>
  /** What the next `gh pr checks` prints, or 'error' to make the call reject. */
  checks: { next: Rows | 'error' | 'garbage' }
  ghCalls: string[][]
  notified: string[]
}

const rows = (...buckets: string[]): Rows => buckets.map((bucket, i) => ({ bucket, name: `check-${i}` }))

const world = (on: On): World => {
  const clock = mock.clock(on, { now: 1_000_000 })
  const w: World = { clock, checks: { next: rows('pending') }, ghCalls: [], notified: [] }
  on('process.run', ($, e) => {
    w.ghCalls.push([...e.argv])
    if (w.checks.next === 'error') return { deny: 'gh: not found' }
    if (w.checks.next === 'garbage') return { value: { exitCode: 1, stdout: '', stderr: 'no checks reported', isStdoutTruncated: false, isStderrTruncated: false } }
    const pending = w.checks.next.some(r => r.bucket === 'pending')
    return { value: { exitCode: pending ? 8 : 0, stdout: JSON.stringify(w.checks.next), stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('ui.notify', ($, e) => {
    w.notified.push(e.text)
    return { value: { isSent: true, channel: 'terminal_bell' } }
  })
  on('tool.call', { tool: 'Bash' }, () => ({
    result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: 'bg1' },
  }))
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('session.end', ($, e) => ({ sessionId: e.sessionId }))
  on('prompt.submit', ($, e) => ({ text: e.text }))
  on('ui.render', { plugin: 'ship' }, () => ({ type: 'Text', props: {}, children: ['engine'] }))
  return w
}

const PROPS = {
  hasSurvey: false,
  isCollapsed: false,
  isWorking: false,
  maxRows: 10,
  bodyColumns: 100,
  scroll: { offset: 0, bodyRows: 9 },
  view: {},
}

type Node = { type?: string; props?: Record<string, unknown>; children?: unknown[] } | string
type El = Exclude<Node, string>

const textOf = (n: Node): string =>
  typeof n === 'string' ? n : (n.children ?? []).map(c => textOf(c as Node)).join('')

const findNode = (n: Node, pred: (n: El) => boolean): El | undefined => {
  if (typeof n === 'string') return undefined
  if (pred(n)) return n
  for (const c of n.children ?? []) {
    const hit = findNode(c as Node, pred)
    if (hit) return hit
  }
  return undefined
}

const findAll = (n: Node, pred: (n: El) => boolean, out: El[] = []): El[] => {
  if (typeof n === 'string') return out
  if (pred(n)) out.push(n)
  for (const c of n.children ?? []) findAll(c as Node, pred, out)
  return out
}

/** Mounts the band; the root of ship's row, or undefined when it is hidden. */
const mountRow = async ($: Parameters<TestBody>[0], surface: 'terminal' | 'desktop'): Promise<El | undefined> => {
  const ui = await $.ui.mount({ plugin: 'ship', surface, component: 'AbovePrompt', props: PROPS })
  const tree = (await ui.drawn()) as Node
  const engine = await ui.find({ type: 'Text', text: 'engine' })
  await ui.unmount()
  expect(engine).toBeDefined() // the band sits above the engine's, never instead
  return findNode(tree, n => n.props?.key === 'ship-ci')
}

/**
 * The terminal: one line of Text, no Progress. `color` is the bar's color
 * (the segment of block glyphs), '' when it has none.
 */
type Line = { text: string; color: string; boxes: number }
const band = async ($: Parameters<TestBody>[0]): Promise<Line | undefined> => {
  const root = await mountRow($, 'terminal')
  if (!root) return undefined
  const bar = findNode(root, n => n.type === 'Text' && /[█░]/.test(textOf(n)))
  return {
    text: textOf(root),
    color: String(bar?.props?.color ?? ''),
    // A Progress would expand into nested Boxes; the line is one Box of Texts.
    boxes: findAll(root, n => n.type === 'Box').length,
  }
}

// Off the terminal the test kit expands a Progress into Box and Text: a label
// line (`label figure`) over a track Box whose only child Box is the fill, its
// width the fraction done (the track is 0.3 rows high there, not 1).
type Bar = { text: string; fill: string; color: string }
const meter = async ($: Parameters<TestBody>[0]): Promise<Bar | undefined> => {
  const root = await mountRow($, 'desktop')
  if (!root) return undefined
  const label = findNode(root, n => n.type === 'Text')
  const track = findNode(
    root,
    n => n.type === 'Box' && n.props?.backgroundColor !== undefined && (n.children ?? []).length > 0,
  )
  const fill = track?.children?.[0] as El | undefined
  return {
    text: label ? textOf(label) : '',
    fill: String(fill?.props?.width ?? '0%'),
    color: String(fill?.props?.backgroundColor ?? ''),
  }
}

const watch = ($: Parameters<TestBody>[0], command = 'gh feedback watch 42 --copilot', run_in_background = true) =>
  $.tool.call({ tool: 'Bash', command, description: 'Watch CI', run_in_background })

describe('band', () => {
  test('counts checks while the watcher runs, then notifies once and stops polling', async ($, on) => {
    const w = world(on)
    expect(await band($)).toBe(undefined)

    await watch($)
    expect(await band($)).toBe(undefined) // nothing until the first poll

    w.checks.next = rows('pass', 'pending', 'pending')
    await w.clock.advance(5_000)
    expect(w.ghCalls).toEqual([['gh', 'pr', 'checks', '42', '--json', 'bucket,name']])
    expect(await band($)).toEqual({ text: 'PR #42 checks ███░░░░░░░ 1/3', color: '', boxes: 1 })
    expect(await meter($)).toEqual({ text: 'PR #42 checks 1/3', fill: '33%', color: 'suggestion' })

    w.checks.next = rows('pass', 'pass', 'pass')
    await w.clock.advance(60_000)
    expect(await band($)).toEqual({ text: 'PR #42 checks ██████████ 3/3', color: 'success', boxes: 1 })
    expect(await meter($)).toEqual({ text: 'PR #42 checks 3/3', fill: '100%', color: 'success' })
    expect(w.notified).toEqual(['PR #42: all 3 checks passed'])

    const calls = w.ghCalls.length
    await w.clock.advance(5 * 60_000)
    expect(w.ghCalls.length).toBe(calls)
    expect(w.notified).toHaveLength(1)

    // The watcher's own exit keeps the result; the user's next prompt clears it.
    await $.prompt.submit({ text: 'done', wait: false, origin: { kind: 'task-notification' } })
    expect(await band($)).toBeDefined()
    await $.prompt.submit({ text: 'next', wait: false, origin: { kind: 'composer' } })
    expect(await band($)).toBe(undefined)
  })

  test('a failed check draws in the error color', async ($, on) => {
    const w = world(on)
    w.checks.next = rows('fail', 'pending')
    await watch($)
    await w.clock.advance(5_000)
    expect(await band($)).toEqual({ text: 'PR #42 checks █████░░░░░ 1/2 · 1 failed', color: 'error', boxes: 1 })
    expect(await meter($)).toEqual({ text: 'PR #42 checks 1/2 · 1 failed', fill: '50%', color: 'error' })
    w.checks.next = rows('fail', 'pass')
    await w.clock.advance(60_000)
    expect(w.notified).toEqual(['PR #42: 1 of 2 checks failed'])
    expect((await band($))?.color).toBe('error')
    expect((await meter($))?.color).toBe('error')
  })

  test('gh failing hides the band, and the next good poll brings it back', async ($, on) => {
    const w = world(on)
    w.checks.next = 'error'
    await watch($)
    await w.clock.advance(5_000)
    expect(await band($)).toBe(undefined)
    w.checks.next = 'garbage'
    await w.clock.advance(60_000)
    expect(await band($)).toBe(undefined)
    w.checks.next = rows('pending')
    await w.clock.advance(60_000)
    expect((await band($))?.text).toBe('PR #42 checks ░░░░░░░░░░ 0/1')
    expect((await meter($))?.text).toBe('PR #42 checks 0/1')
  })

  test('stops at the 30-minute cap and clears the band', async ($, on) => {
    const w = world(on)
    w.checks.next = rows('pending', 'pass')
    await watch($)
    await w.clock.advance(5_000)
    expect(await band($)).toBeDefined()
    await w.clock.advance(30 * 60_000)
    expect(await band($)).toBe(undefined)
    const calls = w.ghCalls.length
    await w.clock.advance(10 * 60_000)
    expect(w.ghCalls.length).toBe(calls)
    expect(w.notified).toEqual([])
  })

  test('a duplicate watch call or a session.start keeps one poller', async ($, on) => {
    const w = world(on)
    await watch($)
    await watch($)
    await $.session.start({ cwd: '/work', surface: 'terminal', isInteractive: true })
    await w.clock.advance(5_000)
    expect(w.ghCalls).toHaveLength(1)
    await w.clock.advance(60_000)
    expect(w.ghCalls).toHaveLength(2)
  })

  test('session.end stops polling', async ($, on) => {
    const w = world(on)
    await watch($)
    await w.clock.advance(5_000)
    await $.session.end({ reason: 'other', sessionId: 's1', resume: { id: 's1' } })
    const calls = w.ghCalls.length
    await w.clock.advance(5 * 60_000)
    expect(w.ghCalls.length).toBe(calls)
    expect(await band($)).toBe(undefined)
  })

  test('foreground runs and other commands are left alone', async ($, on) => {
    const w = world(on)
    await watch($, 'gh feedback watch 42', false)
    await watch($, 'gh pr checks 42')
    await watch($, 'sleep 600')
    await w.clock.advance(10 * 60_000)
    expect(w.ghCalls).toEqual([])
    expect(await band($)).toBe(undefined)
  })
})
