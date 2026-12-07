import { describe, expect, mock, test } from 'claude-code/testing'
import type { On, RenderElement } from 'claude-code'

import { bandLine, basename, dataDirFor, failureText, pluginOf, versionFrom, versionFromPath } from '../hooks/lib'
import { EMPTY_RUN } from '../hooks/lib'

const SID = 'sess-1'
const CWD = '/work/secret-client/my-project'
const SECRET = 'TOP-SECRET-PROMPT-TEXT'

type World = {
  files: Map<string, string>
  toasts: string[]
  toastOpts: Array<{ [k: string]: unknown }>
  clock: ReturnType<typeof mock.clock>
  setSid: (sid: string) => void
}

// The engine beneath the plugin: an in-memory fs, a session, a clock.
const world = (on: On, env: { [k: string]: string } = {}): World => {
  const files = new Map<string, string>()
  const toasts: string[] = []
  const toastOpts: Array<{ [k: string]: unknown }> = []
  const clock = mock.clock(on, { now: 1_000_000 })
  mock.env(on, { HOME: '/home/u', ...env })
  let sid = SID
  on('session.id', () => ({ value: sid }))
  on('session.cwd', () => ({ value: CWD }))
  on('fs.exists', ($, e) => ({ value: files.has(e.path) }))
  on('fs.read', ($, e) => {
    const text = files.get(e.path)
    if (text === undefined) throw new Error('ENOENT')
    return { value: text }
  })
  on('fs.write', ($, e) => {
    files.set(e.path, e.text)
    return { value: undefined }
  })
  on('ui.toast', ($, e) => {
    toasts.push(e.text ?? '')
    toastOpts.push({ place: e.place, key: e.key })
    return { value: undefined }
  })
  return { files, toasts, toastOpts, clock, setSid: s => (sid = s) }
}

const lines = (w: World): Array<{ [k: string]: unknown }> => {
  const all = [...w.files.entries()].filter(([p]) => p.includes('/sessions/'))
  return all.flatMap(([, t]) => t.trim().split('\n').filter(Boolean).map(l => JSON.parse(l)))
}

describe('lib', () => {
  test('pure helpers', async () => {
    expect(basename('/a/b/my-proj')).toBe('my-proj')
    expect(basename('C:\\x\\y\\')).toBe('y')
    expect(pluginOf('feature-dev:tdd-runner')).toBe('feature-dev')
    expect(pluginOf('Explore')).toBe(null)
    expect(dataDirFor('/h/.claude', 'plugin-recorder', '/h/.claude/plugins/cache/my-mkt/plugin-recorder/0.1.0')).toBe(
      '/h/.claude/plugins/data/plugin-recorder-my-mkt',
    )
    expect(dataDirFor('/h/.claude/', 'plugin-recorder', '/src/plugin-recorder')).toBe(
      '/h/.claude/plugins/data/plugin-recorder-inline',
    )
    const json = JSON.stringify({
      plugins: {
        'feature-dev@m': [
          { scope: 'project', projectPath: '/other', version: '1.0.0' },
          { scope: 'user', version: '1.30.1' },
        ],
      },
    })
    expect(versionFrom(json, 'feature-dev', '/x')).toBe('1.30.1')
    expect(versionFrom(json, 'feature-dev', '/other')).toBe('1.0.0')
    expect(versionFrom('not json', 'feature-dev', '/x')).toBe(null)
    expect(versionFromPath('/h/.claude/plugins/cache/m/feature-dev/1.31.0/skills/tdd/SKILL.md', 'feature-dev')).toBe('1.31.0')
    expect(versionFromPath('C:\\h\\plugins\\cache\\m\\feature-dev\\2.0.0\\commands\\x.md', 'feature-dev')).toBe('2.0.0')
    expect(versionFromPath('/h/.claude/plugins/cache/m/other/1.0.0/skills/x/SKILL.md', 'feature-dev')).toBe(null)
    expect(versionFromPath('/src/feature-dev/skills/tdd/SKILL.md', 'feature-dev')).toBe(null)
    expect(versionFromPath(undefined, 'feature-dev')).toBe(null)
    expect(failureText(1, 'x failed')).toBe('plugin-recorder: 1 subagent failed this turn (last: x failed)')
  })

  test('band line is quiet with nothing running', async () => {
    expect(bandLine(EMPTY_RUN, 0)).toBe(null)
    const line = bandLine(
      {
        ...EMPTY_RUN,
        label: 'feature-dev:tdd',
        turnStartedAt: 0,
        done: 12,
        running: { a: { type: 'feature-dev:tdd-runner', startedAt: 34 * 60_000 } },
      },
      38 * 60_000,
    )
    expect(line).toBe('tdd · 12 subagents done · tdd-runner running 4m · turn 38m')
  })
})

describe('recording', () => {
  test('an Agent call is recorded with metadata only, and a failure toasts', async ($, on) => {
    const w = world(on)
    on('tool.call', { tool: 'Agent' }, () => ({ result: 'boom', isError: true as const, text: SECRET }))

    await $.tool.call({ tool: 'Agent', subagent_type: 'feature-dev:backend-explorer', prompt: SECRET, description: SECRET })

    const recs = lines(w)
    // No session.start fired, so the first record wrote one for its session.
    expect(recs.map(r => r.ev)).toEqual(['session.start', 'agent'])
    expect(recs[1]).toMatchObject({
      v: 1,
      sid: SID,
      ev: 'agent',
      subagent_type: 'feature-dev:backend-explorer',
      plugin: 'feature-dev',
      status: 'error',
    })
    const path = [...w.files.keys()][0]!
    expect(path).toBe(`/home/u/.claude/plugins/data/plugin-recorder-inline/sessions/${SID}.jsonl`)
    const raw = [...w.files.values()].join('')
    expect(raw.includes(SECRET)).toBe(false)
    expect(raw.includes('/work/')).toBe(false)
    expect(w.toasts).toEqual(['plugin-recorder: 1 subagent failed this turn (last: feature-dev:backend-explorer failed)'])
    expect(w.toastOpts).toEqual([{ place: 'bar', key: 'failures' }])
  })

  test('a successful sync call does not toast and appends, never overwrites', async ($, on) => {
    const w = world(on)
    on('tool.call', { tool: 'Agent' }, () => ({ result: { status: 'completed', agentId: 'ag1', totalToolUseCount: 3 } }))

    await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', prompt: 'p', description: 'd' })
    await w.clock.advance(5_000)
    await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', prompt: 'p', description: 'd' })

    const recs = lines(w).filter(r => r.ev === 'agent')
    expect(recs).toHaveLength(2)
    expect(recs[1]).toMatchObject({ ev: 'agent', status: 'completed', plugin: null, toolUses: 3, agentId: 'ag1' })
    expect(w.toasts).toEqual([])
  })

  test('a typed plugin skill is recorded once, with its project as a basename', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('command.run', () => ({ text: '' }))
    on('skill.prompt', ($, e) => ({ text: e.text }))

    await $.session.start({ cwd: CWD, surface: null, isInteractive: false })
    await $.command.run({
      command: 'feature-dev:tdd',
      args: SECRET,
      origin: { kind: 'composer' },
      presentation: { isFullscreen: false, columns: 120 },
    })
    await $.skill.prompt({ skill: 'feature-dev:tdd', text: SECRET })
    await $.skill.prompt({ skill: 'my-private-skill', text: SECRET })

    const recs = lines(w)
    expect(recs.map(r => r.ev)).toEqual(['session.start', 'invoke'])
    expect(recs[0]).toMatchObject({ project: 'my-project', interactive: false })
    expect(recs[1]).toMatchObject({ kind: 'command', plugin: 'feature-dev', name: 'feature-dev:tdd' })
    expect([...w.files.values()].join('').includes(SECRET)).toBe(false)
  })

  test('a skill Claude invokes is recorded even when skill.prompt never reaches the plugin', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('tool.call', { tool: 'Skill' }, () => ({ result: { success: true, commandName: 'feature-dev:tdd' } }))

    await $.session.start({ cwd: CWD, surface: null, isInteractive: false })
    await $.tool.call({ tool: 'Skill', skill: 'feature-dev:tdd', args: SECRET })
    await $.tool.call({ tool: 'Skill', skill: 'my-private-skill' })

    const recs = lines(w)
    expect(recs.map(r => r.ev)).toEqual(['session.start', 'invoke'])
    expect(recs[1]).toMatchObject({ kind: 'skill', plugin: 'feature-dev', name: 'feature-dev:tdd' })
    expect([...w.files.values()].join('').includes(SECRET)).toBe(false)
  })

  test('a skill that reaches both tool.call and skill.prompt is recorded once', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('tool.call', { tool: 'Skill' }, () => ({ result: { success: true, commandName: 'feature-dev:tdd' } }))
    on('skill.prompt', ($, e) => ({ text: e.text }))

    await $.session.start({ cwd: CWD, surface: null, isInteractive: false })
    await $.tool.call({ tool: 'Skill', skill: 'feature-dev:tdd' })
    await $.skill.prompt({ skill: 'feature-dev:tdd', text: SECRET })

    expect(lines(w).filter(r => r.ev === 'invoke')).toHaveLength(1)
  })
})

describe('lifecycle', () => {
  test('after /clear the new session id still gets a session.start row', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('session.end', ($, e) => ({ sessionId: e.sessionId }))
    on('tool.call', { tool: 'Agent' }, () => ({ result: { status: 'completed', agentId: 'ag1' } }))

    await $.session.start({ cwd: CWD, surface: null, isInteractive: true })
    await $.session.end({ reason: 'clear', sessionId: SID, resume: { id: SID } })
    // The process goes on under a new id and no session.start fires.
    w.setSid('sess-2')
    await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', prompt: 'p', description: 'd' })

    const recs = lines(w)
    const first = recs.filter(r => r.sid === SID).map(r => r.ev)
    expect(first).toEqual(['session.start', 'session.end'])
    const second = recs.filter(r => r.sid === 'sess-2')
    expect(second.map(r => r.ev)).toEqual(['session.start', 'agent'])
    expect(second[0]).toMatchObject({ project: 'my-project', interactive: true, implicit: true })
    expect(w.files.has(`/home/u/.claude/plugins/data/plugin-recorder-inline/sessions/sess-2.jsonl`)).toBe(true)
  })

  test('a second session.start for the same id writes no second row', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    await $.session.start({ cwd: CWD, surface: null, isInteractive: false })
    await $.session.start({ cwd: CWD, surface: null, isInteractive: false })
    expect(lines(w).map(r => r.ev)).toEqual(['session.start'])
  })

  test('a second session.start does not start a second redraw timer', async ($, on) => {
    const w = world(on)
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('tool.call', { tool: 'Agent' }, () => ({ result: { status: 'async_launched', agentId: 'bg1' } }))
    let redraws = 0
    on('ui.invalidate', () => {
      redraws++
      return { value: undefined }
    })

    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    // Something running, so each tick redraws.
    await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', prompt: 'p', description: 'd' })
    await w.clock.advance(15_000)
    await w.clock.settle()

    expect(redraws).toBe(1)
  })

  test('a file near the write cap is continued in a new one, nothing lost', async ($, on) => {
    const w = world(on, { PLUGIN_RECORDER_MAX_FILE_BYTES: '700' })
    on('tool.call', { tool: 'Agent' }, () => ({ result: { status: 'completed', agentId: 'ag1' } }))

    for (let i = 0; i < 6; i++) {
      await w.clock.advance(1_000)
      await $.tool.call({ tool: 'Agent', subagent_type: 'Explore', prompt: 'p', description: 'd' })
    }

    const files = [...w.files.entries()].filter(([p]) => p.includes('/sessions/'))
    expect(files.length).toBeGreaterThan(1)
    for (const [, text] of files) expect(new TextEncoder().encode(text).length <= 700).toBe(true)
    const recs = lines(w)
    expect(recs.filter(r => r.ev === 'agent')).toHaveLength(6)
    expect(recs.filter(r => r.ev === 'session.start')).toHaveLength(1)
  })

  test('who stopped a turn is recorded', async ($, on) => {
    const w = world(on)
    on('session.stop', ($, e) => ({ isTurnRunning: e.isTurnRunning }))
    await $.session.stop({ isTurnRunning: true, source: 'user', via: 'terminal' })
    expect(lines(w).filter(r => r.ev === 'stop')).toEqual([
      expect.objectContaining({ source: 'user', via: 'terminal', turnRunning: true }),
    ])
  })

  test('a background subagent still running when the session goes idle is recorded as lost', async ($, on) => {
    const w = world(on)
    on('tool.call', { tool: 'Agent' }, () => ({ result: { status: 'async_launched', agentId: 'bg1' } }))
    on('session.state', ($, e) => ({ status: e.status }))

    await $.tool.call({ tool: 'Agent', subagent_type: 'feature-dev:tdd-runner', prompt: 'p', description: 'd' })
    await $.session.state({ status: 'busy' })
    expect(lines(w).filter(r => r.status === 'lost')).toHaveLength(0)
    await w.clock.advance(60_000)
    await $.session.state({ status: 'idle' })

    expect(lines(w).filter(r => r.status === 'lost')).toEqual([
      expect.objectContaining({ ev: 'agent', subagent_type: 'feature-dev:tdd-runner', durationMs: 60_000 }),
    ])
    // Settled: a second idle records nothing more.
    await $.session.state({ status: 'idle' })
    expect(lines(w).filter(r => r.status === 'lost')).toHaveLength(1)
  })

  test('failures in one turn share one bar line with a count', async ($, on) => {
    const w = world(on)
    on('tool.call', { tool: 'Agent' }, () => ({ result: 'boom', isError: true as const }))

    await $.tool.call({ tool: 'Agent', subagent_type: 'a:one', prompt: 'p', description: 'd' })
    await $.tool.call({ tool: 'Agent', subagent_type: 'a:two', prompt: 'p', description: 'd' })

    expect(w.toasts).toEqual([
      'plugin-recorder: 1 subagent failed this turn (last: a:one failed)',
      'plugin-recorder: 2 subagents failed this turn (last: a:two failed)',
    ])
    expect(new Set(w.toastOpts.map(o => o.key))).toEqual(new Set(['failures']))
  })

  test('a skill loaded from the plugin cache records that version, never the path', async ($, on) => {
    const w = world(on)
    on('skill.prompt', ($, e) => ({ text: e.text }))
    const path = '/home/u/.claude/plugins/cache/mkt/feature-dev/9.9.9/skills/tdd/SKILL.md'
    await $.skill.prompt({ skill: 'feature-dev:tdd', text: SECRET, pluginName: 'feature-dev', path })

    const inv = lines(w).filter(r => r.ev === 'invoke')
    expect(inv).toEqual([expect.objectContaining({ name: 'feature-dev:tdd', version: '9.9.9' })])
    const raw = [...w.files.values()].join('')
    expect(raw.includes('/plugins/cache/')).toBe(false)
    expect(raw.includes(SECRET)).toBe(false)
  })
})

describe('versions', () => {
  test('a skill.prompt raised inside a typed command gives the command its loaded version', async ($, on) => {
    const w = world(on)
    const path = '/home/u/.claude/plugins/cache/mkt/feature-dev/9.9.9/skills/tdd/SKILL.md'
    on('skill.prompt', ($, e) => ({ text: e.text }))
    // Beneath the plugin: the command expands its skill before it returns.
    const raise = $
    on('command.run', async () => {
      await raise.skill.prompt({ skill: 'feature-dev:tdd', text: SECRET, pluginName: 'feature-dev', path })
      return { text: '' }
    })

    await $.command.run({
      command: 'feature-dev:tdd',
      args: SECRET,
      origin: { kind: 'composer' },
      presentation: { isFullscreen: false, columns: 120 },
    })

    const inv = lines(w).filter(r => r.ev === 'invoke')
    expect(inv).toEqual([expect.objectContaining({ kind: 'command', name: 'feature-dev:tdd', version: '9.9.9' })])
    expect([...w.files.values()].join('').includes('/plugins/cache/')).toBe(false)
  })
})

describe('band', () => {
  test('quiet when idle, shows a running subagent', async ($, on) => {
    world(on)
    // The engine's own band beneath the plugin: an empty Box.
    on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
      const { Box } = $.ui.resolve(e)
      return h(Box, { key: 'engine' }) as RenderElement
    })
    // Hold an Agent call open so it counts as running while we draw.
    let release: () => void = () => {}
    const held = new Promise<void>(r => {
      release = r
    })
    let reached: () => void = () => {}
    const isReached = new Promise<void>(r => {
      reached = r
    })
    // Beneath the plugin: by the time this runs, the plugin has marked the call running.
    on('tool.call', { tool: 'Agent' }, async () => {
      reached()
      await held
      return { result: { status: 'completed', agentId: 'ag2' } }
    })
    const props = {
      hasSurvey: false,
      isCollapsed: false,
      isWorking: true,
      maxRows: 10,
      bodyColumns: 100,
      scroll: { offset: 0, bodyRows: 9 },
      view: {},
    }

    const idle = await $.ui.mount({ plugin: 'plugin-recorder', surface: 'terminal', component: 'AbovePrompt', props })
    expect(await idle.find({ type: 'Text', text: /subagents? done/ })).toBe(undefined)
    expect(await idle.find({ key: 'engine' })).toBeDefined()
    await idle.unmount()

    // Hold an Agent call open so it counts as running while we draw.
    const call = $.tool.call({ tool: 'Agent', subagent_type: 'feature-dev:tdd-runner', prompt: 'p', description: 'd' })
    await isReached

    const busy = await $.ui.mount({ plugin: 'plugin-recorder', surface: 'terminal', component: 'AbovePrompt', props })
    expect(await busy.find({ key: 'band' })).toBeDefined()
    expect((await busy.find({ type: 'Text', text: /subagents? done/ }))?.text).toMatch(
      /^0 subagents done · tdd-runner running 0s$/,
    )
    await busy.unmount()

    release()
    await call
  })
})
