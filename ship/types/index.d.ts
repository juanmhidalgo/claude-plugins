// ship's $.state contract: the CI band the mod draws while /ship's watcher
// runs. Session memory only; nothing here is written to $.store or to disk.

/** The checks of the PR being watched, as the last poll counted them. */
export type CiCounts = {
  total: number
  /** Checks whose bucket is no longer `pending`. */
  done: number
  /** Checks whose bucket is `fail` or `cancel`. */
  failed: number
}

export type CiBand = {
  /** The PR `gh feedback watch` was started for, or null when nothing is watched. */
  pr: number | null
  /** `$.clock.now()` when the watch started; the 30-minute cap counts from it. */
  startedAt: number
  /** The last successful poll, or null before one (or after gh failed). */
  counts: CiCounts | null
  /** Every check finished: polling stopped, the band shows the result. */
  finished: boolean
}

declare module 'claude-code' {
  interface PluginState {
    ship: { ci: CiBand }
  }
}
