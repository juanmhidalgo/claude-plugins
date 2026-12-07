# Changelog

## [0.1.1] - 2026-12-07

### Fixed

- Skills Claude invokes are recorded again. The mod listened only on `skill.prompt`, and another plugin hooked on that event earlier in the chain (seen with `cc-plugin-sec-default`) passed it on past this one, so the invocation was lost and `/retro:session`'s plugin runs undercounted. The mod now also records on `tool.call` for the `Skill` tool; a skill that reaches both is recorded once. Verified live on 2.1.337 with the other plugin installed.
- `claude plugin validate --strict` passes: the band tests' `AbovePrompt` props lack `isCollapsed`, which the current mod types require (TS2741).

## [0.1.0] - 2026-10-02

### Added

- Mod (`hooks/register.tsx`) that records metadata-only events per session to `plugins/data/plugin-recorder-*/sessions/<session-id>.jsonl`: session start/end (cwd basename only), plugin command and skill invocations with the plugin's installed version, Agent tool calls (`subagent_type`, status, duration, tool-use and token totals), refused spawns, and turn completions (duration, reason, token usage, subagent type).
- Progress band above the prompt while subagents run: last plugin invocation, subagents done/failed this turn, the longest-running one and its age, and the turn's age. Quiet when nothing runs.
- Toast as soon as an Agent call errors or is denied, or a background subagent ends in an error.
- Tests (`tests/recorder.test.ts`, 6 passing under `claude plugin test`): the privacy rule (no prompt text or full path reaches disk), append-not-overwrite, command/skill de-duplication, and the band's quiet and busy states.

### Fixed (before release)

- `session.start` was not recorded when the host gave no `$.session.version()` answer: the failed call aborted the whole record. The version is now optional (`cc: null`).
- The band's key moved from its `Text` to its `Box`, where a mounted drawing keeps it.

### Verified

- A real `claude -p --plugin-dir plugin-recorder` run wrote `plugins/data/plugin-recorder-inline/sessions/<session-id>.jsonl` with `session.start`, `turn` and `session.end`, so the derived data directory and `$.fs.write` persistence work headless.

### Why

A retro over two weeks of sessions found the user pasting session IDs from other projects to reconstruct how a plugin behaved, multi-hour `/feature-dev:tdd` turns with dozens of subagents and no progress signal, and a batch of explorer subagents that failed to spawn unnoticed.
