# refactor

Structured refactoring workflow tools for Claude Code.

## Installation

```bash
# Add marketplace (if not already added)
/plugin marketplace add juanmhidalgo/claude-plugins

# Install plugin
/plugin install refactor@juanmhidalgo-plugins
```

## Commands

### `/refactor:debt-scan [path] [--top N] [--kind K[,K...]] [--detect-only] [--no-npx]`

Audit a whole repository for technical debt. Deterministic tools find the candidates, a read-only `debt-triager` judges each one (`DEBT`, `INTENDED`, `NOT_DEBT`, `UNSURE`), and the result is a backlog ordered by `(impact + risk) × (6 − effort)`.

Stacks are detected per directory, so a monorepo with `backend/` and `frontend/` gets both sets:

| Detector | Stack | Finds |
|---|---|---|
| jscpd v5 (`npx`) | all | duplicated blocks, classified as *versioned copy* (`X` / `NewX` / `XV2` / `v4/`), *half extraction* (one side is `shared`, `_internal`, `composables`, `utils`…), same-file or plain clone |
| Python AST | Python | functions with the same body once identifiers are renamed (copies jscpd v4 missed) |
| ruff `C901` | Python | functions at or above complexity 15 |
| the repo's eslint | Vue | complexity ≥ 15, functions over 80 lines |
| knip (`npx`) | Vue | unused files and dependencies |
| literals | all | model ids in 3+ files, URLs in 2+ files |
| git log | all | churn over the last year, used to rank |

React is detected but only gets jscpd and literals in this version. Optional `.debt-scan.toml` at the repo root: `exclude` globs, `[[intentional]]` duplication (frozen copies, vendored code) with a `reason`, `[[roots]]` to force the stacks, `[thresholds]`. Without one, the command proposes it from the triage's `INTENDED` verdicts.

```
/refactor:debt-scan
/refactor:debt-scan ../other-repo --top 15
/refactor:debt-scan --kind unused,clone/half-extraction   # triage only these kinds
/refactor:debt-scan --detect-only
```

---

### `/refactor:debt-guard [path] [--scan <json>] [--triage <json>]... [--write]`

Run after `/refactor:debt-scan`. Proposes the tooling that would keep the confirmed debt from coming back, as a ratchet: freeze what exists with a baseline, gate only new code. `scripts/debt_guard.py` inventories what the repo already has (ruff/ESLint config and version, knip, jscpd, semgrep, import-linter, pre-commit, husky/lint-staged, CI, `DEPRECATED.md`) and maps each `DEBT` verdict to a rule:

| Debt | Rule |
|---|---|
| complexity | ruff `C90` / ESLint `complexity` + `max-lines-per-function`, existing functions frozen (`--add-noqa`, ESLint bulk suppressions) |
| clones | jscpd on the diff: fails only when a clone touches changed lines |
| versioned copies | a `DEPRECATED.md` register |
| half-finished extractions, scattered literals | a rule written from the finding (local hook or semgrep) |
| unused files (Vue) | knip in CI with today's findings as the ignore list |

`INTENDED` verdicts become exclusions; a kind the triage judged not debt is listed as not recommended, one nobody triaged as needing triage first, with the `/refactor:debt-scan --kind` run that would judge it. Verdicts from several runs (a full one, then `--kind` ones) are merged, the latest winning. Writes a proposal document to the scratchpad (`--write`: `PROPOSAL-tech-debt-prevention.md` at the repo root); never touches configuration.

```
/refactor:debt-scan && /refactor:debt-guard
/refactor:debt-guard --write
```

---

### `/refactor:analyze <file-or-directory>`

Analyze code for refactoring opportunities. Identifies complexity, duplication, extraction candidates, and code smells.

**Example:**
```
/refactor:analyze src/services/user.py
/refactor:analyze src/components/
```

---

### `/refactor:plan [target]`

Create a step-by-step refactoring plan with dependencies, checkpoints, and rollback instructions.

**Example:**
```
/refactor:plan src/services/user.py
/refactor:plan "reduce complexity in auth module"
```

---

### `/refactor:extract <what-to-extract>`

Safely extract code into a new function, class, or module. Guides you through naming, placement, and verification.

**Example:**
```
/refactor:extract "validation logic from UserService.create"
/refactor:extract "duplicate error handling to ErrorHandler class"
```

## Agents

### `refactor-analyzer`

Explore stage of the `refactor` workflow when `/refactor:analyze` launches it. Explores the codebase for similar code patterns, existing abstractions, test coverage, and consumers/callers, and returns them as structured data for the analysis.

### `refactor-planner`

Explore stage of the `refactor` workflow when `/refactor:plan` launches it. Maps test coverage, dependency graphs, past refactoring patterns, and risk areas, and returns them as structured data for the plan.

### `conflict-scout`

Scout stage of the `refactor` workflow, which `/refactor:analyze` and `/refactor:plan` both launch. Checks open PRs, other branches, stashes, worktrees, and uncommitted edits against the files the refactor will touch, and reports two kinds of overlap:

- **Textual** — a PR edits a target file. A refactor rewrites existing lines, so this is a near-certain conflict, not a heads-up.
- **Semantic** — a PR *calls* a symbol you are renaming without touching your files. It merges clean and breaks afterwards; git never sees it.

Output is a CLEAR / CONTESTED / BLOCKED verdict plus a sequencing recommendation: do now, do first while the other PR is still small, defer until it merges, or coordinate with its author. Requires `gh`; when it is missing the scan returns `gh_available: false` and the commands say so rather than reporting a clean result.

`/refactor:extract` does the same check inline with a single `gh pr list` call on the source and destination files, and stops to ask before editing a file an open PR is already changing.

---

## Workflows

### `refactor`

Runs the explorer (`refactor-analyzer` or `refactor-planner`, by `mode`) and `conflict-scout` in parallel and returns both reports as structured data: a `summary` first (scout verdict, `gh_available`, data gaps, overlap count, stage status), then the full `explore` and `scout` reports. An agent that returns nothing or does not finish is retried once and otherwise reported as `failed`; a scout that did not run gives verdict `UNSCANNED`, never `CLEAR`. Launched by `/refactor:analyze` and `/refactor:plan`, not meant to be run by hand.

## Typical Workflow

```
/refactor:analyze file.py   → Identify issues + scan for concurrent work
    ↓
/refactor:plan file.py      → Create ordered plan (contested files deferred or fast-tracked)
    ↓
/refactor:extract [code]    → Execute extractions
    ↓
Run tests                   → Verify changes
    ↓
/commit                     → Commit when green
```

## Needs

- A codebase to refactor, ideally with a test suite
- `gh`, authenticated, for the open-PR conflict scan (optional: without it the scan falls back to local git state and says so)
- The `Workflow` tool, for `/refactor:analyze`, `/refactor:plan` and the triage in `/refactor:debt-scan`. Under `claude -p` or the SDK that is a `Workflow(refactor:refactor)` (or `Workflow(refactor:debt-triage)`) allow rule; none of them has an in-session fallback. Since 2.1.337 a `claude -p` run ends with `is_error: true` and exit 1 when auto mode could not check an action (`CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR=1` opts out). From `/loop` or a scheduled task these commands ask before running because they declare `allowed-tools` (2.1.325); `Skill(refactor:debt-scan *)` (and so on) in `permissions.allow` skips the prompt
- Scanning a repository other than the session's project: start the session with `--add-dir <repo>`. Outside auto mode the triagers' Read and `grep` reach it only then, and their `git -C <repo>` calls only under a `Bash(git -C *)` allow rule; a triager whose git call is refused judges without the history and says so
- No MCP servers or browser
