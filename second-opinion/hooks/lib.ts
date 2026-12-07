// Pure helpers for the second-opinion band: which backend a Bash command asks,
// and the text the band shows. No mods API here, so tests call them directly.

import type { AskRun, Backend } from '../types'

const escapeRegExp = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * The backend a Bash command runs, when the command invokes this plugin's own
 * `<root>/scripts/ask-<backend>.sh` by its absolute path (the path the skill
 * hands the model once `${CLAUDE_PLUGIN_ROOT}` is substituted). Anything else,
 * including an ask-*.sh from another directory, is null.
 */
export function askBackend(command: string, root: string): Backend | null {
  const base = root.replace(/\/+$/, '')
  if (!base) return null
  const re = new RegExp(
    `(?:^|[\\s;&|('"])${escapeRegExp(base)}/scripts/ask-(codex|gemini|claude|copilot)\\.sh(?=$|[\\s;&|)'"<>])`,
  )
  const m = re.exec(command)
  return m ? (m[1] as Backend) : null
}

const pad2 = (n: number): string => String(n).padStart(2, '0')

export function formatDuration(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m${pad2(s % 60)}s`
  return `${Math.floor(s / 3600)}h${pad2(Math.floor((s % 3600) / 60))}m`
}

/** `asking codex · 1m12s`, one entry per running call, oldest first. */
export function bandLine(runs: AskRun[], now: number): string {
  return [...runs]
    .sort((a, b) => a.startedAt - b.startedAt)
    .map(r => `asking ${r.backend} · ${formatDuration(now - r.startedAt)}`)
    .join('   ')
}
