// plugin-recorder: metadata-only log of plugin runs, a subagent progress band,
// and an immediate toast when a subagent call fails.
//
// Privacy rule for every record below: names, counts, durations and statuses
// only. Never prompt text, tool inputs other than subagent_type, results,
// file contents, or a full path (the project is its basename).

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { RecorderRun } from '../types'
import {
  EMPTY_RUN,
  MAX_FILE_BYTES,
  SCHEMA_VERSION,
  bandLine,
  basename,
  byteLength,
  dataDirFor,
  failureText,
  pluginOf,
  versionFrom,
  versionFromPath,
} from './lib'

const RUN = atom({ plugin: 'plugin-recorder', key: 'run' } as const, EMPTY_RUN)

// A label is attributed to the turn that starts right after it was invoked.
const LABEL_CARRY_MS = 10_000
// command.run and skill.prompt both fire for a typed /plugin:skill.
const DEDUPE_MS = 5_000
const TICK_MS = 15_000
const TOAST_MS = 15_000
// The bar line's name among this plugin's own ([A-Za-z0-9_-] only).
const FAILURE_KEY = 'failures'

type Record = { [k: string]: unknown }

// Module state is rebuilt on hot reload; the file is re-read before the
// first append, so nothing already written is lost.
const buffers = new Map<string, { text: string; bytes: number }>()
// sid -> the file its records currently go to (it moves on rotation).
const current = new Map<string, string>()
let queue: Promise<void> = Promise.resolve()
let dataDir: Promise<string> | null = null
let installed: Promise<string> | null = null
let ccVersion: Promise<string | null> | null = null
let lastInvoke: { name: string; at: number } | null = null
// plugin -> version read from the path of a file Claude Code loaded from it.
const loaded = new Map<string, string>()
// A command whose own record waits for next(e): a skill.prompt inside it is
// recorded under the command's kind. name -> kind.
const outer = new Map<string, 'command' | 'skill'>()
// Timers stop on reload, not on a second session.start: one ticker per module.
let ticker: Timer | null = null

async function configDir($: EngineInterface): Promise<string> {
  const explicit = await $.env.get('CLAUDE_CONFIG_DIR')
  if (explicit) return explicit
  const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE')) ?? ''
  return `${home}/.claude`
}

function resolveDataDir($: EngineInterface): Promise<string> {
  const name = $.plugin.name
  const root = $.plugin.root
  dataDir ??= configDir($).then(c => dataDirFor(c, name, root))
  return dataDir
}

async function pluginVersion($: EngineInterface, plugin: string): Promise<string | null> {
  const seen = loaded.get(plugin)
  if (seen) return seen
  installed ??= configDir($)
    .then(c => $.fs.read(`${c}/plugins/installed_plugins.json`))
    .then(t => (typeof t === 'string' ? t : ''))
    .catch(() => '')
  try {
    return versionFrom(await installed, plugin, await $.session.cwd())
  } catch {
    return null
  }
}

function claudeCodeVersion($: EngineInterface): Promise<string | null> {
  // A host without a version answer must not cost the session.start record.
  ccVersion ??= $.session
    .version()
    .then(v => v.version)
    .catch(() => null)
  return ccVersion
}

async function maxFileBytes($: EngineInterface): Promise<number> {
  // Overrides MAX_FILE_BYTES, so a test can rotate without writing megabytes.
  // $.env.get takes a literal name (the validator lists what a module reads).
  const raw = await $.env.get('PLUGIN_RECORDER_MAX_FILE_BYTES').catch(() => undefined)
  const n = raw ? Number(raw) : NaN
  return Number.isFinite(n) && n > 0 ? n : MAX_FILE_BYTES
}

// A continuation file never reuses a name: two rotations can land in one ms.
async function freshPath($: EngineInterface, stem: string): Promise<string> {
  for (let i = 0; ; i++) {
    const path = i === 0 ? `${stem}.jsonl` : `${stem}-${i}.jsonl`
    if (!buffers.has(path) && !(await $.fs.exists(path))) return path
  }
}

type RecordOpts = {
  /** Write under this session id instead of $.session.id() (session.end). */
  sid?: string
}

// One file per session, one writer per process: appends are serialized
// through `queue`, so concurrent hooks never interleave a read-modify-write.
//
// Every session's file starts with a session.start row, which is what tags
// its records with a project. After /clear no session.start fires for the
// new session id, so the first record under an id that has none writes it.
function record($: EngineInterface, fields: Record, opts: RecordOpts = {}): Promise<void> {
  const job = async () => {
    const sid = opts.sid ?? (await $.session.id())
    const now = await $.clock.now()
    const dir = await resolveDataDir($)
    const max = await maxFileBytes($)

    const out: Record[] = []
    const run = await read($, RUN)
    if (run.startedFor !== sid) {
      await update($, RUN, r => ({ ...r, startedFor: sid }))
      if (fields.ev !== 'session.start') {
        out.push({
          ev: 'session.start',
          project: basename(await $.session.cwd()),
          interactive: run.interactive,
          cc: await claudeCodeVersion($),
          implicit: true,
        })
      }
    } else if (fields.ev === 'session.start') {
      // A reload or a second session.start for a session already started.
      return
    }
    out.push(fields)

    let path = current.get(sid)
    if (path === undefined) {
      path = `${dir}/sessions/${sid}.jsonl`
      let text = ''
      if (await $.fs.exists(path)) {
        try {
          const prev = await $.fs.read(path)
          text = typeof prev === 'string' ? prev : ''
        } catch {
          // Unreadable (over the 4 MiB read cap): start a second file rather
          // than overwrite the first. Retro reads every *.jsonl.
          path = await freshPath($, `${dir}/sessions/${sid}.${now}`)
        }
      }
      buffers.set(path, { text, bytes: byteLength(text) })
      current.set(sid, path)
    }

    for (const f of out) {
      const line = `${JSON.stringify({ v: SCHEMA_VERSION, ts: new Date(now).toISOString(), sid, ...f })}\n`
      const size = byteLength(line)
      let buf = buffers.get(path) ?? { text: '', bytes: 0 }
      if (buf.bytes > 0 && buf.bytes + size > max) {
        // Every line already in the full file was written by an earlier call.
        buffers.delete(path)
        path = await freshPath($, `${dir}/sessions/${sid}.${now}`)
        buf = { text: '', bytes: 0 }
        current.set(sid, path)
      }
      buf = { text: buf.text + line, bytes: buf.bytes + size }
      buffers.set(path, buf)
      await $.fs.write(path, buf.text)
    }
  }
  queue = queue.then(job).catch(err => {
    $.ui.log(`plugin-recorder: write failed (${String(err).slice(0, 80)})`, { to: 'debug' })
  })
  return queue
}

// One line on the notification bar, replaced in place: a fan-out of failures
// reads as a count, not as toasts covering each other. `failed` is this turn's.
async function failureToast($: EngineInterface, last: string): Promise<void> {
  const failed = Math.max(1, (await read($, RUN)).failed)
  try {
    $.ui.toast(failureText(failed, last), { place: 'bar', key: FAILURE_KEY, timeoutMs: TOAST_MS })
  } catch {
    // No surface (claude -p): the record is the only trace, by design.
  }
}

// The label goes on the run at once, so a turn that starts right after is
// attributed to it, even when the record itself is written later.
async function labelled($: EngineInterface, name: string): Promise<boolean> {
  if (!pluginOf(name)) return false
  const now = await $.clock.now()
  if (lastInvoke && lastInvoke.name === name && now - lastInvoke.at < DEDUPE_MS) return false
  lastInvoke = { name, at: now }
  await update($, RUN, r => ({ ...r, label: name, labelAt: now }))
  return true
}

async function invoked(
  $: EngineInterface,
  kind: 'command' | 'skill',
  name: string,
  version: string | null = null,
): Promise<void> {
  if (!(await labelled($, name))) return
  await writeInvoke($, kind, name, version)
}

async function writeInvoke(
  $: EngineInterface,
  kind: 'command' | 'skill',
  name: string,
  version: string | null,
): Promise<void> {
  const plugin = pluginOf(name)
  if (!plugin) return
  await record($, { ev: 'invoke', kind, plugin, name, version: version ?? (await pluginVersion($, plugin)) })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const res = await next(e)
    try {
      await update($, RUN, r => ({ ...r, interactive: r.interactive ?? e.isInteractive }))
      // record() skips it when this session id already has one.
      await record($, {
        ev: 'session.start',
        project: basename(e.cwd),
        interactive: e.isInteractive,
        cc: await claudeCodeVersion($),
      })
      if (e.isInteractive) {
        // Redraw the band while something runs, so its minutes move.
        ticker?.cancel()
        ticker = $.clock.every(TICK_MS, () => {
          void read($, RUN).then(r => {
            if (Object.keys(r.running).length > 0) $.ui.invalidate('ui.render')
          })
        })
      }
    } catch {
      // Recording must never break the session.
    }
    return res
  })

  on('session.end', async ($, e, next) => {
    try {
      // After /clear the process goes on under a new id: name the ending one.
      await record($, { ev: 'session.end', reason: e.reason }, { sid: e.sessionId })
      await update($, RUN, r => ({ ...EMPTY_RUN, interactive: r.interactive }))
    } catch {}
    return next(e)
  })

  // The record waits for next(e) (measured on 2.1.337: command.run returns
  // before the turn starts), so a skill.prompt raised inside it, which knows
  // the loaded version, writes it first under the command's kind.
  on('command.run', async ($, e, next) => {
    let fresh = false
    try {
      fresh = await labelled($, e.command)
      if (fresh) outer.set(e.command, 'command')
    } catch {}
    try {
      return await next(e)
    } finally {
      try {
        if (fresh && outer.delete(e.command)) await writeInvoke($, 'command', e.command, null)
      } catch {}
    }
  })

  on('skill.prompt', async ($, e, next) => {
    try {
      const plugin = e.pluginName ?? pluginOf(e.skill)
      const version = plugin ? versionFromPath(e.path, plugin) : null
      if (plugin && version) loaded.set(plugin, version)
      const kind = outer.get(e.skill)
      if (kind && outer.delete(e.skill)) await writeInvoke($, kind, e.skill, version)
      else await invoked($, 'skill', e.skill, version)
    } catch {}
    return next(e)
  })

  // A skill Claude invokes also arrives here. skill.prompt alone is not enough:
  // a plugin hooked on it earlier in the chain can pass the event on past this
  // one, and the invocation is then never recorded. invoked() dedupes the two.
  on('tool.call', { tool: 'Skill' }, async ($, e, next) => {
    if (e.tool !== 'Skill') return next(e)
    try {
      await invoked($, 'skill', e.skill)
    } catch {}
    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    try {
      const now = await $.clock.now()
      await update($, RUN, r => ({
        ...r,
        label: r.label && now - r.labelAt < LABEL_CARRY_MS ? r.label : null,
        turnStartedAt: now,
        done: 0,
        failed: 0,
      }))
    } catch {}
    return next(e)
  })

  // A spawn the engine refuses never reaches the Agent tool's own result.
  on('agent.spawn', async ($, e, next) => {
    const res = await next(e)
    try {
      if (res.deny !== undefined) {
        await update($, RUN, r => ({ ...r, failed: r.failed + 1 }))
        await record($, { ev: 'agent.spawn', subagent_type: e.subagentType, plugin: pluginOf(e.subagentType), status: 'denied' })
        await failureToast($, `${e.subagentType} refused at spawn`)
      } else if (res.agentId) {
        const id = res.agentId
        await update($, RUN, r => ({ ...r, agentTypes: { ...r.agentTypes, [id]: e.subagentType } }))
      }
    } catch {}
    return res
  })

  on('tool.call', { tool: 'Agent' }, async ($, e, next) => {
    if (e.tool !== 'Agent') return next(e)
    const type = e.subagent_type ?? 'general-purpose'
    const callId = e.tool_use_id ?? `call-${Math.random().toString(36).slice(2)}`
    const startedAt = await $.clock.now()
    const ctx = (await read($, RUN)).label
    await update($, RUN, r => ({ ...r, running: { ...r.running, [callId]: { type, startedAt } } }))

    let res: Awaited<ReturnType<typeof next>> | undefined
    let threw: unknown = undefined
    try {
      res = await next(e)
    } catch (err) {
      threw = err
    }

    try {
      const now = await $.clock.now()
      const result = (res?.result ?? {}) as {
        status?: string
        agentId?: string
        totalDurationMs?: number
        totalToolUseCount?: number
        totalTokens?: number
      }
      const status =
        threw !== undefined ? 'error'
        : res?.deny !== undefined ? 'denied'
        : res?.isError === true ? 'error'
        : (result.status ?? 'completed')
      const isAsync = status === 'async_launched'
      const isFailed = status === 'error' || status === 'denied'

      await update($, RUN, r => {
        const running = { ...r.running }
        const entry = running[callId]
        delete running[callId]
        if (isAsync && result.agentId && entry) running[result.agentId] = entry
        const agentTypes = result.agentId ? { ...r.agentTypes, [result.agentId]: type } : r.agentTypes
        return {
          ...r,
          running,
          agentTypes,
          done: r.done + (isFailed || isAsync ? 0 : 1),
          failed: r.failed + (isFailed ? 1 : 0),
        }
      })

      await record($, {
        ev: 'agent',
        subagent_type: type,
        plugin: pluginOf(type),
        ctx,
        status,
        durationMs: now - startedAt,
        agentId: result.agentId ?? null,
        inSubagent: e.agentId !== undefined,
        toolUses: result.totalToolUseCount ?? null,
        tokens: result.totalTokens ?? null,
      })

      if (isFailed) await failureToast($, `${type} ${status === 'denied' ? 'denied' : 'failed'}`)
    } catch {}

    if (threw !== undefined) throw threw
    return res!
  })

  on('turn.complete', async ($, e, next) => {
    try {
      const run = await read($, RUN)
      const type = e.agentId ? (run.agentTypes[e.agentId] ?? null) : null
      const u = e.usage
      await record($, {
        ev: 'turn',
        agentId: e.agentId ?? null,
        subagent_type: type,
        ctx: run.label,
        reason: e.reason,
        durationMs: e.durationMs,
        model: u?.model ?? null,
        usage: u
          ? {
              in: u.input_tokens,
              out: u.output_tokens,
              cacheRead: u.cache_read_input_tokens ?? 0,
              cacheWrite: u.cache_creation_input_tokens ?? 0,
            }
          : null,
      })

      const agentId = e.agentId
      if (agentId && run.running[agentId]) {
        // A background subagent finished: settle it the way a sync call is.
        const isFailed = e.reason === 'error'
        await update($, RUN, r => {
          const running = { ...r.running }
          delete running[agentId]
          return { ...r, running, done: r.done + (isFailed ? 0 : 1), failed: r.failed + (isFailed ? 1 : 0) }
        })
        if (isFailed) await failureToast($, `${type ?? agentId} ended with an error`)
      } else if (!agentId) {
        await update($, RUN, r => ({ ...r, turnStartedAt: null }))
      }
    } catch {}
    return next(e)
  })

  // Who stopped a turn: metadata only, never what was running.
  on('session.stop', async ($, e, next) => {
    const res = await next(e)
    try {
      await record($, { ev: 'stop', source: e.source ?? null, via: e.via ?? null, turnRunning: e.isTurnRunning })
    } catch {}
    return res
  })

  // A background subagent that never reports turn.complete would stay running
  // in the band. `idle` means no turn and no background agent runs, so
  // whatever is still listed is lost: settle it and say so in the log.
  on('session.state', async ($, e, next) => {
    const res = await next(e)
    try {
      if (e.status === 'idle') {
        const run = await read($, RUN)
        const lost = Object.values(run.running)
        if (lost.length > 0) {
          await update($, RUN, r => ({ ...r, running: {} }))
          const now = await $.clock.now()
          for (const entry of lost) {
            await record($, {
              ev: 'agent',
              subagent_type: entry.type,
              plugin: pluginOf(entry.type),
              ctx: run.label,
              status: 'lost',
              durationMs: now - entry.startedAt,
            })
          }
        }
      }
    } catch {}
    return res
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const run: RecorderRun = await read($, RUN)
    const line = bandLine(run, await $.clock.now())
    if (line === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box key="band">
        <Text dimColor wrap="truncate">
          {line}
        </Text>
      </Box>
    )
  })
}
