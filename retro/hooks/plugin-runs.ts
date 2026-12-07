// Pure helpers for the /plugin-runs command, kept apart so tests import them.

import { commandArgs } from './memory-check'

/** plugin-runs.sh's arguments; with nothing typed, list the recorded plugins. */
export const pluginRunsArgs = (args: string): string[] => {
  const argv = commandArgs(args)

  return argv.length === 0 ? ['--list'] : argv
}

/** The command's reply for a finished plugin-runs.sh run. */
export const pluginRunsText = (run: { exitCode: number; stdout: string; stderr: string }): string => {
  if (run.exitCode !== 0) {
    return `plugin-runs failed (exit ${run.exitCode}): ${run.stderr.trim() || 'no error output'}`
  }
  const out = run.stdout.trim()

  return out === '' ? 'plugin-runs: nothing recorded.' : out
}
