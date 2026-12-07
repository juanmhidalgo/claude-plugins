# Changelog

## [0.2.0] - 2026-12-07

### Added

- `stop` records who stopped a turn (`source`, `via`, `turnRunning`), from the `session.stop` mod event. Metadata only.
- A background subagent that never reports `turn.complete` is cleared from the band when the session goes idle (`session.state`), and recorded as `{ev: "agent", status: "lost"}`.
- `invoke.version` comes from the path Claude Code loaded the skill from (`skill.prompt`'s `e.path`, `plugins/cache/<mkt>/<plugin>/<version>/...`) when it has one, so a session still running an older version after an update is attributed correctly; `installed_plugins.json` stays the fallback. Only the version segment is kept, never the path. A typed command's record now waits for the command to return (measured on 2.1.337: before its turn starts), so a `skill.prompt` raised inside it can supply that version.
- `engines: {"claude-code": ">=2.1.333"}` in `plugin.json`: the bar line and `session.state` need 2.1.333; an older Claude Code does not install or load the plugin.
- README: install lines.

### Changed

- Failed subagents show one keyed line on the notification bar (`place: "bar"`), replaced in place with this turn's count and the last failure, instead of one toast per failure covering the previous one.

### Fixed

- After `/clear` no `session.start` fires for the new session id, so its records had no project and `/retro:session` tagged them `?`. The first record under a session id with no `session.start` now writes one first (`implicit: true`). `session.end` is written under the ending session's id.
- A session file that grew past 4 MiB stopped being written (every `$.fs.write` rejected, silently). The file is now continued in `<session-id>.<ms>.jsonl` before 3.5 MiB, and the full buffer is dropped from memory.
- A second `session.start` in one module started a second redraw timer; the timer is now cancelled before it is re-armed.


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
