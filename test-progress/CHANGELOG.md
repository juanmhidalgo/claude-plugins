# Changelog

## [0.2.0] - 2026-12-07

### Added

- A long run (over 60 s) that ends while the terminal window is in the background sends one desktop notification through `$.ui.notify` (`pytest done · 977 passed · 3 failed · 2m10s`). The window's focus is the engine's read-only `focus` value (`$.state`, `plugin: 'engine'`); a terminal that does not report focus (`unknown`) gets no notification, and a notification that does not go out falls back to the summary row alone, with no toast.
- `engines: { "claude-code": ">=2.1.323" }` in `plugin.json`: older clients do not install or load it.
- README install line.

### Changed

- Off the terminal (desktop, mobile, VS Code), with a progress file, the band draws a `Progress` element (label the runner, `done/total`, fill in the theme's `error` color when a test failed) with the failed count and elapsed time on the line under it. The terminal keeps the one-line text bar: a `Progress` there takes two full-width lines, so the band would grow mid-run. Without a progress file every surface keeps the one text line: a `Progress` with no value draws a static `Running…` in the terminal band (no spinner, measured on 2.1.337), which would drop the elapsed time.
- Failed and error counts use the theme's `error` color instead of `red`.

### Removed

- The `Box` that kept the result of `await next(e)` under the band's tree. Since 2.1.323 each mod has its own band row, so it drew nothing; the test still checks that the engine's row stays and sits under this one.

## [0.1.1] - 2026-12-07

### Fixed

- `claude plugin validate --strict` passes: the test props for `AbovePrompt` lack `isCollapsed`, which the current mod types require (TS2741). Tests only; the mod is unchanged.

## [0.1.0] - 2026-10-02

### Added

- Mod (`hooks/register.tsx`) that draws a band above the prompt while a Bash test command runs: live `done/total`, failed count (red) and elapsed time from the session's progress file, polled every second, or `<runner> · running <elapsed>` without one.
- Summary row after the run (`pytest done · 977 passed · 3 failed · 2m10s`, or the exit code when counts are unknown), cleared by the next prompt or a Dismiss button. Background runs show `started in background`; runs moved to the background mid-way show `moved to background after <elapsed>`.
- Command detection at command position only (leading assignments and wrappers such as `uv run`, `npx`, `timeout` skipped; quotes, heredoc bodies and comments ignored) for pytest, `make test`, npm/pnpm/yarn/bun test, vitest, jest, `go test` and `cargo test`.
- Bundled pytest plugin (`pytest/claude_progress.py`) writing `${TMPDIR:-/tmp}/claude-<uid>/test-progress/<session-id>.progress`, removed when the run ends; xdist-aware.
- The band draws above what the engine and other plugins draw in that slot instead of replacing it, and leaves the status line alone.
- Tests (`tests/test-progress.test.ts`): detection positives and negatives, progress and summary parsing, running/progress/summary render, a stale progress file ignored, background runs, Dismiss, clearing on `prompt.submit`.
