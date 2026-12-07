import { describe, expect, test, type TestBody } from 'claude-code/testing'
import type { On, ProcessRunResult } from 'claude-code'

import { pluginRunsArgs, pluginRunsText } from '../hooks/plugin-runs'

const PRESENTATION = { isFullscreen: false, columns: 120 }

// The engine beneath the plugin: records every command registration and process
// run, and answers runs with `result`.
const world = (on: On, result: ProcessRunResult | Error = ran('')) => {
  const runs: Array<{ argv: readonly string[] }> = []
  const registered: Array<{ name: string; argumentHint?: string }> = []
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('command.register', ($, e) => {
    registered.push({ name: e.name, argumentHint: e.argumentHint })
    return { value: { command: e.name } }
  })
  on('command.run', () => ({ text: 'core ran it' }))
  on('process.run', ($, e) => {
    runs.push({ argv: e.argv })
    if (result instanceof Error) throw result
    return { value: result }
  })
  return { runs, registered }
}

function ran(stdout: string, exitCode = 0, stderr = ''): ProcessRunResult {
  return { exitCode, stdout, stderr, isStdoutTruncated: false, isStderrTruncated: false }
}

const start = ($: Parameters<TestBody>[0]) =>
  $.session.start({ cwd: '/work/project', surface: null, isInteractive: true })

const pluginRuns = ($: Parameters<TestBody>[0], args = '') =>
  $.command.run({ command: 'plugin-runs', args, origin: { kind: 'composer' }, presentation: PRESENTATION })

describe('helpers', () => {
  test('no arguments lists the recorded plugins', async () => {
    expect(pluginRunsArgs('')).toEqual(['--list'])
    expect(pluginRunsArgs('  feature-dev --days 14 ')).toEqual(['feature-dev', '--days', '14'])
  })

  test('reply text', async () => {
    expect(pluginRunsText(ran(''))).toBe('plugin-runs: nothing recorded.')
    expect(pluginRunsText(ran('Plugin: x\n'))).toBe('Plugin: x')
    expect(pluginRunsText(ran('', 1, 'Error: --days expects a number, got: x\n'))).toBe(
      'plugin-runs failed (exit 1): Error: --days expects a number, got: x',
    )
  })
})

describe('registration', () => {
  test('both commands register with an argument hint', async ($, on) => {
    const w = world(on)
    await start($)

    expect(w.registered.map(r => r.name)).toEqual(['memory-check', 'plugin-runs'])
    expect(w.registered.find(r => r.name === 'plugin-runs')?.argumentHint).toBe('<plugin> [--days N] [--project P]')
    expect(w.registered.find(r => r.name === 'memory-check')?.argumentHint).toBeTruthy()
  })

  test('a second session.start registers again and the commands still run', async ($, on) => {
    const w = world(on, ran('Plugin: demo\n'))
    await start($)
    await start($)

    // Each start registers both once: the second disposes the first's handles
    // (dispose is unheard by hooks, so only the re-registration is visible).
    expect(w.registered.map(r => r.name)).toEqual(['memory-check', 'plugin-runs', 'memory-check', 'plugin-runs'])
    expect((await pluginRuns($, 'demo')).text).toBe('Plugin: demo')
    expect(w.runs).toHaveLength(1)
  })
})

describe('/plugin-runs', () => {
  test('runs the script with the typed arguments, display only', async ($, on) => {
    const w = world(on, ran('Plugin: feature-dev\n-- INVOCATIONS --\n'))
    await start($)

    const reply = await pluginRuns($, 'feature-dev --days 14 --project proj')

    expect(reply.text).toBe('Plugin: feature-dev\n-- INVOCATIONS --')
    expect(reply.isTextDisplayOnly).toBe(true)
    const argv = w.runs[0]!.argv
    expect(argv[0]).toBe('bash')
    expect(argv[1]!.endsWith('/scripts/plugin-runs.sh')).toBe(true)
    expect(argv.slice(2)).toEqual(['feature-dev', '--days', '14', '--project', 'proj'])
  })

  test('with no arguments it lists plugins', async ($, on) => {
    const w = world(on, ran('Plugins seen in 3 recorded session file(s):\n'))
    await start($)
    await pluginRuns($)
    expect(w.runs[0]!.argv.slice(2)).toEqual(['--list'])
  })

  test('a usage error shows stderr, and a crash does not throw', async ($, on) => {
    world(on, ran('', 1, 'Error: unknown argument: --nope'))
    await start($)
    expect((await pluginRuns($, 'x --nope')).text).toBe('plugin-runs failed (exit 1): Error: unknown argument: --nope')
  })

  test('a run that cannot start is reported, not thrown', async ($, on) => {
    world(on, new Error('timed out'))
    await start($)
    const reply = await pluginRuns($, 'x')
    expect(reply.text).toContain('plugin-runs did not finish')
    expect(reply.isTextDisplayOnly).toBe(true)
  })
})
