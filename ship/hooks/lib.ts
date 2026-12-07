// Pure helpers for ship's CI band: spotting the watcher command and counting
// `gh pr checks --json bucket,name` output. No `$` here, so every function is
// unit-testable.

import type { CiBand, CiCounts } from '../types'

export const EMPTY_CI: CiBand = { pr: null, startedAt: 0, counts: null, finished: false }

/** Poll interval; GitHub's check API is not worth hitting more often. */
export const POLL_MS = 60_000
/** First poll, shortly after the watcher starts. */
export const FIRST_POLL_MS = 5_000
/** The watcher's own cap (`gh feedback watch` exits 3 after 30 minutes). */
export const CAP_MS = 30 * 60_000

/**
 * The PR number of a `gh feedback watch <n>` command, or null. Matches the
 * command at command position only (optionally after `cd ... &&`), so a
 * mention inside an echo or a quoted string does not count.
 */
export function parseWatchPr(command: string): number | null {
  const unquoted = command.replace(/'[^']*'|"(?:[^"\\]|\\.)*"/g, ' Q ')
  for (const part of unquoted.split(/&&|\|\||[;|\n]/)) {
    const m = /^\s*gh\s+feedback\s+watch\s+(?:--\S+\s+)*#?(\d+)(?:\s|$)/.exec(part)
    if (m) {
      const n = Number(m[1])
      if (Number.isSafeInteger(n) && n > 0) return n
    }
  }
  return null
}

type CheckRow = { bucket?: unknown; name?: unknown }

/**
 * Counts from `gh pr checks <n> --json bucket,name`, or null when stdout is
 * not that JSON (gh failed, no checks reported yet, an old gh).
 */
export function countChecks(stdout: string): CiCounts | null {
  let rows: unknown
  try {
    rows = JSON.parse(stdout)
  } catch {
    return null
  }
  if (!Array.isArray(rows) || rows.length === 0) return null
  let done = 0
  let failed = 0
  for (const row of rows as CheckRow[]) {
    const bucket = typeof row?.bucket === 'string' ? row.bucket : 'pending'
    if (bucket !== 'pending') done += 1
    if (bucket === 'fail' || bucket === 'cancel') failed += 1
  }
  return { total: rows.length, done, failed }
}

/** Every check has a final bucket. */
export function isComplete(c: CiCounts | null): boolean {
  return c !== null && c.total > 0 && c.done === c.total
}

/** The figure next to the bar: `3/7`, `· 1 failed` when any did. */
export function valueText(c: CiCounts): string {
  return c.failed > 0 ? `${c.done}/${c.total} · ${c.failed} failed` : `${c.done}/${c.total}`
}

/** The notification text once every check has finished. */
export function doneMessage(pr: number, c: CiCounts): string {
  return c.failed > 0
    ? `PR #${pr}: ${c.failed} of ${c.total} checks failed`
    : `PR #${pr}: all ${c.total} checks passed`
}

/** A text bar, the same glyphs as test-progress's terminal band. */
export function progressBar(done: number, total: number, width = 10): string {
  const filled = total > 0 ? Math.max(0, Math.min(width, Math.floor((done / total) * width))) : 0
  return '█'.repeat(filled) + '░'.repeat(width - filled)
}

export type Segment = { text: string; color?: 'error' | 'success' }

/**
 * The terminal's one line: `PR #42 checks ███░░░░░░░ 3/7 · 1 failed`. The bar
 * takes the error color once a check failed and the success color when every
 * check passed, as the Progress does elsewhere.
 */
export function ciSegments(pr: number, c: CiCounts, finished: boolean): Segment[] {
  const barColor = c.failed > 0 ? 'error' : finished ? 'success' : undefined
  const out: Segment[] = [
    { text: `PR #${pr} checks ` },
    barColor ? { text: progressBar(c.done, c.total), color: barColor } : { text: progressBar(c.done, c.total) },
    { text: ` ${c.done}/${c.total}` },
  ]
  if (c.failed > 0) out.push({ text: ' · ' }, { text: `${c.failed} failed`, color: 'error' })
  return out
}
