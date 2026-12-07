import { describe, expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'
import type { On, RenderElement } from 'claude-code'

import { askBackend, bandLine, formatDuration } from '../hooks/lib'

const ROOT = '/home/u/.claude/plugins/cache/m/second-opinion/1.4.0'
const NOW = 1_700_000_000_000

describe('askBackend', () => {
  test('matches this plugin’s ask scripts by absolute path', async () => {
    const positives: Array<[string, string]> = [
      [`${ROOT}/scripts/ask-codex.sh - --timeout 300 <<'PROMPT'\nq\nPROMPT`, 'codex'],
      [`${ROOT}/scripts/ask-gemini.sh 'why?'`, 'gemini'],
      [`bash ${ROOT}/scripts/ask-claude.sh -`, 'claude'],
      [`${ROOT}/scripts/ask-copilot.sh`, 'copilot'],
      [`cd /repo && "${ROOT}/scripts/ask-codex.sh" - <<'P'\nx\nP`, 'codex'],
    ]
    for (const [cmd, backend] of positives) expect([cmd, askBackend(cmd, ROOT)]).toEqual([cmd, backend])
    expect(askBackend(`${ROOT}/scripts/ask-codex.sh -`, `${ROOT}/`)).toBe('codex')
  })

  test('ignores other paths, other scripts, and look-alikes', async () => {
    const negatives = [
      'ls -la',
      'bash /elsewhere/scripts/ask-codex.sh q',
      'ask-codex.sh q',
      `${ROOT}/scripts/ask-codex.sh.bak q`,
      `${ROOT}/scripts/ask-mistral.sh q`,
      `${ROOT}x/scripts/ask-codex.sh q`,
      `/prefix${ROOT}/scripts/ask-codex.sh q`,
    ]
    for (const cmd of negatives) expect([cmd, askBackend(cmd, ROOT)]).toEqual([cmd, null])
    expect(askBackend(`${ROOT}/scripts/ask-codex.sh`, '')).toBe(null)
  })
})

describe('band text', () => {
  test('formats elapsed time', async () => {
    expect(formatDuration(0)).toBe('0s')
    expect(formatDuration(59_999)).toBe('59s')
    expect(formatDuration(72_000)).toBe('1m12s')
    expect(formatDuration(305_000)).toBe('5m05s')
    expect(formatDuration(3_720_000)).toBe('1h02m')
  })

  test('one entry per running call, oldest first', async () => {
    expect(bandLine([{ backend: 'codex', startedAt: NOW }], NOW + 72_000)).toBe('asking codex · 1m12s')
    expect(
      bandLine(
        [
          { backend: 'gemini', startedAt: NOW + 30_000 },
          { backend: 'codex', startedAt: NOW },
        ],
        NOW + 72_000,
      ),
    ).toBe('asking codex · 1m12s   asking gemini · 42s')
  })
})

// The plugin root $.plugin.root reports under `claude plugin test`: this directory.
const PLUGIN_ROOT = new URL('..', (import.meta as unknown as { url: string }).url).pathname.replace(/\/+$/, '')

const PROPS = {
  hasSurvey: false,
  isCollapsed: false,
  isWorking: true,
  maxRows: 10,
  bodyColumns: 100,
  scroll: { offset: 0, bodyRows: 9 },
  view: {},
}

// The engine beneath the plugin: a clock, and a band row of its own.
const world = (on: On) => {
  const clock = mock.clock(on, { now: NOW })
  on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
    const { Box } = $.ui.resolve(e)
    return Box({ key: 'engine' }) as RenderElement
  })
  return { clock }
}

const bandText = async ($: Parameters<TestBody>[0], props = PROPS): Promise<string | undefined> => {
  const ui = await $.ui.mount({ plugin: 'second-opinion', surface: 'terminal', component: 'AbovePrompt', props })
  const row = await ui.find({ key: 'second-opinion' })
  const engine = await ui.find({ key: 'engine' })
  await ui.unmount()
  expect(engine).toBeDefined() // the band sits above the engine's, never instead
  return row?.text
}

const RESULT = { stdout: 'THE ANSWER', stderr: '', interrupted: false, isImage: false, noOutputExpected: false }

describe('band', () => {
  test('shows while an ask script runs, ticks, and clears after', async ($, on) => {
    const w = world(on)
    let release: () => void = () => {}
    const held = new Promise<void>(r => {
      release = r
    })
    let reached: () => void = () => {}
    const isReached = new Promise<void>(r => {
      reached = r
    })
    on('tool.call', { tool: 'Bash' }, async () => {
      reached()
      await held
      return { result: RESULT }
    })

    expect(await bandText($)).toBe(undefined)

    const call = $.tool.call({
      tool: 'Bash',
      command: `${PLUGIN_ROOT}/scripts/ask-codex.sh - --timeout 300 <<'PROMPT'\nq\nPROMPT`,
      description: 'Ask Codex',
    })
    await isReached
    expect(await bandText($)).toBe('asking codex · 0s')

    await w.clock.advance(72_000)
    expect(await bandText($)).toBe('asking codex · 1m12s')

    release()
    // The result reaches Claude unchanged.
    expect(await call).toEqual({ result: RESULT })
    expect(await bandText($)).toBe(undefined)
  })

  test('clears when the call fails', async ($, on) => {
    world(on)
    on('tool.call', { tool: 'Bash' }, () => ({ isError: true as const, result: 'Exit code 1', text: 'Exit code 1' }))
    const out = await $.tool.call({ tool: 'Bash', command: `${PLUGIN_ROOT}/scripts/ask-gemini.sh q`, description: 'Ask' })
    expect(out).toEqual({ isError: true, result: 'Exit code 1', text: 'Exit code 1' })
    expect(await bandText($)).toBe(undefined)
  })

  test('ignores other commands and background runs', async ($, on) => {
    world(on)
    let release: () => void = () => {}
    const held = new Promise<void>(r => {
      release = r
    })
    let calls = 0
    on('tool.call', { tool: 'Bash' }, async () => {
      calls += 1
      if (calls === 1) await held
      return { result: RESULT }
    })
    const other = $.tool.call({ tool: 'Bash', command: 'bash /elsewhere/scripts/ask-codex.sh q', description: 'x' })
    expect(await bandText($)).toBe(undefined)
    await $.tool.call({
      tool: 'Bash',
      command: `${PLUGIN_ROOT}/scripts/ask-codex.sh q`,
      description: 'x',
      run_in_background: true,
    })
    expect(await bandText($)).toBe(undefined)
    release()
    await other
  })

  test('yields the band to a survey', async ($, on) => {
    world(on)
    let release: () => void = () => {}
    const held = new Promise<void>(r => {
      release = r
    })
    on('tool.call', { tool: 'Bash' }, async () => {
      await held
      return { result: RESULT }
    })
    const call = $.tool.call({ tool: 'Bash', command: `${PLUGIN_ROOT}/scripts/ask-claude.sh q`, description: 'x' })
    expect(await bandText($, { ...PROPS, hasSurvey: true })).toBe(undefined)
    release()
    await call
  })
})
