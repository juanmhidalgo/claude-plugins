// second-opinion's $.state contract: what the band reads. Session memory only;
// nothing here is written to $.store or to disk, and no prompt text is kept.

export type Backend = 'codex' | 'gemini' | 'claude' | 'copilot'

/** One ask-*.sh call the Bash tool is running now. */
export type AskRun = {
  backend: Backend
  /** Milliseconds since the epoch, from $.clock.now(). */
  startedAt: number
}

export type AskBand = {
  /** Running ask-*.sh calls keyed by tool_use_id. */
  running: { [id: string]: AskRun }
}

declare module 'claude-code' {
  interface PluginState {
    'second-opinion': { asks: AskBand }
  }
}
