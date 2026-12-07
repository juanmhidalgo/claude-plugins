// second-opinion mod: a band above the prompt while one of this plugin's
// ask-*.sh scripts runs ("asking codex · 1m12s"). Those calls take 3-5
// minutes, and the band says which backend is being waited on and for how long.
//
// Display only: it never changes a tool call or its result. The info-log
// filtering stays in the skill's PostToolUse hook (skills/second-opinion/
// SKILL.md), which also runs where mods don't load. Where the band doesn't draw
// (claude -p, Agent SDK), Claude Code's own Bash row is the text fallback.
// Keeps the backend name and a start time in $.state; nothing in $.store.

import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { AskBand } from '../types'
import { askBackend, bandLine } from './lib'

const EMPTY: AskBand = { running: {} }
const BAND = atom({ plugin: 'second-opinion', key: 'asks' } as const, EMPTY)
const TICK_MS = 1_000

export const register: Register = on => {
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    if (e.tool !== 'Bash' || e.run_in_background) return next(e)
    const backend = askBackend(e.command, $.plugin.root)
    if (!backend) return next(e)

    const id = e.tool_use_id || `call-${Math.random().toString(36).slice(2)}`
    let timer: { cancel: () => void } | undefined
    try {
      const startedAt = await $.clock.now()
      await update($, BAND, b => ({ running: { ...b.running, [id]: { backend, startedAt } } }))
      timer = $.clock.every(TICK_MS, () => $.ui.invalidate('ui.render'))
    } catch {
      // The band must never cost the tool call: run it without one.
    }

    try {
      return await next(e)
    } finally {
      timer?.cancel()
      await update($, BAND, b => {
        const running = { ...b.running }
        delete running[id]
        return { running }
      }).catch(() => {})
    }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const runs = Object.values((await read($, BAND)).running)
    if (runs.length === 0) return next(e)
    const line = bandLine(runs, await $.clock.now())

    // Draw above whatever the plugins beneath and the engine draw, never instead.
    const below = await next(e)
    const { Box, Text } = $.ui.resolve(e)
    return Box({
      flexDirection: 'column',
      children: [
        Box({ key: 'second-opinion', children: [Text({ dimColor: true, wrap: 'truncate', children: [line] })] }),
        ...(below ? [below] : []),
      ],
    })
  })
}
