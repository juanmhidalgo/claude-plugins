# Code Review Plugin

Comprehensive code review workflow for Claude Code: branch reviews, PR feedback triage, false positive dismissal, and fix tracking.

## Commands

| Command | Description |
|---------|-------------|
| `/code-review:pipeline PR# [--pane]` | **Autonomous pipeline**: triage, fix, dismiss, test, commit, push, resolve |
| `/code-review:pr <PR> [level] [--pane]` | **Multi-agent PR review**, reported in session — never posts to GitHub |
| `/code-review:branch [base] [level] [--pane]` | Review current branch vs base, in a reviewer that has not seen this conversation |
| `/code-review:staged [level] [--pane]` | Review staged changes, in a reviewer that has not seen this conversation |
| `/code-review:tech-debt [staged\|base] [--report-only]` | Debt a change introduces: sharded review with per-file coverage, verified findings, fix the ones you approve |
| `/code-review:coverage-gate [base]` | Check coverage against CI thresholds locally before push |
| `/code-review:receive <report\|path>` | Process review feedback from another session with verification |
| `/code-review:triage PR#` | Triage AI feedback (Copilot, Gemini) with skeptical verification |
| `/code-review:dismiss PR#` | Dismiss false positives on GitHub with justification |
| `/code-review:fixes-plan [name]` | Generate/update REVIEW_FIXES.md tracking document |
| `/code-review:implement-fix [#\|all]` | Implement fixes, asking for technical decisions when needed |
| `/code-review:mark-fixed [#\|all]` | Verify fixes against code and update tracking |
| `/code-review:resolve-fixed PR#` | Resolve GitHub threads for issues marked as fixed |

## Workflows

### Autonomous Pipeline (fastest)

```
/code-review:pipeline 42   → Triage → fix → dismiss → test → commit → push → resolve
```

`/ship` (1.5.0+) runs it for you when Copilot comments on the PR it opened. Otherwise Claude starts it only when you ask for the pipeline by name. To look at the comments without fixing them, use `/code-review:triage`.

**What it does in one pass:**
1. Puts the checkout on the PR's head: from any branch with a clean tree it runs `gh pr checkout`, fast-forwards a branch that is behind, and comes back where it was at the end (`scripts/pipeline-branch.sh`)
2. Fetches and triages all bot/reviewer comments (the `triage-comments` workflow)
3. Dismisses false positives with justifications
4. Implements valid fixes through the `review` workflow's fix mode: one `fix-implementer` per finding, in order, told only the verifier's description
5. Runs the project's test suite with `scripts/run-tests.sh` (Makefile target, package.json script, pytest, cargo or go); three attempts in all, fixing between them
6. Commits with structured message, pushes
7. Resolves all GitHub threads

Fully autonomous - only stops if tests fail after retries or coverage is below CI thresholds. Fixes that did not pass tests stay uncommitted on the PR branch; the checkout returns to the original branch only when the tree is clean.

**Running it unattended** (`claude -p`, `/loop`, a scheduled task):

- Since 2.1.337 `claude -p` ends with `is_error: true` and exit 1 when auto mode could not check an action; `CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR=1` opts out.
- `CLAUDE_CODE_RETRY_WATCHDOG_MAX_SUBAGENT_MODEL_LIMIT_WAIT_MS` (2.1.336) lets unattended retry mode end a subagent's wait at a usage limit instead of sleeping until it resets. A reviewer or verifier ended that way makes its axis `failed`, and the review loop halts with `review-failed` (`references/review-loop.md` §5): the fixes are not applied as if verified.
- Since 2.1.325 `/loop` and scheduled tasks ask before running a skill that declares `allowed-tools` or hooks, as this one does; add `Skill(code-review:pipeline *)` to `permissions.allow` to run it without the prompt (`Skill(name)` alone matches only a call with no arguments).

### Multi-Agent PR Review (recommended)

```
/code-review:pr 123          → PR review at the default effort level
/code-review:pr 123 high     → broader coverage, includes unverified findings
```

**Workflow steps:**
1. Preflight (`scripts/pr-preflight.sh`): one `gh` call decides open, not draft, human author and not trivial (`docs/`, README, CHANGELOG, LICENSE, config and lockfiles only; `--allow-trivial` overrides when you asked for that PR), and fetches title, body, head SHA and the per-file stat
2. CLAUDE.md discovery (via Glob)
3. PR summary taken from the preflight JSON (title, body, file stat); nothing is generated
4. **Parallel reviews**, 2 to 6 dimensions depending on effort level
5. **Verification**: one `finding-verifier` per finding → CONFIRMED / PLAUSIBLE / REFUTED, inside the `review` workflow (required; no in-session fallback). The verifier labels a finding `pre_existing`, or `convention` when the repo does the same in 5+ places it cites; either keeps the verdict and stops the finding from blocking
6. Findings that share a cause are merged when presented
   - **Existing discussion** (`scripts/pr-discussion.sh`, after the workflow): a finding within 3 lines of an inline comment is annotated as possibly already discussed, never dropped; comment bodies are not read
7. Filter by effort level
8. **Report in this session** — nothing is written to GitHub

**Effort levels** (`low` | `medium` | `high` | `max`, default `medium`, remembered
in `.claude/code-review.local.md`):

| Level | Dimensions | Surfaced |
|-------|-----------|----------|
| `low` | 2 | `CONFIRMED` only |
| `medium` | 3 | `CONFIRMED`, plus `pre_existing` grouped separately |
| `high` | 6 | `CONFIRMED` + `PLAUSIBLE`, each marked |
| `max` | 6 | Everything, every label shown |

Low and medium give fewer findings you can trust; high and max give broader
coverage including findings that may not hold. Pick by what the diff costs to
get wrong.

### Verification

| Command | Verifies findings? |
|---------|--------------------|
| `:pr`, `:staged-pipeline`, `:receive` | Always, at every level |
| `:branch`, `:staged` | **Only at `high` / `max`** |

A verifier is an independent agent that re-derives the finding's mechanism and
must attempt to refute it before confirming. It costs roughly what the review
did, which is why `low` and `medium` skip it and stay a fast gate. The protocol
lives in `skills/branch-review/references/verification.md`.

### The `review` workflow

At `high` / `max`, `:branch` and `:staged` run the review as the
**`code-review:review` workflow** (`workflows/review.js`): defect reviewer, spec
reviewer and one opus `finding-verifier` per finding, returned as structured
data with a compact `summary` first. `:staged-pipeline` and `:pr` run it at every
level, since they always verify; `:pr` runs its own dimensions (bug scan,
CLAUDE.md, code comments, git history, past PR comments) as the workflow's PR
axes. `/feature-dev:harden`, `/github-issues:work` and `:tech-debt` (debt axis only)
run the same workflow through the shared review loop, with its fix mode. Given
`debt_files` (the change's `git diff --numstat`, generated files left out), the
debt axis splits a change over 20 files or 1,500 added lines into shards by
module, one reviewer each, and returns `coverage` computed from each reviewer's
per-file ledger; a shard that left over a quarter of its files unread is re-run
once on those files. Inside a workflow the reviewers' `Bash(git …)`
restrictions were not enforced in testing, so every caller hashes the tree
(`scripts/tree-hash.sh`) before and after a run and stops if it changed. Requires
workflows enabled; without them the commands fall back to their Agent dispatch.
Under `claude -p` or the SDK, allow it with a `Workflow(code-review:review)` rule.
Since 2.1.337 a `claude -p` run ends with `is_error: true` and exit 1 when auto mode
could not check an action, even if the review finished; set
`CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR=1` to keep the old exit code.

### The `triage-comments` workflow

`/code-review:triage` and `/code-review:pipeline` fetch and verify PR comments
with the **`code-review:triage-comments` workflow** (`workflows/triage-comments.js`),
launched with `repo`, `pr` and `dir`. Its first stage runs
`gh feedback fetch --split` in a `comment-fetcher` agent, which returns the
metadata and is retried once when its count does not match the stats; then one
`comment-verifier` per comment in parallel, a re-run for a verifier that returns
no verdict or an empty refutation, and `NEEDS INVESTIGATION` (never `FALSE
POSITIVE`) for a comment whose verifier failed twice. The verifiers read the
bodies from the split files: the comment text, which anyone who can comment on
the PR wrote, never passes through the session that edits, commits and pushes,
nor through the workflow script. Both commands require the workflow (no
in-session fallback); allow it under `claude -p` with
`Workflow(code-review:triage-comments)`.

### Branch Review (before PR)
```
/code-review/branch         → Identify issues in branch
        ↓
/code-review/fixes-plan X   → Generate REVIEW_FIXES.md
        ↓
/code-review/implement-fix  → Implement fixes (asks for tech decisions)
        ↓
/code-review/mark-fixed 3   → Verify & mark issue #3 as fixed
        ↓
/code-review/mark-fixed all → Verify all remaining issues
```

### Spec axis

At effort `medium` and above, `branch`, `staged`, `pr` and `staged-pipeline` also check the change against the spec it was built from: requirements missing, partial or implemented wrong, and behaviour nobody asked for. `scripts/find-spec.sh` finds the spec without the reviewing session choosing it: a `--spec <path|#N>` argument, the PR's closing issues, `Closes/Fixes #N` in the branch's commits, or a feature-dev `SPEC-*`/`PLAN-*` whose `branch:` frontmatter matches. With none found, the report says `Spec: skipped` and where it looked.

Spec findings come from a separate agent (`spec-conformance-reviewer`, opus) and are reported in their own `### Spec` section, never merged with the defect findings. They are never turned into fixes: `staged-pipeline` asks about them and `fixes-plan` skips them, because "fixing" unrequested behaviour means deleting it.

### PR Feedback Triage (after PR)
```
/code-review/triage 42      → Filter AI feedback (valid vs false positive)
        ↓
/code-review/dismiss 42     → Dismiss false positives on GitHub
        ↓
/code-review/fixes-plan X   → Add verified issues to tracking doc
        ↓
/code-review/implement-fix  → Implement fixes (asks for tech decisions)
        ↓
/code-review/mark-fixed all → Verify & update tracking doc
        ↓
    git push                → Push fixes to PR
        ↓
/code-review/resolve-fixed 42 → Resolve GitHub threads
```

### Cross-Session Review
```
Session B:
/code-review/staged         → Run review, copy output

Session A:
/code-review/receive <paste> → Verify findings against code
        ↓
/code-review/fixes-plan X   → Track confirmed issues
        ↓
/code-review/implement-fix  → Implement fixes
```

### Running in a Herdr pane

Inside [Herdr](https://herdr.dev), `--pane` runs a command as a separate
top-level Claude Code session in another pane instead of a subagent or inline.
This session is not blocked and is re-invoked when the result lands. The pane's
own subagents fan out as in any top-level session, and the session stays open
for follow-up questions (`herdr agent focus <agent>`). Approvals and questions
appear in the pane, with a Herdr notification. The pane receives only the slash
command and its arguments plus `--no-pane`, never framing from this
conversation.

| Command | Mode | What comes back |
|---------|------|-----------------|
| `:branch`, `:staged`, `:pr` | collect: sibling pane, this checkout | The report, presented without a second verification |
| `:pipeline <PR>` | worktree: a Herdr worktree on the PR branch | The Phase 8 report; the commits were pushed from the worktree |
| `:staged-pipeline` | worktree: at `HEAD` carrying the staged diff | The report, and the fixes as a patch applied with `git apply --index --3way` |

```
/code-review:pr 42 high --pane
  → splits a pane (focus stays here), starts `claude`, submits
    /code-review:pr 42 high --no-pane
  → you keep working; the findings are presented here when the pane is done
```

`review_in_pane` (`/plugin configure code-review`) makes the pane the default
for the four read-only reviews whenever the session is inside Herdr; `--no-pane`
overrides it once. The pipelines use a pane only with an explicit `--pane`.
Outside Herdr, `--pane` says so and runs normally. Flow and exit codes:
`references/herdr-pane.md`.

### Pre-commit Review
```
/code-review/staged         → Review before committing
```

### Coverage Gate (pre-push)
```
/code-review:coverage-gate      → Detect GHA thresholds, run coverage, fix gaps
/code-review:coverage-gate main  → Explicit base branch
```

Detects coverage thresholds from `.github/workflows/*.yml` (orgoro/coverage, codecov, etc.), categorizes files as new/modified, runs coverage locally, and writes tests to fix gaps.

## This plugin vs. the built-in `/code-review`

Claude Code ships its own `/code-review`. The two are not interchangeable, and
the boundary is worth knowing before reaching for either.

**Use the built-in `/code-review`** for interactive review of a diff you are
looking at: it scales effort from `low` to `max`, renders findings in the host
UI, applies them with `--fix`, posts inline PR comments with `--comment`, and
runs a deep multi-agent pass in the cloud with `ultra`. With no target it reviews
the whole branch against the default branch (2.1.329), and it follows `REVIEW.md`
at the repository root and in the folders above each changed file (2.1.333-2.1.334).

**Use this plugin** for the things it does not do:

| Need | Why the built-in does not cover it |
|------|-----------------------------------|
| A reviewer that has **not** seen this conversation | It runs forked, so it inherits the session that wrote the code |
| Triaging **incoming** bot feedback (Copilot, Gemini) | It emits its own findings; it does not consume anyone else's |
| Dismissing false positives with justification, resolving threads | No feedback-lifecycle commands |
| Tracking findings across sessions (`REVIEW_FIXES.md`) | Findings live in the session |
| Reviewing code that is **not** in a diff | Its targets are always diff-scoped |
| Technical debt as its own axis, with a merge verdict | Since 2.1.328 it reports only bugs and CLAUDE.md violations, each marked Important, Pre-existing or Nit; reuse, simplification and efficiency cleanups moved to `/simplify`, and debt has neither |
| Coverage gated against thresholds parsed from CI config | Coverage is a finding category, not a gate |
| An autonomous triage → fix → test → push → resolve pipeline | No such orchestration |

The short version: **the built-in finds problems in a diff; this plugin manages
the lifecycle of the feedback around one** — and reviews from a context that did
not write the code.

They compose. A reasonable habit is the built-in while iterating, and
`/code-review:branch` before opening the PR, precisely because by then this
session has been reasoning about the code for an hour.

## Core Principle

**AI feedback is NOT valid by default.** Every comment from AI reviewers (Copilot, Gemini, etc.) must be verified against actual code behavior before acting on it.

## PR feedback: the `gh-feedback` extension

`triage`, `pipeline`, `dismiss` and `resolve-fixed` read and act on PR comments
through [`gh-feedback`](https://github.com/juanmhidalgo/gh-feedback), a `gh`
extension (one binary, no MCP):

- `gh feedback fetch <pr> [--split DIR]` - every comment, inline comment and review, every page; resolved threads left out, outdated ones marked. With `--split`, one JSON file per comment and the metadata without the bodies (used by `triage` and `pipeline`)
- `gh feedback dismiss|resolve <pr> <ref_id> [--seen N]` - re-reads the thread first and skips one that changed since triage (exit 6); exit 5 is a reply that landed on a thread it could not resolve

## Scripts

- `args.sh` - Parses `$ARGUMENTS` into one JSON line (`pane`, `spec`, `effort`, `positional`) that `pr`, `branch`, `staged`, `tech-debt`, `staged-pipeline` and `pipeline` read from their Context block; synced from `shared/args/`
- `pr-preflight.sh` - Steps 1 and 3 of `pr` as one `gh pr view --json` call: open, not draft, human author, not trivial, plus title, body, head SHA and the per-file stat the reviewers receive as the PR summary. Exit codes in the script header; tests in `tests/test-pr-preflight.sh`
- `pr-discussion.sh` - Step 5b of `pr`: runs `gh feedback fetch --split --include-resolved` into a temporary directory and prints where the PR was discussed (inline: author, file, line; general: reviews and comments) without any body, then deletes the directory. Accepts a number or a PR URL. Exit 4 without gh-feedback or jq, 7 when gh fails; tests in `tests/test-pr-discussion.sh`
- `run-tests.sh` - Phase 5 of `pipeline` as one step: finds the project's runner (Makefile `test` target, package.json `test` script via the lockfile's package manager, pytest, cargo, go), runs it with the output captured to `<git-dir>/code-review-tests/` and prints one JSON line (`runner`, `command`, `exit`, `passed`, `log`, `tail`); exit 10 when no runner, 11 when the runner is not installed. Tests in `tests/test-run-tests.sh`
- `find-spec.sh` - Lists the spec sources for a review (`--base`, `--pr`, `--staged`, optional `--spec`): explicit argument, closing issues, commit keywords, feature-dev `branch:` frontmatter
- `pipeline-branch.sh` - Phase 0 of `pipeline` as one step: `enter <PR>` checks gh-feedback, the clean tree and the open PR, checks the PR branch out from wherever the checkout is (fast-forwarding a branch that is behind) and remembers where it was; `leave` brings it back when the tree is clean. Exit codes in the script header; tests in `tests/test-pipeline-branch.sh`
- `herdr-pane.sh` - Opens a Herdr pane or worktree with `claude`, runs a command there and collects its result (`--pane`). A synced copy of `shared/herdr-pane/herdr-pane.sh` in the marketplace repo

## Read-only agent guard (`agent-bash-guard`)

A `PreToolUse` hook watches the Bash calls of this plugin's read-only agents — those whose `tools:` grants Bash only with patterns (`Bash(git diff *)`) and no Write/Edit. Claude Code does not enforce those patterns, so the hook is what does. It classifies each call against a deny-list of commands that change something (writes outside `/tmp`, file mutation, git and gh commands that write, scripts and build tools) and logs the decision to `${CLAUDE_CONFIG_DIR:-~/.claude}/agent-bash-guard/audit.jsonl`. Reads, and anything matching the agent's own declared patterns, pass. The main session and agents with plain `Bash` are never touched.

| `AGENT_BASH_GUARD` | Effect |
|---|---|
| `audit` (default) | Never blocks; logs `allow` / `would-deny` with the rule |
| `enforce` | Denies, telling the agent which rule and what to use instead |
| `off` | Does nothing |

It is text matching, not a sandbox, and it fails open. Canonical source and tests: `shared/agent-bash-guard/` in the plugin repository.

## Agents

### PR Review Workflow Agents

| Agent | Model | Purpose |
|-------|-------|---------|
| `claudemd-compliance-reviewer` | Sonnet | Audits CLAUDE.md compliance |
| `bug-scanner` | Sonnet | Shallow scan for obvious bugs |
| `git-history-reviewer` | Sonnet | Analyzes git blame/history |
| `pr-comments-reviewer` | Sonnet | Checks previous PR feedback |
| `code-comments-reviewer` | Sonnet | Verifies code comment guidance |
| `silent-failure-reviewer` | Sonnet | Swallowed errors, fallbacks that hide a failure, errors logged without context (`errors` axis, high/max) |
| `finding-verifier` | Sonnet | Verifies one finding → CONFIRMED / PLAUSIBLE / REFUTED, labelled `pre_existing` or `convention` when they apply |
| `spec-conformance-reviewer` | Opus | Spec axis: the diff against the issue or SPEC/PLAN it was built from |

### Other Agents

- **comment-fetcher** - Sonnet agent that runs `gh feedback fetch --split` and returns the metadata (first stage of the `triage-comments` workflow)
- **comment-verifier** - Sonnet agent for parallel comment verification (used by pipeline and triage)
- **fix-implementer** - Focused Sonnet agent for implementing individual fixes (used by the `review` workflow's fix mode: pipeline, staged-pipeline, feature-dev, github-issues)
- **branch-reviewer** - Opus agent for branch and staged reviews (the single reviewer behind `branch`, `staged`, `staged-pipeline`)
- **pr-feedback-analyst** - Skeptical AI feedback analyst

## Skills

- **branch-review** - Best practices for branch code review
- **review-fixes-plan** - Template for REVIEW_FIXES.md tracking documents
- **receiving-code-review** - Guidelines for evaluating received feedback
- **technical-decisions** - When and how to ask for technical decisions before implementing fixes
- **coverage-gate** - GHA coverage threshold detection and local verification patterns

## Evals

`evals/` holds a `claude plugin eval` suite for `/code-review:pipeline`'s Phase 0: seven offline cases (no PR number, dirty tree, draft PR, gh-feedback missing, checkout failure, branch ahead of the PR head, and a clean enter that must `leave`) against a fake `gh`, with deterministic graders only. Run `evals/run.sh --model haiku --runs 1` from a terminal, not from inside a Claude session (the runner's sandbox does not nest); see `evals/README.md`.

## Needs

- `gh`, installed and authenticated with repo scope, for every PR command (`pr`, `triage`, `pipeline`, `dismiss`, `resolve-fixed`) and the agents they spawn
- The `gh-feedback` extension, for `triage`, `pipeline`, `dismiss` and `resolve-fixed`: `gh extension install juanmhidalgo/gh-feedback`
- The `Workflow` tool, for `triage`, `pipeline`, `pr` and `staged-pipeline`, and for `branch`/`staged` at `high`/`max` (under `claude -p` or the SDK, `Workflow(code-review:triage-comments)` and `Workflow(code-review:review)` allow rules). None of them has an in-session fallback
- For `coverage-gate`: the project's own test and coverage tooling (pytest-cov, jest, vitest, go test)
- No MCP servers or browser
- For `--pane`: [Herdr](https://herdr.dev) (this session running inside a Herdr pane), `claude` and `jq` in the PATH
- Optional: `/plugin configure code-review` sets a fallback coverage threshold and a default base branch for `coverage-gate`, and `review_in_pane` for the read-only reviews

## Installation

```bash
# Add marketplace (first time only)
/plugin marketplace add juanmhidalgo/claude-plugins

# Install plugin
/plugin install code-review@juanmhidalgo-plugins
```

## Updating

```bash
# Refresh marketplace metadata
/plugin marketplace update juanmhidalgo-plugins

# Reinstall to get latest version
/plugin uninstall code-review@juanmhidalgo-plugins
/plugin install code-review@juanmhidalgo-plugins
```
