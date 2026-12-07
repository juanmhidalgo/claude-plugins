# Changelog

## [1.4.0] - 2026-12-07

### Added

- A mod (`hooks/hooks.json` → `hooks/register.ts`) draws a band above the prompt while one of the plugin's `scripts/ask-*.sh` runs: `asking codex · 1m12s`, one entry per running call, redrawn every second, cleared when the call ends or fails. It matches the script by its absolute path under the plugin root, skips `run_in_background` calls, yields to a survey, and never changes the call or its result. Needs Claude Code 2.1.287 or later; on older versions, in `claude -p` and where mods are off, nothing is drawn and nothing else changes. No `engines` field, so the skill stays available on older clients.
- Mod tests (`tests/second-opinion.test.ts`, `claude plugin test`), `types/index.d.ts` for the `$.state` contract, `tsconfig.json`, and a `.gitignore` for the generated `.claude-plugin/types/`.

### Unchanged on purpose

- The info-log filtering stays in the skill's `PostToolUse` hook instead of moving into the mod. The hook runs on every Claude Code version, in `claude -p`, and where an organization or `--safe-mode` keeps mods off; the band is cosmetic, so losing it there costs nothing, while losing the filter would put the logs back in Claude's context.
- `ask-claude.sh` does not set `CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR`. Three `claude -p --permission-mode plan` calls on 2.1.337 (a read-only command, a write it declined, and an unclassified `python3 -c`) all ended with `is_error: false` and exit 0. If a run does end with exit 1 for that reason, the script reports the exit code and the CLI's stderr.

## [1.3.2] - 2026-12-07

### Fixed

- The `PostToolUse` hook that strips the `ask-*.sh` info logs never ran: the skill declared it as `- event: PostToolUse`, a form Claude Code loads without error and ignores. It now uses the settings format (`PostToolUse` → matcher → `hooks`).
- `strip-info-logs.sh` read `.tool_output`; Claude Code sends `.tool_response`. Had the hook run, it would have replaced the result with empty output and hidden the other AI's answer. It now reads `.tool_response`.
- The hook removes only the green `log()` lines, from stdout and stderr, and passes every other field of the result through. Claude Code merges a Bash command's stderr into `stdout` (measured on 2.1.337), so emptying `stderr` stripped nothing; `warn()`/`err()` lines and the wrapped CLI's own errors are kept.
- Tests: `tests/test-strip-info-logs.sh`.

## [1.3.1] - 2026-10-02

### Fixed
- `ask-gemini.sh` and `ask-copilot.sh` header comments named non-existent `@anthropic-ai/*` packages; they now say `@google/gemini-cli` and `@github/copilot`.

## [1.3.0] - 2026-10-02

### Added
- `userConfig` booleans `enable_codex`, `enable_gemini`, `enable_copilot`, `enable_claude` (all default `true`), set with `/plugin configure second-opinion`. The skill reads them via `${user_config.*}` in its body: a disabled backend's script is never run, and with no `--backend` the first enabled backend is used instead of always Codex. Gating lives in the skill because plugin options reach scripts as `CLAUDE_PLUGIN_OPTION_*` only in hook processes, not in Bash tool calls.

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list. Fixes the Gemini and Copilot install commands, which named non-existent `@anthropic-ai/*` packages.

## [1.2.1] - 2026-05-27

### Added
- `PostToolUse` hook (`hooks/strip-info-logs.sh`) that normalizes the output of `ask-*.sh` script invocations. Uses Claude Code 2.1.121's `hookSpecificOutput.updatedToolOutput` to drop the `[ask-XXX]` stderr info logs (e.g. "Ejecutando Codex...", "Prompt: ...") when the script exits successfully, so only the AI's actual response reaches Claude's context. On failure, stderr is preserved so error diagnostics survive.

### Why
The wrapper scripts log progress to stderr for human visibility when run from a terminal, but those lines are pure noise to Claude — they waste context tokens and dilute the actual external-AI response that we want to evaluate.

## [1.2.0] - 2026-05-06

### Added
- **Confidence labeling** on each substantive claim from external AIs. Step 4 now classifies every concern, recommendation, or claim as HIGH (cited specific code, named function/line, or pointed to evidence in the diff), MEDIUM (defensible argument from general principles without specifics), or LOW (hedging, speculating, or applying generic best practices without grounding). Format: `**[CONFIDENCE]** *external AI's claim* — Your assessment: *agree / partial / disagree*`. A LOW-confidence external opinion is a starting point for investigation; a HIGH-confidence one that contradicts your own analysis warrants a closer look.

### Why
Borrowed from Anthropic's `synthesize-research` skill. External AIs vary widely in how grounded their feedback is — some cite specific code, others apply generic best practices to a vacuum. Labeling each claim's evidence strength prevents users from giving equal weight to a confident-sounding but ungrounded recommendation.

## [1.1.1] - 2026-05-06

### Changed
- Trimmed `second-opinion` skill description to fit Claude Code's skill-listing budget.

## [1.1.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [1.0.1] - 2026-02-17

### Fixed

- Eliminate temp file usage (`/tmp/second-opinion-*`) — prompts are now passed via heredoc directly to scripts, removing 2 unnecessary permission prompts per invocation

## [1.0.0] - 2026-02-17

### Added

- Initial release as marketplace plugin
- `ask-codex.sh` wrapper for OpenAI Codex CLI
- `ask-gemini.sh` wrapper for Google Gemini CLI
- `ask-copilot.sh` wrapper for GitHub Copilot CLI
- `ask-claude.sh` wrapper for Claude Code CLI
- `/second-opinion` skill with backend selection, context gathering, and secret redaction
- Support for reviewing staged changes, specific files, branches, and free-form questions
