# Changelog

## [1.10.0] - 2026-12-07

### Changed

- `debt-triager` runs git without `-C` when `REPO` is its working directory. A refused git call or read is not retried: the triager judges from what it read, notes the refused call in the evidence, and returns `UNSURE` when the verdict turned on it.
- `analyze`, `plan` and `debt-scan`: a workflow run interrupted before it returned is resumed with `resumeFromRunId` before it is relaunched.
- `extract` and `plan` have `background: false`: they ask the user mid-run.
- README: scanning another repository needs `--add-dir <repo>`; `claude -p` exit 1 on an unchecked action (2.1.337); `Skill(refactor:<command> *)` for `/loop` and scheduled runs.

## [1.9.1] - 2026-12-07

### Removed

- The `Stop` hooks in the frontmatter of `commands/analyze.md`, `commands/extract.md`, `commands/plan.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## [1.9.0] - 2026-12-03

### Added
- **`/refactor:debt-scan --kind K[,K...]`** triages only the named kinds (`clone`, `complexity`, `unused`, `literal`) or `kind/subkind` (`clone/half-extraction`); the per-kind caps do not apply to a kind that was named. A `--kind` run saves its verdicts as `debt-scan-<repo>.triage-<kinds>.json`, so it does not overwrite an earlier run.
- **`debt_guard.py` takes `--triage` more than once** and merges the runs oldest first, a later verdict on the same candidate winning. Verdicts are matched to the current scan by kind, subkind and files and take its candidate id, so runs made on an earlier scan still count; one whose candidate left the scan is dropped and counted (`dropped_verdicts`). `/refactor:debt-guard` reads every `debt-scan-<repo>.triage*.json` by default and points untriaged kinds to `/refactor:debt-scan --kind <kind>`. 14 tests in `scripts/test_debt_guard.py`.

**Why:** in a Vue app the candidates debt-guard needed judged (unused files, half-finished extractions, literals) ranked as low as #226, so reaching them by raising `--top` meant triaging two hundred others first.

## [1.8.0] - 2026-12-03

### Added
- **`/refactor:debt-guard`**: turns a triaged debt scan into a proposal of prevention tooling. `scripts/debt_guard.py` (stdlib only) inventories the guard tooling the repo already has (ruff and ESLint config and installed version, knip, jscpd, semgrep, import-linter, pre-commit, husky/lint-staged, CI files and the tools they run, CODEOWNERS, `DEPRECATED.md`, `.debt-scan.toml`) and maps every `DEBT` verdict to the rule that would have stopped it: complexity gate, duplication gate on the diff, deprecation register, shared-module guard, single-source literal rule, knip gate, scheduled scan. Each proposal cites its verdicts, says whether the tool is `new`, `extend` or `present`, and counts the existing findings its baseline would freeze (ESLint bulk suppressions only from 9.24). A complexity gate carries `enforced`: false when no CI job or hook runs that linter, so the proposal adds the step instead of a rule that gates nothing. `INTENDED` verdicts become exclusions; a kind judged only `NOT_DEBT` is not recommended; a kind with candidates nobody triaged needs triage first, never a rule. The command writes the semgrep/hook rules the script cannot from the evidence files and the proposal document; it never writes configuration. 13 tests in `scripts/test_debt_guard.py`.

### Changed
- `/refactor:debt-scan` saves the triage result as `<scratchpad>/debt-scan-<repo>.triage.json` and points to `/refactor:debt-guard`; `debt_scan.py`'s report includes the `thresholds` it used, so the guard's baselines count with the same values.

**Why:** a prevention proposal written by hand for one repo was useful because every rule cited a finding of that repo and none was a generic linter list; this makes that repeatable.

## [1.7.0] - 2026-12-03

### Added
- **`/refactor:debt-scan`**: audits a whole repository for technical debt. `scripts/debt_scan.py` (stdlib only) detects the stacks per directory (repo root and first-level directories: `manage.py`/`pyproject.toml` → Python, a `package.json` with `vue` → Vue, with `react` → React, reported as unsupported beyond duplication and literals), runs jscpd v5 and knip through `npx`, a Python AST detector for renamed function copies, ruff `C901`, the repo's own eslint with complexity and function-length rules, a literal scan for model ids and URLs, and `git log` churn; it merges what two detectors found on the same files, drops what `.debt-scan.toml` declares intentional and ranks by size × log churn, with a bonus for *versioned copies* and *half extractions* (a clone with one side in a shared module). A detector whose tool is missing or fails is reported with its status and the scan goes on. The command sends the top candidates (default 25, at most 10 complexity and 5 unused) to the new **`debt-triage` workflow**: batches of 5, one read-only **`debt-triager`** (opus) each, retried once for the ids a batch left out, verdicts `DEBT` / `INTENDED` / `NOT_DEBT` / `UNSURE` with `[read]`/`[derived]` evidence, and a backlog ordered by `(impact + risk) × (6 − effort)`; a candidate no triager returned is `untriaged`, never dropped. Without a config it proposes `.debt-scan.toml` from the `INTENDED` verdicts. 22 tests in `scripts/test_debt_scan.py`, 11 in `tests/workflows/debt-triage.test.mjs`.
- **`tests/workflows/harness.mjs` JSON round-trips what crosses `parallel()` and `pipeline()`**, as the Workflow tool does. The first live run of `debt-triage` failed with `TypeError: {} is not iterable`: a batch returned a `Map`, which the runtime serialized to `{}`, while the harness passed it through and the tests were green. With the round trip the same bug fails 9 of the 11 tests. `refactor.test.mjs` compared the scout report by reference; it now compares by value.

**Why:** an exploratory scan of two production repos (a Django API and a Vue app) showed the debt worth fixing first was invisible to a diff review: versioned copies of whole pipelines and components (half the duplication in one repo), extractions that left a live copy behind, and model ids hardcoded in four modules. Each was found by a tool and confirmed only by reading the callers, which is the split this command makes.

## [1.6.0] - 2026-11-04

### Added
- **`refactor` workflow** (`workflows/refactor.js`): runs the explorer (`refactor-analyzer` in `analyze` mode, `refactor-planner` in `plan` mode) and `conflict-scout` in parallel and returns both reports as structured data, `summary` first. Takes `mode`, `target`, `targets`, `symbols`, `base` and `skip_explore`. An agent that returns nothing or reports `completed: false` is retried once and otherwise comes back as a `failed` stage with a null report; a scout that did not run yields verdict `UNSCANNED`, never `CLEAR`. **Why:** `/refactor:analyze` and `/refactor:plan` dispatched the two agents by hand, counted the results and merged two free-text reports in the conversation; a scout that never reported looked like a clean scan.

### Changed
- **`/refactor:analyze` and `/refactor:plan` launch the `refactor` workflow** instead of dispatching the agents with the Agent tool. Both stop when `Workflow` is not available and name the `Workflow(refactor:refactor)` allow rule `claude -p` needs; there is no in-session fallback. `Agent` leaves their `allowed-tools`, `Workflow` joins. The Concurrent Work section and its blocking rule key on the scout's `verdict` (`UNSCANNED`) and `gh_available` fields. Report formats unchanged.
- `refactor-analyzer`, `refactor-planner` and `conflict-scout` document the structured-output channel the workflow uses (`OUTPUT_PATH: none`): one field per section of their text format, no file. The scout's `gh_available` and `data_gaps` fields carry what its text format put under the Verdict.

## [1.5.1] - 2026-10-28

### Changed
- `/refactor:plan` no longer recommends plan mode (it cannot write files) and its next-step hint drops "Enter plan mode".

## [1.5.0] - 2026-10-02

### Added
- `plan` output gains a **Call Sites** table: every reference to a renamed, moved, or deleted symbol, with the search patterns used, so the user can check nothing was missed. A new blocking rule makes "update all callers" without the list a plan defect.
- `plan` gains an **Execution Mode** section that offers handing a mechanical, many-file migration to the built-in `/batch` command.
- `extract` offers `/batch` for the consumer updates when they span many files.

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list.

## [1.4.1] - 2026-09-22

### Fixed
- `analyze`'s priority formula defined Risk as breakage risk, so riskier refactorings ranked higher — the opposite of the ordering guidance below it. Risk now means the cost of leaving the code as is, matching the formula's origin in `tech-debt-reviewer`.
- `plan` checks out `<base-branch>` instead of `main`; `extract`'s five-step checklist is condensed to the outcome and defers to the project's docstring convention; dropped "be thorough" from `refactor-analyzer`.

## [1.4.0] - 2026-09-15

### Added
- **`conflict-scout` agent** — maps open PRs, other branches, stashes, worktrees, and uncommitted edits against the files a refactor will touch. Reports two kinds of overlap: *textual* (a PR edits a target file — git will conflict) and *semantic* (a PR calls a symbol you are renaming, so it merges clean and breaks afterwards). Emits a CLEAR / CONTESTED / BLOCKED verdict plus a do-now / do-first / defer / coordinate sequencing recommendation.
- `/refactor:analyze` spawns the scout in parallel with `refactor-analyzer`, adds a **Concurrent Work** section, and gains a third ordering override — **contention** — alongside dependency and coverage gap.
- `/refactor:plan` spawns the scout in parallel with `refactor-planner`, adds **Concurrent Work** and **Conflict Handling** sections, marks contested steps with `**Blocked on**: PR #N`, and adds a rebase check to the pre-flight checklist.
- `/refactor:extract` runs a single inline `gh pr list` check on the source and destination files before editing, and stops to ask when an open PR is already touching them.

### Why
A refactor moves, renames, and deletes existing lines, so the conflict math is not the feature-branch math: *any* overlap on a target file is a near-certain conflict, and a rename can break a PR that never touches your files at all. Borrowed from `feature-dev`'s `history-explorer`, where the open-PR check proved its worth in practice — but specialized, because there the finding is a heads-up and here it decides the order of the work.

## [1.3.1] - 2026-05-07

### Changed
- `/refactor:plan` now recommends running in plan mode (`Shift+Tab`) so the proposed plan is reviewed before any code changes.

### Why
Aligns with Anthropic's Claude Code "explore → plan → implement" workflow.

## [1.3.0] - 2026-05-06

### Added
- **Priority scoring formula** in `/refactor:analyze` output: `Priority = (Impact + Risk) × (6 − Effort)` with each dimension on a 1-5 scale. Replaces the previous qualitative Low/Med/High labels with explicit numeric scores and an explicit Priority column. Refactorings now sort by computed priority by default, with two overrides (dependency order and missing-test-coverage prerequisites).

### Why
Borrowed from Anthropic's `engineering:tech-debt` skill. The formula rewards high-impact / high-risk refactorings that are *cheap* to fix. A 5/5/1 scores 35; a 5/5/5 scores only 10 — correctly reflecting that shipping easy big wins beats grinding on a hard fix that sits unstarted. Replaces vibes-based ordering with a defensible ranking.

## [1.2.1] - 2026-05-06

### Changed
- Trimmed `extract` command description to fit Claude Code's skill-listing budget.

## [1.2.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [1.1.1] - 2026-04-13

### Changed
- Upgrade `refactor-analyzer` and `refactor-planner` agents from haiku to sonnet for better code analysis quality

## [1.1.0] - 2026-03-11

### Added
- `refactor-analyzer` agent for context-aware refactoring analysis (similar code, abstractions, tests, consumers)
- `refactor-planner` agent for safe refactoring planning (test coverage, dependencies, past patterns)
- Cross-plugin hooks: plan suggests `/feature-dev:tdd`, extract suggests `/code-review:staged`

### Changed
- Commands now use Agent tool instead of Task tool
- `analyze` command uses dedicated `refactor:refactor-analyzer` subagent
- `plan` command uses dedicated `refactor:refactor-planner` subagent
- `extract` command uses generic Explore agent via Agent tool

## [1.0.0] - 2026-01-24

### Added
- `/refactor:analyze` - Analyze code for refactoring opportunities
- `/refactor:plan` - Create step-by-step refactoring plan with checkpoints
- `/refactor:extract` - Safely extract code into functions, classes, or modules
- All commands use Explore agent to understand codebase context before suggesting changes
