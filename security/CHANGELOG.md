# Changelog

## [1.4.3] - 2026-12-07

### Fixed

- `audit`: when the **Arguments** line is not a JSON object (a `PreSkillShellCommand` hook refused the inline `args.sh` block, it was not approved, or a single quote in the input broke it), it no longer drops `--pane`/`--no-pane` silently: it read the raw **All arguments** line with args.sh's rules, tells the user the flags were read without it, and asks when it cannot tell whether a flag was given instead of using the default. Fallback from `references/args.md`. Adds the **All arguments** line.

## [1.4.2] - 2026-12-07

### Shared files

- `references/args.md` (new, synced from `shared/args/`): what a command sees when its inline `args.sh` block does not run — a `PreSkillShellCommand` hook refused it, or `claude -p` in auto mode dropped the `Bash(bash *)` allow rule (both measured on 2.1.337) — and the fallback a command should state.

## [1.4.1] - 2026-12-07

### Removed

- The `Stop` hooks in the frontmatter of `commands/audit.md`, `commands/checklist.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## [1.4.0] - 2026-11-04

### Changed
- **`/security:audit` reads its arguments from `scripts/args.sh`** (synced from `shared/args/`): the Context block carries the scope as `positional` and the Herdr flag as `pane`, as JSON, instead of prose that stripped `--pane` / `--no-pane` by hand. **Why:** measured on Claude Code 2.1.317, `$ARGUMENTS` is substituted as text into a command's `` !` `` block before the shell runs, so one shared parser replaces every hand-written "drop the flags first" across the plugins.

## [1.3.0] - 2026-10-06

### Added
- **`/security:audit --pane`** runs the audit in a separate Claude Code session in a sibling Herdr pane, without blocking this one; the findings come back here.
- `scripts/herdr-pane.sh` and `references/herdr-pane.md`. The script and its reference are synced copies of `shared/herdr-pane/` in the marketplace repo (`shared/sync.sh`); edit them there.

## [1.2.2] - 2026-10-02

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list.

## [1.2.1] - 2026-09-22

### Fixed
- The quick-reference table no longer uses OWASP 2013/2017 numbering under a "Top 10" title. Password-hashing guidance no longer applies a bcrypt cost factor to scrypt/argon2. `security-auditor`'s "not theoretical risks" rule now matches its own LOW severity definition.

## [1.2.0] - 2026-07-20

### Added
- **Counter-case (bias check) in the `security-auditor` agent.** Every finding now requires the strongest argument that it does not hold, written before severity is assigned, with the four common shapes named explicitly: sanitization upstream of the flagged line, unreachable code paths, framework-provided controls, and test fixtures mistaken for secrets. Adds a `**Counter-case:**` line to the finding format.
- **Reachability gate on severity.** CRITICAL and HIGH may not be assigned without having traced the input to its source; if the counter-case rests on a caller, middleware, or config that was not read, the finding caps at MEDIUM and must name what went unchecked.

### Why
Security review has both the highest false-positive rate of any review type and the most expensive false positives — they arrive labeled CRITICAL, so they get acted on before they get verified. The gate is deliberately about *ranking*, not suppression: an unverified counter-case is never grounds to drop a finding, only to rank it honestly. Extends the counter-case pattern from `code-review` 2.20.0.

## [1.1.2] - 2026-05-12

### Changed
- Removed unsupported `permissionMode` frontmatter field from `security-auditor` agent (plugin agents silently ignore `hooks`, `mcpServers`, and `permissionMode`).

## [1.1.1] - 2026-05-06

### Changed
- Trimmed `security-hardening` skill description to fit Claude Code's skill-listing budget.

## [1.1.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [1.0.0] - 2026-04-04

### Added

- `audit` command: Comprehensive security audit with OWASP Top 10 checks, dependency scanning, and code pattern analysis
- `checklist` command: Quick security checklist verification by area (auth, input, data, infra, deps)
- `security-auditor` agent: Dedicated security review agent with five-scope analysis and severity classification
- `security-hardening` skill: Three-Tier Boundary System, input validation patterns, anti-rationalization table
- Reference: OWASP prevention patterns with TypeScript and Python code examples
- Reference: Security checklist organized by area (authentication, authorization, input, headers, CORS, data, deps, errors)
