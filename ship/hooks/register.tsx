// ship's CI band: while /ship's `gh feedback watch <n>` runs in the
// background, a band above the prompt counts the PR's finished checks: one
// text line with a text bar in the terminal, a Progress element elsewhere.
//
// Polls `gh pr checks <n> --json bucket,name` once a minute, notifies when
// every check has finished, and stops at completion, after 30 minutes (the
// watcher's own cap), or at session end. When gh fails the band is hidden and
// the next poll tries again. Writes nothing: every value lives in $.state.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { CiBand } from '../types'
import {
  CAP_MS,
  EMPTY_CI,
  ciSegments,
  FIRST_POLL_MS,
  POLL_MS,
  countChecks,
  doneMessage,
  isComplete,
  parseWatchPr,
  valueText,
} from './lib'

const CI = atom({ plugin: 'ship', key: 'ci' } as const, EMPTY_CI)

const GH_TIMEOUT_MS = 20_000

// One poller per loaded module. A reload drops the timers; session.start
// starts them again from $.state.
let timers: Array<{ cancel(): void }> = []
let polling = false

function stopPolling(): void {
  for (const t of timers) t.cancel()
  timers = []
}

/** Starts the poller unless one runs already: never two for one session. */
function startPolling($: EngineInterface): void {
  if (timers.length > 0) return
  timers = [$.clock.after(FIRST_POLL_MS, () => void poll($)), $.clock.every(POLL_MS, () => void poll($))]
}

async function poll($: EngineInterface): Promise<void> {
  if (polling) return
  polling = true
  try {
    const ci = await read($, CI)
    if (ci.pr === null || ci.finished) {
      stopPolling()
      return
    }
    if ((await $.clock.now()) - ci.startedAt >= CAP_MS) {
      stopPolling()
      await update($, CI, () => EMPTY_CI)
      return
    }

    let counts = null
    try {
      const r = await $.process.run(['gh', 'pr', 'checks', String(ci.pr), '--json', 'bucket,name'], {
        timeoutMs: GH_TIMEOUT_MS,
      })
      // Exit 8 (pending) and 1 (a check failed) still print the JSON.
      counts = countChecks(r.stdout)
    } catch {
      // gh missing or hung: no band this round.
    }

    // A newer watch replaced this one while gh ran.
    if ((await read($, CI)).pr !== ci.pr) return

    if (counts && isComplete(counts)) {
      stopPolling()
      await update($, CI, b => ({ ...b, counts, finished: true }))
      $.ui.notify(doneMessage(ci.pr, counts), { title: 'ship' }).catch(() => {})
      return
    }
    await update($, CI, b => ({ ...b, counts }))
  } catch {
    // A failed poll costs one round of the band, never the session.
  } finally {
    polling = false
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    try {
      const ci = await read($, CI)
      if (ci.pr !== null && !ci.finished) {
        if ((await $.clock.now()) - ci.startedAt < CAP_MS) startPolling($)
        else await update($, CI, () => EMPTY_CI)
      }
    } catch {
      // No band is better than a session that does not start.
    }
    return next(e)
  })

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    if (e.tool !== 'Bash' || !e.run_in_background) return next(e)
    const pr = parseWatchPr(e.command)
    if (pr === null) return next(e)

    const res = await next(e)
    if (res.deny !== undefined || res.isError) return res
    try {
      const ci = await read($, CI)
      // The same watch announced twice (a retried call): keep the poller.
      if (ci.pr === pr && !ci.finished && timers.length > 0) return res
      stopPolling()
      const startedAt = await $.clock.now()
      await update($, CI, () => ({ pr, startedAt, counts: null, finished: false }))
      startPolling($)
    } catch {
      // The band must never cost the tool call its result.
    }
    return res
  })

  on('prompt.submit', async ($, e, next) => {
    // The watcher's own exit re-invokes the session; keep the result for it.
    if (e.origin?.kind !== 'task-notification') {
      await update($, CI, b => (b.finished ? EMPTY_CI : b)).catch(() => {})
    }
    return next(e)
  })

  on('session.end', async ($, e, next) => {
    stopPolling()
    await update($, CI, () => EMPTY_CI).catch(() => {})
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const ci: CiBand = await read($, CI)
    if (ci.pr === null || ci.counts === null) return next(e)

    // Draw above whatever the plugins beneath and the engine draw, never instead.
    const below = await next(e)
    const { Box, Text, Progress } = $.ui.resolve(e)
    const c = ci.counts
    // The terminal keeps one line (a text bar): a Progress there takes two
    // full-width lines. Other surfaces draw the Progress element natively.
    const row =
      e.surface === 'terminal' ? (
        <Box key="ship-ci">
          {ciSegments(ci.pr, c, ci.finished).map((s, i) => (
            <Text key={`seg-${i}`} color={s.color} wrap="truncate">
              {s.text}
            </Text>
          ))}
        </Box>
      ) : (
        <Box key="ship-ci">
          <Progress
            key="ship-ci-progress"
            label={`PR #${ci.pr} checks`}
            value={c.done}
            max={c.total}
            valueText={valueText(c)}
            color={c.failed > 0 ? 'error' : ci.finished ? 'success' : undefined}
          />
        </Box>
      )
    return (
      <Box flexDirection="column">
        {row}
        {below}
      </Box>
    )
  })
}
