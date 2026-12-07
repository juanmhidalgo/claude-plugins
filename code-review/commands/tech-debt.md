---
allowed-tools:
  - Bash(git *)
  - Bash(npm *)
  - Bash(npx *)
  - Bash(yarn *)
  - Bash(pnpm *)
  - Bash(pytest *)
  - Bash(python *)
  - Bash(uv *)
  - Bash(make *)
  - Bash(cargo *)
  - Bash(go *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/tree-hash.sh)
  - Agent
  - Workflow
  - Read
  - Glob
  - AskUserQuestion
argument-hint: "[staged | base-branch] [--report-only]"
description: |
  Use to find the technical debt a change introduces (staged changes or a branch diff), verify
  each finding against the code, and fix the ones you approve, then re-review what the fixes
  changed. Large changes are split across several reviewers so every file is read, and the
  report says how many were. --report-only stops after the verified report.
  Do NOT use for bug detection or security review (/code-review:branch), or for defects, spec and
  debt together (/feature-dev:harden).
keywords:
  - tech-debt
  - technical-debt
  - code-quality
  - maintainability
  - refactoring
triggers:
  - "check for tech debt"
  - "analyze technical debt"
  - "review code quality"
  - "check maintainability"
  - "tech debt on staged"
background: false
---

## Context
- **Current branch**: !`git branch --show-current`
- **Arguments**: !`bash "${CLAUDE_PLUGIN_ROOT}/scripts/args.sh" '$ARGUMENTS'`
- **All arguments**: $ARGUMENTS
- **Staged files**: !`git diff --cached --name-only`
- **Working tree**: !`git status --short`

This command runs the debt axis of code-review's `code-review:review` workflow
through the review loop: review (split into shards when the change is large),
verify every finding, ask which to fix, fix them and review the delta. It
replaces running this command and then `/code-review:receive` on its report.

## 1. Resolve the scope

If the **Arguments** line is not a JSON object (it reads `[not run: ...]`,
`[run this first ...]` or a shell error), do not run args.sh by hand. Read
**All arguments** with the same rule: every token is positional,
`--report-only` included. Tell the user that the flags were read without
args.sh, and ask when you cannot tell whether `--report-only` was given.

The **Arguments** line is the parsed form of what the user typed: one JSON
object with `positional` and other fields this command does not use. A
`--report-only` the parser does not know stays in `positional`: remove it and
remember it. What remains decides the scope:

- `staged` → `staged changes (git diff --cached)`
- a branch name → `branch <current> vs base <name>`
- nothing → staged changes if there are staged files, otherwise
  `branch <current> vs base main` (or `master` if `main` does not exist)

**The tree must let fixes be told apart from the reviewed code** — the loop
reads `git diff` as "what the fixes changed". Skip this with `--report-only`.

- Staged scope: unstaged changes to tracked files would be taken for fixes.
  Stop if `git diff --quiet` exits non-zero (covers ` M`, `MM`, `AM`, `RM`,
  ` D`) and ask the user to stage or stash them.
- Branch scope: the working tree must be clean. If it is not, stop and ask the
  user to commit or stash, or to re-run with `--report-only`.

**Branch scope: check the base is current.** Resolve its remote ref
(`git rev-parse --abbrev-ref <base>@{upstream}`, else `origin/<base>`). If it
exists and `git rev-list --count <base>..<remote-ref>` is above 0, stop and
warn: the diff would include commits already merged upstream and produce false
findings; suggest `git fetch origin <base>:<base>` and ask whether to proceed
anyway. Never fetch or pull yourself. No remote ref → proceed.

## 2. Run the review loop

Follow `${CLAUDE_PLUGIN_ROOT}/references/review-loop.md` with:

- **scope** from step 1; **spec_sources**: `[]`; **effort**: `high`
- **axes**: `["debt"]`; no **focus**
- **title**: `Tech debt`
- **gate**: `report` with `--report-only`, else `ask`

The loop measures the diff and passes `debt_files`; the workflow splits a large
change into shards by module and returns `coverage` computed from each
reviewer's ledger. Present that Coverage line as the loop says: a debt verdict
with files not read is valid only for the files read.

**Workflow unavailable** (the name does not resolve, or workflows are off):
spawn one `code-review:tech-debt-reviewer` with `SCOPE: <scope>` and
`OUTPUT_PATH: <scratchpad dir>/tech-debt-<branch>.md`, read that file, and
present its verdict, findings and Coverage table. Say plainly that this run had
no shards and no verification, and that a large change may be partly unread.
Do not fix anything in this mode; suggest `/code-review:receive <file>`.

## 3. Close

```
## Tech debt: done
Verdict: <debt verdict> · Coverage: <read + diff-only>/<files> files
Fixed: n · declined: n · left open: n (ids)
Tests: <selection> — passing
```

With `--report-only`, drop the Fixed and Tests lines and end with one line: to
act on the findings, re-run without `--report-only`. List what was left open by
id with its one-line title, so it can go to a follow-up ticket; a finding that
needs a real refactor goes to `/refactor:plan <file>`.
