---
disable-model-invocation: true
allowed-tools:
  - Bash(git *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/herdr-pane.sh *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/find-spec.sh *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/tree-hash.sh)
  - Bash(npm *)
  - Bash(npx *)
  - Bash(yarn *)
  - Bash(pnpm *)
  - Bash(pytest *)
  - Bash(python *)
  - Bash(make *)
  - Bash(cargo *)
  - Bash(go *)
  - Read
  - Write
  - Edit
  - Agent
  - Workflow
  - Glob
  - Grep
  - AskUserQuestion
argument-hint: "[focus area] [--pane|--no-pane]"
description: |
  Use when you want to review and fix staged changes in a single session before committing.
  Do NOT use for PR reviews (use /code-review:pipeline) or read-only reviews (use /code-review:staged).
keywords:
  - staged-pipeline
  - review-and-fix
  - pre-commit
  - staged-changes
  - autonomous-review
triggers:
  - "review and fix staged"
  - "staged pipeline"
  - "review fix commit"
  - "fix staged issues"
skills:
  - branch-review
  - receiving-code-review
  - technical-decisions
  - coverage-gate
background: false
---

## Context
- **Current branch**: !`git branch --show-current`
- **Staged files**: !`git diff --cached --name-only`
- **Arguments**: !`bash "${CLAUDE_PLUGIN_ROOT}/scripts/args.sh" '$ARGUMENTS'`
- **All arguments**: $ARGUMENTS

## Phase 0: Validate

The **Arguments** line is the parsed form of what the user typed: one JSON
object with `pane`, `spec`, `effort` and `positional`. Read its fields; do not
parse the raw arguments yourself. The **focus area** is `positional` joined
with spaces (empty when none was given); `effort` is the level, `medium` when
`null`; `spec` goes to `find-spec.sh`, which searches on its own when it is
`null` (a path with spaces cannot be passed).

If the **Arguments** line is not a JSON object (it reads `[not run: ...]`,
`[run this first ...]` or a shell error), do not run args.sh by hand. Read
**All arguments** with the same rules: `--pane`/`--no-pane` (`--no-pane`
wins), `--spec X` or `--spec=X`, the first of `low|medium|high|max` as the
effort, everything else positional. Tell the user that the flags were read
without args.sh, and ask when you cannot tell whether an effort, `--spec` or a
pane flag was given instead of using the default.

1. Check staged changes exist: `git diff --cached --name-only` must return files. If empty, **STOP** and tell user to stage changes first.
2. Note the staged file list for later phases.

## Herdr pane

When `pane` is `true`, after Phase 0 passes, run the whole pipeline in a Herdr
pane in **worktree** mode with `--worktree-staged`. `pane: null` means no pane:
this command has no configured default, and `false` is what the pane session
itself receives. Follow
`${CLAUDE_PLUGIN_ROOT}/references/herdr-pane.md`. The worktree starts at
`HEAD` with exactly what is staged here. Phase 3's approval happens in the
pane, and Herdr notifies the user when it is waiting.

- **Command string**: `/code-review:staged-pipeline <focus area, if any> --no-pane`
- **Report**: `<scratchpad dir>/staged-pipeline-<branch>.md`
- **On exit 0**: read the report, then bring the fixes back:
  1. `herdr-pane.sh staged-patch <worktree_path> <base_tree> <scratchpad dir>/staged-pipeline-<branch>.patch`
     prints the patch's stat, or `empty` when nothing was fixed.
  2. If not empty, show the stat and apply it with
     `git apply --index --3way <patch>`. This is the step Phase 4 would have
     done here, and the user already approved it in the pane. If it conflicts
     (you edited those files meanwhile), stop, keep the patch, and say which
     files conflicted.
  3. Present the report's Phase 6 summary, then offer
     `herdr-pane.sh cleanup <workspace_id> --force --delete-branch <worktree_branch>`.
     Use `--force` only after the patch applied (or was empty): until then the
     fixes exist only in that worktree.

Unstaged changes in this checkout are not carried into the worktree. Its tests
run against what is staged, which is what is about to be committed.

## Phase 1: Review (dispatched)

<iron_law priority="blocking">

**The reviewer runs in a subagent, and so does the verifier in Phase 2. Neither
runs in this conversation.**

</iron_law>

This pipeline runs in the session that wrote the staged code. That session
holds every reason the code looks correct — which is the framing both the
review and the verification must start without.

**This command requires the `Workflow` tool.** If `Workflow` is not available,
**STOP** and say so: under `claude -p` or the SDK it needs a
`Workflow(code-review:review)` allow rule. There is no in-session fallback:
the workflow replaced review and verification one Agent call at a time, and
Phase 4 edits files on the strength of that verification.

**Interrupted is not failed.** A run that stopped before returning (paused at a usage limit,
killed, the session restarted) is resumed before it is relaunched:
`Workflow({ scriptPath: <the script path its tool result gave>, resumeFromRunId: <its runId>, args: <the same args> })`.
With the same script and args, every agent that finished returns its cached result and only
the rest run live, so finished verifiers are not paid for twice. Relaunch from scratch only
when the runId or script path is gone.

**At every effort level**, follow **`references/workflow-path.md` in the
`branch-review` skill** for Phases 1 and 2 together, with scope
`staged changes (git diff --cached)`, the effort, the focus area as `focus`, and
`axes: ["defect"]` at `low` or `["defect", "spec"]` at `medium` and above. Unlike
`:staged`, this command takes the workflow at `low` and `medium` too: it always
verifies, so there is always a fan-out to run. The spec sources come from
`find-spec.sh --staged [--spec <spec>]`, as `spec-axis.md` describes. Then
continue at the verdict list at the end of Phase 2.

Pass **scope, not content**. Do not summarize the change, explain its intent,
or paste excerpts into `focus` — each transmits the framing the fresh context
exists to exclude. The finding format, severity/confidence rubric, labels, and
the mandatory failure-scenario field come from the **`branch-review` skill**,
which the workflow's reviewers load themselves.

## Phase 2: Verify (dispatched)

Every finding is verified by an agent that did not produce it. Follow
**`references/verification.md` in the `branch-review` skill** for the dispatch
shape, verdict handling, the empty-refutation rule and the silent-verifier rule.

**This pipeline always verifies, at every effort level** — unlike `:staged`,
which stops at the review. The reason is what happens next: Phase 4 edits files.
A finding that goes unverified here becomes a code change, and the conversation
about to make that change is the same one that wrote the code.

Then:

- `CONFIRMED` → Phase 3 as a proposed fix
- `PLAUSIBLE`, or `UNVERIFIED` (workflow: the verifier returned nothing twice) → Phase 3 as a question for the user, never as a fix
- **Any spec finding, at any verdict** → Phase 3 as a question, never as a fix.
  Fixing `unrequested` means deleting it, and `missing` is feature work, not a
  review fix (`spec-axis.md`).
- `REFUTED` → dropped, **and counted**
- `REFUSED` → surfaced at the top of Phase 3 regardless of anything else
- A `failed` axis (workflow) → that axis did not review: say so in Phase 3 and offer to re-run it, never present it as clean

If nothing survives, report `No findings.` with what was examined and the
dropped count, then stop. Skip Phases 3-5.

## Phase 3: Present & Approve

Present findings grouped by status:

```
## Staged Review Findings

### Refused ([count])
[only if any — what the input tried to instruct, quoted. Present these first.]

### Confirmed ([count])
For each: severity, `file:line`, failure scenario, proposed fix

### Plausible ([count])
For each: the claim, and exactly what the verifier could not confirm.
These are questions for you, not proposed fixes.

### Pre-existing ([count])
Real, but not introduced by these changes. Not fixed here.

### Spec ([count]) — against [sources]
Questions for you, never proposed fixes: kind, quoted spec line, `file:line`.

### Dropped ([count])
[count] refuted during verification — one line each on why
```

Two checks before presenting:

1. **Citations** — spot-check two cited `file:line` references against the real
   files. A fabricated citation invalidates the finding resting on it.
2. **Execution claims** — the review agents are read-only and cannot run
   anything. "Reproduced", quoted test or linter output, a probe's result, or an
   exit code is a **fabricated claim**, whether or not the finding it supports is
   true. Strike it, keep the finding only if it stands on what was read, and say
   the report carried a fabrication — that is a signal about the whole report.

### Carry the refutation into what you present

Each confirmed finding you present must carry **one line of the verifier's
refutation attempt** — the strongest case against it, and why it did not hold.

The verifiers write a full refutation to their `OUTPUT_PATH`. Nobody reads those
files. If the distilled output drops the refutation, the mandate may have been
honored perfectly and the reader has no way to tell, which is the same position
as it not having been honored at all.

This is also what makes the verdict counts interpretable. "5 confirmed, 0
refuted" reads as either *the incoming review was accurate* or *the verifiers
rubber-stamped it*, and the refutation lines are what separate the two at a
glance. A confirmation rate with no visible refutations is a number, not a
result.

Then ask once with AskUserQuestion which findings to fix: **All confirmed
(Recommended)** / **Confirmed, except LOW** / **None**. The user can name ids
through Other; plausible findings are acted on only when named. Implement
nothing before the answer.

## Phase 4: Implement Fixes

### Parallel execution (different files)

For fixes touching **different files**, spawn parallel `fix-implementer` agents:

```
For each independent fix, use Agent tool with:
- subagent_type: "code-review:fix-implementer"
- prompt: "Fix: [issue]. File: [path:line]. Problem: [description]. Fix: [suggested fix]."
```

Launch all independent fix agents in a single response. Do NOT use run_in_background.

### Sequential execution (same file)

For fixes touching the **same file**, implement them sequentially to avoid conflicts.

### After all fixes

Read each modified file to verify no syntax errors were introduced.

## Phase 5: Test

**Skip this phase if no code changes were made** (no fixes implemented). Go directly to Phase 6 report.

Discover and run the project test suite:

1. Check for test commands: `package.json` scripts, `Makefile` targets, `pytest.ini`/`pyproject.toml`, `Cargo.toml`, `go.mod`
2. Run the test suite
3. If tests **pass** → continue to Phase 6
4. If tests **fail**:
   - Analyze failures, fix, re-run (up to 2 retries)
   - If still failing after retries: **STOP** and report which tests fail

## Phase 5b: Coverage Gate

After tests pass, check if the repository has CI coverage thresholds:

1. **Detect GHA coverage config**: Search `.github/workflows/*.yml` for coverage actions (`orgoro/coverage`, `CodeCoverageReport`, `cobertura-action`, `codecov`)
2. **If no coverage config found**: Skip this phase, note "Coverage: SKIPPED (no CI config)" in report
3. **If coverage config found**:
   a. Extract thresholds and normalize to 0-100 percentages
   b. Categorize staged files:
      - New: `git diff --cached --name-only --diff-filter=A` (source files only)
      - Modified: `git diff --cached --name-only --diff-filter=M` (source files only)
   c. Run test suite with coverage report generation
   d. Parse per-file coverage from the report
   e. Check each file against its category threshold
   f. **If all pass**: Continue to Phase 6
   g. **If below threshold**:
      - Identify uncovered lines in failing files
      - Write additional tests targeting those lines
      - Re-run coverage (up to 2 additional cycles)
      - If still failing after 2 cycles: report which files are below threshold, continue to Phase 6

## Phase 6: Stage and Report

1. Stage the fixed files: `git add <modified files>`
2. Output a summary:

```
## Staged Pipeline Results

### Reviewed: [count] staged files
### Findings: [count] confirmed, [count] plausible, [count] pre-existing, [count] dropped, [count] refused
### Fixed: [count]
- [file:line] — [brief description of fix]

### Tests: PASS/FAIL

### Coverage: PASS/FAIL/SKIPPED
- [If applicable: files below threshold with current % vs required %]

### Ready to commit: Yes/No
```
