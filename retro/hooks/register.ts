import type { Register } from 'claude-code'

import { commandArgs, commandText } from './memory-check'
import { pluginRunsArgs, pluginRunsText } from './plugin-runs'

const COMMANDS = [
  {
    name: 'memory-check',
    description: 'Flag auto-memory files that may be stale (retro memory-check.sh)',
    argumentHint: '[--days N] [--json] [--quiet-unless-stale]',
  },
  {
    name: 'plugin-runs',
    description: "How one plugin behaved across projects, from plugin-recorder's files (retro plugin-runs.sh)",
    argumentHint: '<plugin> [--days N] [--project P]',
  },
]

type Registration = { dispose?: () => Promise<void> }

const errorText = (error: unknown): string => (error instanceof Error ? error.message : String(error))

// /memory-check and /plugin-runs: each runs one of retro's scripts and shows its
// output as the command's reply. No Claude turn, no model call.
export const register: Register = on => {
  // session.start can arrive twice for one session (since 2.1.334, when the
  // plugin finishes loading after the session started). The handles from the
  // last registration are disposed before registering again, so a second start
  // never leaves a stale entry behind. dispose() exists from 2.1.333 on.
  let registered: Registration[] = []

  on('session.start', async ($, e, next) => {
    const previous = registered
    registered = []
    for (const handle of previous) {
      try {
        if (typeof handle?.dispose === 'function') await handle.dispose()
      } catch {
        // Already gone (a reload drops it): nothing to undo.
      }
    }
    for (const spec of COMMANDS) {
      try {
        registered.push(await $.command.register(spec))
      } catch {
        // A refused name must not stop the other command from registering.
      }
    }

    return next(e)
  })

  on('command.run', { command: 'memory-check' }, async ($, e) => {
    const script = `${$.plugin.root}/scripts/memory-check.sh`
    const argv = ['bash', script, ...commandArgs(e.args)]
    try {
      const run = await $.process.run(argv, { timeoutMs: 120_000, stdin: '' })

      return { text: commandText(run) }
    } catch (error) {
      return { text: `memory-check did not finish: ${errorText(error)}` }
    }
  })

  // The report is for the person: isTextDisplayOnly keeps it out of Claude's
  // context (2.1.326+; earlier versions ignore the field and Claude reads it).
  on('command.run', { command: 'plugin-runs' }, async ($, e) => {
    const script = `${$.plugin.root}/scripts/plugin-runs.sh`
    const argv = ['bash', script, ...pluginRunsArgs(e.args)]
    try {
      const run = await $.process.run(argv, { timeoutMs: 120_000, stdin: '' })

      return { text: pluginRunsText(run), isTextDisplayOnly: true as const }
    } catch (error) {
      return { text: `plugin-runs did not finish: ${errorText(error)}`, isTextDisplayOnly: true as const }
    }
  })
}
